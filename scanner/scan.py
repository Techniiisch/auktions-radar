"""Auktions-Radar Scanner.

Aufruf:
  python3 scanner/scan.py --mock                 # Testdaten, kein eBay-Abruf
  python3 scanner/scan.py                        # echt, braucht EBAY_CLIENT_ID/SECRET

Jeder Scan sucht alle Kategorien neu ab, frischt offene Auktionen auf
(Gebot, Gebote, Restzeit), rechnet Kalkulation/Ampel neu und löscht
beendete Auktionen (eBay-Lizenz: keine Archivierung von eBay-Daten).
"""
import argparse
import json
import os
import sys
from datetime import datetime, timedelta, timezone

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)

from auswertung import bewerte  # noqa: E402
from ebay_api import ApiFehler, EbayApi, MockApi  # noqa: E402
from push import melde  # noqa: E402

WURZEL = os.path.dirname(HIER)
MAX_ALTER_STD = 6        # Lizenz: angezeigte Angebotsdaten max. 6 h alt
VERLAUF_MAX = 60


def iso(t):
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_zeit(text):
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def lies_version():
    try:
        with open(os.path.join(WURZEL, "VERSION"), encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return "0.0.0"


def such_params(kat, regeln, bis, abholung, offset, limit=200):
    kat_id = kat.get("ebay_kategorie_id") or kat["id"]
    filt = ["buyingOptions:{AUCTION}", f"itemEndDate:[..{iso(bis)}]"]
    if abholung:
        a = regeln["suche"]["abholung"]
        filt += ["pickupCountry:DE", f"pickupPostalCode:{a['plz']}",
                 f"pickupRadius:{a['radius_km']}", "pickupRadiusUnit:km",
                 "deliveryOptions:{SELLER_ARRANGED_LOCAL_PICKUP}"]
    else:
        filt += ["itemLocationCountry:DE", "deliveryCountry:DE"]
    params = {"category_ids": str(kat_id), "filter": ",".join(filt),
              "sort": "endingSoonest", "limit": str(limit), "offset": str(offset)}
    if kat.get("marke"):
        params["aspect_filter"] = f"categoryId:{kat_id},Marke:{{{kat['marke']}}}"
    return params


def item_link(item_id):
    """'v1|123456789|0' -> https://www.ebay.de/itm/123456789"""
    teile = str(item_id).split("|")
    nummer = teile[1] if len(teile) > 1 else teile[0]
    return f"https://www.ebay.de/itm/{nummer}" if nummer.isdigit() else None


def normalisiere(roh):
    """Nur die Felder, die wir brauchen. Verkäuferdaten werden bewusst verworfen."""
    preis = roh.get("currentBidPrice") or roh.get("price") or {}
    kosten = []
    for opt in roh.get("shippingOptions") or []:
        wert = (opt.get("shippingCost") or {}).get("value")
        if wert is not None:
            kosten.append(float(wert))
    ort = roh.get("itemLocation") or {}
    return {
        "id": roh["itemId"],
        "titel": roh.get("title", ""),
        # kurze Form: die itemWebUrl mit "?hash=…" öffnet die eBay-App am iPhone teils nicht
        "url": item_link(roh["itemId"]) or (roh.get("itemWebUrl") or "").split("?")[0] or None,
        "bild": (roh.get("image") or {}).get("imageUrl"),
        "gebot": float(preis.get("value", 0) or 0),
        "gebote": int(roh.get("bidCount", 0) or 0),
        "ende": roh.get("itemEndDate"),
        "zustand": roh.get("condition"),
        "plz": ort.get("postalCode"),
        "ort": ort.get("city"),
        "versand": min(kosten) if kosten else None,
    }


def sammle(api, regeln, jetzt, protokoll, kat_statistik=None):
    """Alle Kategorien abfragen. Ergebnis: {id: auktion} mit Versand-/Abholungs-Flags."""
    suche = regeln["suche"]
    bis = jetzt + timedelta(hours=suche.get("max_restzeit_std", 48))
    max_seiten = suche.get("max_seiten_je_suche", 5)
    arten = []
    if suche.get("versand", True):
        arten.append(False)
    if suche.get("abholung", {}).get("eigene_suche", True):
        arten.append(True)

    if kat_statistik is None:
        kat_statistik = {}
    gefunden = {}
    for kat in regeln["kategorien"]:
        if not kat.get("ebay_kategorie_id") and not isinstance(api, MockApi):
            protokoll.append(f"Kategorie {kat['id']}: keine ebay_kategorie_id – übersprungen")
            continue
        for abholung in arten:
            art = "abholung" if abholung else "versand"
            st = kat_statistik.setdefault(kat["id"], {})
            st[art] = {"abrufe": 0, "treffer": 0, "total": 0, "fehler": None}
            offset, seite = 0, 0
            while seite < max_seiten:
                try:
                    antwort = api.suche(such_params(kat, regeln, bis, abholung, offset))
                except ApiFehler as e:
                    st[art]["fehler"] = str(e)[:300]
                    protokoll.append(f"Kategorie {kat['id']} ({art}): {str(e)[:300]}")
                    break
                items = antwort.get("itemSummaries") or []
                st[art]["abrufe"] += 1
                st[art]["treffer"] += len(items)
                st[art]["total"] = int(antwort.get("total", 0))
                for roh in items:
                    a = normalisiere(roh)
                    eintrag = gefunden.setdefault(a["id"], dict(a, kategorie=kat["id"],
                                                                 versand_moeglich=False,
                                                                 abholung_moeglich=False))
                    if abholung:
                        eintrag["abholung_moeglich"] = True
                    else:
                        eintrag["versand_moeglich"] = True
                        eintrag["versand"] = a["versand"]
                seite += 1
                offset += len(items)
                if not items or offset >= int(antwort.get("total", 0)):
                    break
            else:
                protokoll.append(f"Kategorie {kat['id']} ({'Abholung' if abholung else 'Versand'}): "
                                 f"Seitenlimit {max_seiten} erreicht – nicht alle Auktionen erfasst")
    for a in gefunden.values():
        a["nur_abholung"] = a["abholung_moeglich"] and not a["versand_moeglich"]
        if a["nur_abholung"]:
            a["versand"] = None
    return gefunden


def fuehre_scan(api, regeln, alt, jetzt):
    protokoll, kat_statistik = [], {}
    neu = sammle(api, regeln, jetzt, protokoll, kat_statistik)
    alt_map = {a["id"]: a for a in (alt or {}).get("auktionen", [])}
    jetzt_iso = iso(jetzt)
    ergebnis, statistik = {}, {"neu": 0, "aktualisiert": 0, "beendet_geloescht": 0,
                               "veraltet_geloescht": 0, "ausgeschlossen": 0}

    for aid, a in neu.items():
        if a["ende"] and parse_zeit(a["ende"]) <= jetzt:
            continue
        bewertet = bewerte(a, regeln)
        if bewertet is None:
            statistik["ausgeschlossen"] += 1
            continue
        vorher = alt_map.get(aid)
        verlauf = list(vorher.get("verlauf", [])) if vorher else []
        if not verlauf or verlauf[-1]["gebot"] != a["gebot"] or verlauf[-1]["gebote"] != a["gebote"]:
            verlauf.append({"zeit": jetzt_iso, "gebot": a["gebot"], "gebote": a["gebote"]})
        # Gebotsverlauf nur für bewertete Auktionen (spart Platz bei ~95 % ohne Richtpreis)
        bewertet["verlauf"] = verlauf[-VERLAUF_MAX:] if bewertet.get("kalkulation") else []
        bewertet["erstmals_gesehen"] = vorher.get("erstmals_gesehen", jetzt_iso) if vorher else jetzt_iso
        bewertet["aktualisiert"] = jetzt_iso
        bewertet["im_letzten_scan"] = True
        if vorher and vorher.get("gemeldet"):
            bewertet["gemeldet"] = True  # Push nur einmal je Auktion
        statistik["aktualisiert" if vorher else "neu"] += 1
        ergebnis[aid] = bewertet

    for aid, a in alt_map.items():
        if aid in ergebnis:
            continue
        if not a.get("ende") or parse_zeit(a["ende"]) <= jetzt:
            statistik["beendet_geloescht"] += 1
        elif jetzt - parse_zeit(a["aktualisiert"]) > timedelta(hours=MAX_ALTER_STD):
            statistik["veraltet_geloescht"] += 1
        else:
            a = dict(a, im_letzten_scan=False)
            ergebnis[aid] = a

    auktionen = sorted(ergebnis.values(), key=lambda x: x.get("ende") or "")
    return {
        "app_version": lies_version(),
        "regeln_version": regeln.get("version"),
        "stand": jetzt_iso,
        "modus": regeln["kalkulation"]["modus_standard"],
        "abrufe_scan": api.abrufe,
        "statistik": statistik,
        "kategorien": kat_statistik,
        "protokoll": protokoll,
        "auktionen": auktionen,
    }


def lade_json(pfad, standard=None):
    try:
        with open(pfad, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return standard


def lade_alt(pfade):
    """Fasst einen oder mehrere frühere Stände zusammen (nur die Auktionen zählen)."""
    auktionen = {}
    for pfad in pfade:
        try:
            d = lade_json(pfad, {}) or {}
        except ValueError:
            continue  # kaputte/leere Datei -> ignorieren
        for a in d.get("auktionen", []):
            if a.get("id"):
                auktionen[a["id"]] = a
    return {"auktionen": list(auktionen.values())}


def schreibe_json(pfad, daten):
    os.makedirs(os.path.dirname(pfad), exist_ok=True)
    tmp = pfad + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(daten, f, ensure_ascii=False, indent=1)
    os.replace(tmp, pfad)


def main(argv=None):
    p = argparse.ArgumentParser(description="Auktions-Radar Scanner")
    p.add_argument("--regeln", default=os.path.join(WURZEL, "regeln.json"))
    p.add_argument("--ausgabe", default=os.path.join(WURZEL, "daten", "auktionen.json"))
    p.add_argument("--alt", nargs="*",
                   help="Vorheriger Stand (eine oder mehrere Dateien, z. B. veröffentlichte Teildateien)")
    p.add_argument("--mock", nargs="?", const=os.path.join(HIER, "testdaten", "mock_suche.json"),
                   help="Testdaten statt eBay verwenden")
    args = p.parse_args(argv)

    regeln = lade_json(args.regeln)
    jetzt = datetime.now(timezone.utc).replace(microsecond=0)
    if args.mock:
        api = MockApi(args.mock, jetzt, regeln)
    else:
        api = EbayApi(os.environ.get("EBAY_CLIENT_ID"), os.environ.get("EBAY_CLIENT_SECRET"),
                      regeln["suche"].get("marktplatz", "EBAY_DE"))

    try:
        daten = fuehre_scan(api, regeln, lade_alt(args.alt or [args.ausgabe]), jetzt)
    except ApiFehler as e:
        print(f"Fehler: {e}", file=sys.stderr)
        return 1
    topic = os.environ.get("NTFY_TOPIC", "").strip()
    if topic and not args.mock:
        gesendet, fehler, uebrig = melde(daten, regeln, topic, jetzt)
        print(f"Push: {gesendet} gesendet, {fehler} Fehler, {uebrig} zurückgestellt")
    else:
        print("Push: aus (kein NTFY_TOPIC oder Mock)")
    schreibe_json(args.ausgabe, daten)

    s = daten["statistik"]
    farben = {}
    for a in daten["auktionen"]:
        farben[a["ampel"]] = farben.get(a["ampel"], 0) + 1
    print(f"Scan {daten['stand']} | Abrufe: {daten['abrufe_scan']} | Auktionen: {len(daten['auktionen'])} "
          f"| neu {s['neu']}, aktualisiert {s['aktualisiert']}, beendet gelöscht {s['beendet_geloescht']}, "
          f"ausgeschlossen {s['ausgeschlossen']} | Ampel {farben}")
    print(f"Hochrechnung bei 36 Scans/Tag: ca. {daten['abrufe_scan'] * 36} Abrufe "
          f"(Limit {regeln['suche'].get('abrufe_tageslimit', 5000)})")
    # Nur Zahlen ins Protokoll – Actions-Logs sind bei öffentlichen Repos lesbar.
    for kat_id, arten in daten["kategorien"].items():
        teile = []
        for art, st in arten.items():
            t = f"{art}: {st['treffer']}/{st['total']} ({st['abrufe']} Abrufe)"
            teile.append(t + (" FEHLER" if st["fehler"] else ""))
        print(f"  {kat_id:15} " + " | ".join(teile))
    for zeile in daten["protokoll"]:
        print("Hinweis:", zeile)
    return 0


if __name__ == "__main__":
    sys.exit(main())
