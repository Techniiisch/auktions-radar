"""eBay-Kategorie-IDs für regeln.json vorschlagen (Taxonomy API).

  python3 scanner/kategorien.py --ausgabe daten/kategorien_vorschlag.json \
                                --regeln-test daten/regeln_test.json

Schreibt je Kategorie die Vorschläge von eBay und eine Kopie von regeln.json,
in der jeweils der erste Vorschlag als ebay_kategorie_id eingetragen ist.
Die endgültigen IDs werden danach von Hand in regeln.json übernommen.
"""
import argparse
import copy
import json
import os
import sys

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)

from ebay_api import ApiFehler, EbayApi  # noqa: E402
from scan import WURZEL, lade_json, schreibe_json  # noqa: E402

SUCHWORT = {
    "iphone": "Apple iPhone",
    "ipad": "Apple iPad",
    "macbook": "Apple MacBook",
    "mac-desktop": "Apple Mac mini",
    "smartwatch": "Apple Watch",
    "kopfhoerer": "Kopfhörer",
    "lautsprecher": "Lautsprecher",
    "verstaerker": "Stereo Receiver",
    "plattenspieler": "Plattenspieler",
}


def vorschlaege(api, baum, suchwort):
    antwort = api.get(f"/commerce/taxonomy/v1/category_tree/{baum}/get_category_suggestions",
                      {"q": suchwort})
    liste = []
    for s in antwort.get("categorySuggestions", [])[:5]:
        kat = s.get("category", {})
        pfad = [a.get("categoryName", "") for a in reversed(s.get("categoryTreeNodeAncestors", []))]
        liste.append({"id": kat.get("categoryId"), "name": kat.get("categoryName"),
                      "pfad": " > ".join(pfad + [kat.get("categoryName", "")])})
    return liste


def diagnose(cid, secret):
    """Prüft nur das Format der Schlüssel – gibt nie die Werte aus."""
    cid_roh, sec_roh = cid or "", secret or ""
    cid, secret = cid_roh.strip(), sec_roh.strip()
    print("Schlüssel-Diagnose (ohne Werte):")
    print(f"  EBAY_CLIENT_ID gesetzt: {bool(cid)}, Länge {len(cid)}, "
          f"Leerzeichen/Umbruch am Rand: {cid != cid_roh}")
    print(f"  EBAY_CLIENT_SECRET gesetzt: {bool(secret)}, Länge {len(secret)}, "
          f"Leerzeichen/Umbruch am Rand: {secret != sec_roh}")
    print(f"  ID enthält '-PRD-': {'-PRD-' in cid}, '-SBX-': {'-SBX-' in cid}")
    print(f"  Secret beginnt mit 'PRD-': {secret.startswith('PRD-')}, mit 'SBX-': {secret.startswith('SBX-')}")
    if secret and "-PRD-" in secret and secret.startswith("PRD-") is False:
        print("  Hinweis: Secret sieht aus wie eine App ID – Felder vertauscht?")
    if cid.startswith("PRD-") or cid.startswith("SBX-"):
        print("  Hinweis: ID sieht aus wie eine Cert ID – Felder vertauscht?")
    if "-SBX-" in cid or secret.startswith("SBX-"):
        print("  Hinweis: Sandbox-Schlüssel. Wir brauchen das Production-Keyset.")


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--regeln", default=os.path.join(WURZEL, "regeln.json"))
    p.add_argument("--ausgabe", default=os.path.join(WURZEL, "daten", "kategorien_vorschlag.json"))
    p.add_argument("--regeln-test", default=os.path.join(WURZEL, "daten", "regeln_test.json"))
    args = p.parse_args(argv)

    regeln = lade_json(args.regeln)
    diagnose(os.environ.get("EBAY_CLIENT_ID"), os.environ.get("EBAY_CLIENT_SECRET"))
    try:
        api = EbayApi(os.environ.get("EBAY_CLIENT_ID"), os.environ.get("EBAY_CLIENT_SECRET"),
                      regeln["suche"].get("marktplatz", "EBAY_DE"))
        baum = api.get("/commerce/taxonomy/v1/get_default_category_tree_id",
                       {"marketplace_id": regeln["suche"].get("marktplatz", "EBAY_DE")})["categoryTreeId"]
        print(f"Schlüssel OK. Kategoriebaum EBAY_DE: {baum}")
    except ApiFehler as e:
        print(f"Fehler beim Anmelden/Kategoriebaum: {e}", file=sys.stderr)
        return 1

    ergebnis, test = {}, copy.deepcopy(regeln)
    for kat in test["kategorien"]:
        wort = SUCHWORT.get(kat["id"], kat["name"])
        try:
            liste = vorschlaege(api, baum, wort)
        except ApiFehler as e:
            print(f"{kat['id']}: Fehler {e}")
            continue
        ergebnis[kat["id"]] = {"suchwort": wort, "vorschlaege": liste}
        if liste and not kat.get("ebay_kategorie_id"):
            kat["ebay_kategorie_id"] = liste[0]["id"]
        print(f"\n{kat['id']} ('{wort}'):")
        for i, v in enumerate(liste):
            print(f"  {'*' if i == 0 else ' '} {v['id']:>8}  {v['pfad']}")

    schreibe_json(args.ausgabe, {"baum": baum, "kategorien": ergebnis})
    schreibe_json(args.regeln_test, test)
    print("\n* = für den Testscan verwendet")
    return 0


if __name__ == "__main__":
    sys.exit(main())
