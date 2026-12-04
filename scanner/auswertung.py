"""Zuordnung, Varianten, Bastlerware und Max-Gebot.

Der VK kommt ausschließlich aus den eigenen Richtpreisen in regeln.json,
nie aus eBay-Preisen (eBay-API-Lizenz, Entscheidung Variante A).
"""
import math
import re

_TRENNER = re.compile(r"[\s\-_/(),.:;!+\[\]\"']+")
_GROESSE = re.compile(r"(\d+(?:[.,]\d+)?)\s*(gb|tb)\b")
_RAM_SSD = re.compile(r"\b(8|16|24|32|36|48|64)\s*(?:gb)?\s*/\s*(\d{3,4}|[1248])\s*(gb|tb)?\b")
_MM = re.compile(r"\b(\d{2})\s*mm\b")
_MOBILFUNK = re.compile(r"cellular|\blte\b|\b4g\b|\b5g\b|mobilfunk")


def norm(text):
    """Kleinschreibung, Satzzeichen/Bindestriche zu Leerzeichen."""
    return " ".join(_TRENNER.split((text or "").lower())).strip()


def enthaelt(titel_norm, wort):
    """Wort oder Wortgruppe als ganzes Wort im normalisierten Titel?"""
    wort = norm(wort)
    if not wort:
        return False
    return re.search(r"(?<![a-z0-9äöüß])" + re.escape(wort) + r"(?![a-z0-9äöüß])", titel_norm) is not None


def muster_teile(muster):
    """'iPhone 13 -mini -pro' -> (['iphone', '13'], ['mini', 'pro'])"""
    pos, neg = [], []
    for wort in muster.split():
        if wort.startswith("-") and len(wort) > 1:
            neg.extend(norm(wort[1:]).split())
        else:
            pos.extend(norm(wort).split())
    return pos, neg


def finde_geraet(titel, geraete):
    """Gerät mit dem spezifischsten passenden Titel-Muster, sonst None."""
    t = norm(titel)
    bestes, beste_laenge = None, -1
    for g in geraete:
        pos, neg = muster_teile(g["titel_muster"])
        if pos and all(enthaelt(t, w) for w in pos) and not any(enthaelt(t, w) for w in neg):
            if len(pos) > beste_laenge:
                bestes, beste_laenge = g, len(pos)
    return bestes


def _gb_werte(titel_klein):
    werte = set()
    for zahl, einheit in _GROESSE.findall(titel_klein):
        gb = float(zahl.replace(",", ".")) * (1024 if einheit == "tb" else 1)
        werte.add(int(round(gb)))
    for ram, ssd, einheit in _RAM_SSD.findall(titel_klein):
        werte.add(int(ram))
        ssd = int(ssd)
        werte.add(ssd * 1024 if (einheit == "tb" or ssd <= 8) else ssd)
    return werte


def _basis(tabelle):
    for k, v in tabelle.items():
        if v == 0:
            return k
    return min(tabelle, key=lambda k: tabelle[k])


def erkenne_varianten(titel, varianten):
    """Liefert (gewaehlt, aufpreis, unklar_liste). Unklar -> Basisvariante."""
    if not varianten:
        return {}, 0, []
    klein = (titel or "").lower()
    gb = _gb_werte(klein)
    gewaehlt, unklar, aufpreis = {}, [], 0
    for dim, tabelle in varianten.items():
        wert = None
        if dim in ("speicher_gb", "ram_gb"):
            treffer = sorted(w for w in gb if str(w) in tabelle)
            if treffer:
                wert = str(treffer[0])  # mehrere Treffer -> vorsichtig den kleinsten
        elif dim == "groesse_mm":
            treffer = sorted(m for m in _MM.findall(klein) if m in tabelle)
            if treffer:
                wert = treffer[0]
        elif dim == "mobilfunk":
            wert = "ja" if _MOBILFUNK.search(klein) else "nein"
        if wert is None:
            wert = _basis(tabelle)
            unklar.append(dim)
        gewaehlt[dim] = wert
        aufpreis += tabelle[wert]
    return gewaehlt, aufpreis, unklar


def bastler_status(titel, regel):
    """(ist_bastler, schaden_unklar)"""
    t = norm(titel)
    if not regel.get("erlaubt", True):
        return False, False
    bastler = any(enthaelt(t, w) for w in regel.get("schluesselwoerter", []))
    unklar = bastler and any(enthaelt(t, w) for w in regel.get("unklar_woerter", []))
    return bastler, unklar


