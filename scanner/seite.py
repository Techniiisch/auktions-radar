"""Baut die Seite für GitHub Pages: App + regeln.json + aufbereitete Scan-Daten.

  python3 scanner/seite.py            # -> _site/

Die Scan-Daten werden für das iPhone verschlankt und aufgeteilt:
  daten/auktionen.json   bewertete Auktionen (mit Richtpreis) + Kopfdaten  -> lädt sofort
  daten/ohne_preis.json  Auktionen ohne Richtpreis (~95 %)                 -> lädt nur bei Bedarf
Beide Dateien zusammen sind auch der "letzte Stand" für den nächsten Scan.
"""
import argparse
import json
import os
import shutil
import sys

HIER = os.path.dirname(os.path.abspath(__file__))
WURZEL = os.path.dirname(HIER)
PLATZHALTER = "{{VERSION}}"

# Was die App wirklich braucht. Alles andere bleibt draußen.
FELDER = ("id", "titel", "url", "bild", "gebot", "gebote", "ende", "plz", "ort", "versand",
          "kategorie", "versand_moeglich", "abholung_moeglich", "nur_abholung",
          "geraet", "geraet_id", "variante", "variante_unklar", "sicherheit", "bastler", "schaden_unklar",
          "ampel", "kalkulation", "verlauf", "erstmals_gesehen", "aktualisiert", "im_letzten_scan", "gemeldet")
KALK_FELDER = ("vk", "reparatur", "versand", "max_gebot", "gewinn_bei_max", "modus")
KOPF = ("app_version", "regeln_version", "stand", "modus", "abrufe_scan", "statistik")


def schlank(a):
    """Leere Werte weglassen; im_letzten_scan nur speichern, wenn False."""
    out = {}
    for k in FELDER:
        v = a.get(k)
        if k == "im_letzten_scan":
            if v is False:
                out[k] = False
            continue
        # Achtung: 0 / 0.0 sind echte Werte (Gebot 0 €, Versand kostenlos) und bleiben drin.
        if v is None or v is False or (isinstance(v, (str, list, dict)) and not v):
            continue
        if k == "kalkulation":
            v = {kk: v[kk] for kk in KALK_FELDER if v.get(kk) is not None}
        out[k] = v
    return out


def teile_daten(daten):
    bewertet, ohne = [], []
    for a in daten.get("auktionen", []):
        (bewertet if a.get("kalkulation") else ohne).append(schlank(a))
    kopf = {k: daten.get(k) for k in KOPF if k in daten}
    zaehler = {"versand": sum(1 for a in ohne if a.get("versand_moeglich")),
               "abholung": sum(1 for a in ohne if a.get("abholung_moeglich"))}
    haupt = dict(kopf, ohne_preis=zaehler, auktionen=bewertet)
    neben = {"stand": daten.get("stand"), "auktionen": ohne}
    return haupt, neben


def schreibe_kompakt(pfad, daten):
    with open(pfad, "w", encoding="utf-8") as f:
        json.dump(daten, f, ensure_ascii=False, separators=(",", ":"))


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--ziel", default=os.path.join(WURZEL, "_site"))
    p.add_argument("--daten", default=os.path.join(WURZEL, "daten", "auktionen.json"))
    args = p.parse_args(argv)

    with open(os.path.join(WURZEL, "VERSION"), encoding="utf-8") as f:
        version = f.read().strip()

    if os.path.isdir(args.ziel):
        shutil.rmtree(args.ziel)
    shutil.copytree(os.path.join(WURZEL, "app"), args.ziel)
    for name in ("index.html", "sw.js"):
        pfad = os.path.join(args.ziel, name)
        with open(pfad, encoding="utf-8") as f:
            text = f.read().replace(PLATZHALTER, version)
        with open(pfad, "w", encoding="utf-8") as f:
            f.write(text)
    shutil.copy(os.path.join(WURZEL, "regeln.json"), os.path.join(args.ziel, "regeln.json"))
    ziel_daten = os.path.join(args.ziel, "daten")
    os.makedirs(ziel_daten, exist_ok=True)
    if os.path.exists(args.daten):
        with open(args.daten, encoding="utf-8") as f:
            haupt, neben = teile_daten(json.load(f))
        schreibe_kompakt(os.path.join(ziel_daten, "auktionen.json"), haupt)
        schreibe_kompakt(os.path.join(ziel_daten, "ohne_preis.json"), neben)
        g1 = os.path.getsize(os.path.join(ziel_daten, "auktionen.json"))
        g2 = os.path.getsize(os.path.join(ziel_daten, "ohne_preis.json"))
        print(f"Daten: {len(haupt['auktionen'])} bewertet ({g1 // 1024} KB), "
              f"{len(neben['auktionen'])} ohne Preis ({g2 // 1024} KB)")
    else:
        print("Hinweis: keine Scan-Daten gefunden", file=sys.stderr)
    with open(os.path.join(args.ziel, ".nojekyll"), "w"):
        pass
    print(f"Seite v{version} gebaut: {args.ziel}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