def ist_ausgeschlossen(titel, woerter):
    t = norm(titel)
    return any(enthaelt(t, w) for w in woerter)


def kalkuliere(vk, versand, gebot, regeln, modus, bastler=False, reparatur=0.0):
    """Erlös nach Kosten, Max-Gebot und Gewinn beim aktuellen Gebot."""
    k = regeln["kalkulation"]
    b = regeln.get("bastlerware", {})
    gebuehr_p = k["gebuehr_privat_prozent"] if modus == "privat" else k["gebuehr_gewerblich_prozent"]
    risiko_p = b.get("risiko_prozent", k["risiko_prozent"]) if bastler else k["risiko_prozent"]

    gebuehr = vk * gebuehr_p / 100 + k["gebuehr_fix_eur"]
    risiko = vk * risiko_p / 100
    erloes = vk - gebuehr - k["verpackung_eur"] - risiko - reparatur
    mindest = k["mindestgewinn_eur"]

    if modus == "regel_25a":
        s = k.get("ust_25a_prozent", 19) / (100 + k.get("ust_25a_prozent", 19))
        max_einkauf = (erloes - s * vk - mindest) / (1 - s)

        def ust(einkauf):
            return max(0.0, (vk - einkauf) * s)
    else:
        max_einkauf = erloes - mindest

        def ust(einkauf):
            return 0.0

    einkauf = gebot + versand
    gewinn = erloes - einkauf - ust(einkauf)
    max_gebot = max(0, math.floor(max_einkauf - versand))
    ek_max = max_gebot + versand
    return {
        "vk": round(vk, 2),
        "gebuehr": round(gebuehr, 2),
        "risiko": round(risiko, 2),
        "reparatur": round(reparatur, 2),
        "erloes": round(erloes, 2),
        "max_gebot": max_gebot,
        "gewinn_bei_gebot": round(gewinn, 2),
        "gewinn_bei_max": round(erloes - ek_max - ust(ek_max), 2),
    }


def ampel(gebot, max_gebot, regeln):
    if max_gebot <= 0:
        return "rot"
    if gebot <= max_gebot * regeln.get("ampel", {}).get("gruen_bis_prozent", 85) / 100:
        return "gruen"
    if gebot <= max_gebot:
        return "gelb"
    return "rot"


def bewerte(auktion, regeln, modus=None):
    """Ergänzt eine normalisierte Auktion um Gerät, Variante, Kalkulation, Ampel.

    Gibt None zurück, wenn die Auktion ausgeschlossen ist.
    """
    titel = auktion["titel"]
    if ist_ausgeschlossen(titel, regeln.get("ausschluss_woerter", [])):
        return None
    modus = modus or regeln["kalkulation"]["modus_standard"]
    geraet = finde_geraet(titel, regeln["geraete"])
    bastler, schaden_unklar = bastler_status(titel, regeln.get("bastlerware", {}))

    ergebnis = dict(auktion)
    ergebnis.update({"geraet_id": None, "geraet": None, "bastler": bastler,
                     "schaden_unklar": schaden_unklar, "ampel": "grau",
                     "kalkulation": None, "variante": {}, "variante_unklar": [],
                     "sicherheit": None})
    if not geraet or geraet.get("richtpreis") is None:
        return ergebnis

    gewaehlt, aufpreis, unklar = erkenne_varianten(titel, geraet.get("varianten"))
    vk = geraet["richtpreis"] + aufpreis
    reparatur = 0.0
    if bastler:
        b = regeln.get("bastlerware", {})
        if schaden_unklar or geraet.get("reparatur_eur") is None:
            reparatur = vk * b.get("reparatur_unklar_prozent", 50) / 100
        else:
            reparatur = float(geraet["reparatur_eur"])

    versand = auktion["versand"]
    if versand is None:
        versand = 0.0 if auktion.get("nur_abholung") else regeln["kalkulation"].get("versand_unbekannt_eur", 7)

    kalk = kalkuliere(vk, versand, auktion["gebot"], regeln, modus, bastler, reparatur)
    kalk["versand"] = round(versand, 2)
    kalk["modus"] = modus
    ergebnis.update({
        "geraet_id": geraet["id"],
        "geraet": geraet["name"],
        "variante": gewaehlt,
        "variante_unklar": unklar,
        "sicherheit": geraet.get("sicherheit"),
        "kalkulation": kalk,
        "ampel": ampel(auktion["gebot"], kalk["max_gebot"], regeln),
    })
    return ergebnis
