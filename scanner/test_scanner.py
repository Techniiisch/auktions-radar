"""Tests: python3 -m unittest discover -s scanner"""
import json
import os
import sys
import unittest
from datetime import datetime, timedelta, timezone

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)

import auswertung as aw  # noqa: E402
from ebay_api import MockApi  # noqa: E402
from scan import fuehre_scan, iso  # noqa: E402

with open(os.path.join(os.path.dirname(HIER), "regeln.json"), encoding="utf-8") as f:
    REGELN = json.load(f)
MOCK = os.path.join(HIER, "testdaten", "mock_suche.json")


def geraet(gid):
    return next(g for g in REGELN["geraete"] if g["id"] == gid)


class Zuordnung(unittest.TestCase):
    def test_iphone_varianten_und_ausschluss_per_minus(self):
        self.assertEqual(aw.finde_geraet("Apple iPhone 13 128GB", REGELN["geraete"])["id"], "iphone-13")
        self.assertIsNone(aw.finde_geraet("iPhone 13 mini 128GB", REGELN["geraete"]))
        self.assertIsNone(aw.finde_geraet("iPhone 13 Pro Max", REGELN["geraete"]))
        self.assertEqual(aw.finde_geraet("iPhone 14 Pro 256GB", REGELN["geraete"])["id"], "iphone-14-pro")

    def test_bindestrich_und_leerzeichen(self):
        for titel in ["Technics SL-1210 MK2", "Technics SL 1210 MK2", "technics sl-1210mk2 x"]:
            g = aw.finde_geraet(titel, REGELN["geraete"])
            if titel.endswith("x"):
                self.assertIsNone(g)  # 'sl1210mk2' zusammengeschrieben -> kein Treffer (bekannte Lücke)
            else:
                self.assertEqual(g["id"], "technics-sl1200")

    def test_unbekanntes_geraet(self):
        self.assertIsNone(aw.finde_geraet("Apple HomePod mini", REGELN["geraete"]))


class Varianten(unittest.TestCase):
    def test_macbook_ram_ssd(self):
        v = geraet("macbook-air-m2")["varianten"]
        self.assertEqual(aw.erkenne_varianten("MacBook Air M2 16GB RAM 512GB SSD", v)[:2],
                         ({"ram_gb": "16", "speicher_gb": "512"}, 130 + 80))
        self.assertEqual(aw.erkenne_varianten("MacBook Air M2 16/512", v)[0],
                         {"ram_gb": "16", "speicher_gb": "512"})
        self.assertEqual(aw.erkenne_varianten("MacBook Air M2 24GB 1TB", v)[0],
                         {"ram_gb": "24", "speicher_gb": "1024"})

    def test_unklar_basis(self):
        gew, auf, unklar = aw.erkenne_varianten("MacBook Air M1 silber", geraet("macbook-air-m1")["varianten"])
        self.assertEqual((gew, auf), ({"ram_gb": "8", "speicher_gb": "256"}, 0))
        self.assertEqual(sorted(unklar), ["ram_gb", "speicher_gb"])

    def test_watch(self):
        gew, auf, unklar = aw.erkenne_varianten("Apple Watch Series 8 45mm GPS + Cellular",
                                                geraet("apple-watch-s8")["varianten"])
        self.assertEqual(gew, {"groesse_mm": "45", "mobilfunk": "ja"})
        self.assertEqual(auf, 50)


class Kalkulation(unittest.TestCase):
    def test_privat(self):
        k = aw.kalkuliere(600, 7, 300, REGELN, "privat")
        # 600 - 42.35 Gebühr - 3 Verpackung - 30 Risiko = 524.65 Erlös
        self.assertAlmostEqual(k["erloes"], 524.65)
        self.assertEqual(k["max_gebot"], 477)          # 524.65 - 40 - 7
        self.assertAlmostEqual(k["gewinn_bei_gebot"], 217.65)

    def test_gewinn_bei_max_entspricht_mindestgewinn(self):
        for modus in ("privat", "kleinunternehmer", "regel_25a"):
            k = aw.kalkuliere(600, 7, 0, REGELN, modus)
            self.assertGreaterEqual(k["gewinn_bei_max"], 40, modus)
            self.assertLess(k["gewinn_bei_max"], 42, modus)

    def test_kleinunternehmer_guenstigere_gebuehr(self):
        self.assertGreater(aw.kalkuliere(600, 7, 0, REGELN, "kleinunternehmer")["max_gebot"],
                           aw.kalkuliere(600, 7, 0, REGELN, "privat")["max_gebot"])

    def test_25a_gewinn_beim_max_gebot_gleich_mindestgewinn(self):
        k = aw.kalkuliere(600, 7, 0, REGELN, "regel_25a")
        k2 = aw.kalkuliere(600, 7, k["max_gebot"], REGELN, "regel_25a")
        self.assertGreaterEqual(k2["gewinn_bei_gebot"], 40)
        self.assertLess(k2["gewinn_bei_gebot"], 42)

    def test_bastler_reduziert_max_gebot(self):
        a = {"titel": "iPhone 13 128GB Displaybruch", "gebot": 50.0, "versand": 5.0}
        b = aw.bewerte(a, REGELN)
        self.assertTrue(b["bastler"])
        self.assertFalse(b["schaden_unklar"])
        self.assertEqual(b["kalkulation"]["reparatur"], 120)
        normal = aw.bewerte({"titel": "iPhone 13 128GB", "gebot": 50.0, "versand": 5.0}, REGELN)
        self.assertLess(b["kalkulation"]["max_gebot"], normal["kalkulation"]["max_gebot"])

    def test_bastler_unklar_50_prozent(self):
        b = aw.bewerte({"titel": "iPhone 15 startet nicht", "gebot": 50.0, "versand": 5.0}, REGELN)
        self.assertTrue(b["schaden_unklar"])
        self.assertEqual(b["kalkulation"]["reparatur"], 250)  # 50 % von 500

    def test_ausschluss(self):
        self.assertIsNone(aw.bewerte({"titel": "iPhone 15 iCloud gesperrt", "gebot": 1.0, "versand": 5.0}, REGELN))

    def test_ampel(self):
        self.assertEqual(aw.ampel(80, 100, REGELN), "gruen")
        self.assertEqual(aw.ampel(95, 100, REGELN), "gelb")
        self.assertEqual(aw.ampel(101, 100, REGELN), "rot")


class Scan(unittest.TestCase):
    def setUp(self):
        self.jetzt = datetime(2026, 12, 3, 10, 0, tzinfo=timezone.utc)

    def scan(self, alt=None, jetzt=None):
        jetzt = jetzt or self.jetzt
        return fuehre_scan(MockApi(MOCK, jetzt, REGELN), REGELN, alt, jetzt)

    def test_erster_scan(self):
        d = self.scan()
        ids = {a["id"]: a for a in d["auktionen"]}
        self.assertNotIn("v1|1003|0", ids)                     # iCloud ausgeschlossen
        self.assertEqual(ids["v1|3001|0"]["ampel"], "grau")    # HomePod: kein Richtpreis
        self.assertEqual(ids["v1|1004|0"]["ampel"], "grau")    # iPhone 13 mini: nicht in Liste
        self.assertTrue(ids["v1|3002|0"]["nur_abholung"])
        self.assertEqual(ids["v1|3002|0"]["kalkulation"]["versand"], 0)
        t = ids["v1|4001|0"]
        self.assertTrue(t["versand_moeglich"] and t["abholung_moeglich"])
        self.assertEqual(ids["v1|1005|0"]["kalkulation"]["versand"], 7)  # Versand unbekannt
        self.assertEqual(ids["v1|2002|0"]["variante_unklar"], ["ram_gb", "speicher_gb"])
        self.assertNotIn("verkaeufer", json.dumps(d))
        self.assertEqual(d["statistik"]["ausgeschlossen"], 1)
        # sortiert nach Ende
        enden = [a["ende"] for a in d["auktionen"]]
        self.assertEqual(enden, sorted(enden))

    def test_aktualisierung_und_loeschen(self):
        d1 = self.scan()
        # 2 h später: Auktionen mit Ende +1h / +1.5h sind beendet
        spaeter = self.jetzt + timedelta(hours=2)
        alt = json.loads(json.dumps(d1))
        d2 = fuehre_scan(MockApi(MOCK, self.jetzt, REGELN), REGELN, alt, spaeter)
        ids = {a["id"] for a in d2["auktionen"]}
        self.assertNotIn("v1|3002|0", ids)
        self.assertNotIn("v1|1001|0", ids)
        self.assertEqual(d2["statistik"]["beendet_geloescht"], 2)
        self.assertIn("v1|2001|0", ids)

    def test_nicht_mehr_gefunden_und_veraltet(self):
        d1 = self.scan()
        leer = os.path.join(HIER, "testdaten", "_leer.json")
        with open(leer, "w", encoding="utf-8") as f:
            json.dump({}, f)
        try:
            d2 = fuehre_scan(MockApi(leer, self.jetzt, REGELN), REGELN, d1, self.jetzt + timedelta(hours=1))
            a = {x["id"]: x for x in d2["auktionen"]}
            self.assertFalse(a["v1|2001|0"]["im_letzten_scan"])   # Ende +5h, noch behalten
            self.assertNotIn("v1|3002|0", a)                       # Ende +1h -> beendet
            self.assertEqual(d2["statistik"]["beendet_geloescht"], 1)
            d3 = fuehre_scan(MockApi(leer, self.jetzt, REGELN), REGELN, d2, self.jetzt + timedelta(hours=7, minutes=1))
            self.assertEqual(d3["auktionen"], [])  # > 6 h nicht aktualisiert -> gelöscht
        finally:
            os.remove(leer)

    def test_verlauf_nur_bei_aenderung(self):
        d1 = self.scan()
        d2 = self.scan(alt=d1, jetzt=self.jetzt + timedelta(minutes=30))
        a = next(x for x in d2["auktionen"] if x["id"] == "v1|2001|0")
        self.assertEqual(len(a["verlauf"]), 1)
        self.assertEqual(a["erstmals_gesehen"], iso(self.jetzt))




class Seite(unittest.TestCase):
    """Aufteilen/Verschlanken der veröffentlichten Daten (scanner/seite.py)."""

    def setUp(self):
        import seite
        self.seite = seite
        self.jetzt = datetime(2026, 12, 3, 10, 0, tzinfo=timezone.utc)
        self.voll = fuehre_scan(MockApi(MOCK, self.jetzt, REGELN), REGELN, None, self.jetzt)

    def test_aufteilung(self):
        haupt, neben = self.seite.teile_daten(self.voll)
        self.assertTrue(all("kalkulation" in a for a in haupt["auktionen"]))
        self.assertTrue(all("kalkulation" not in a for a in neben["auktionen"]))
        self.assertEqual(len(haupt["auktionen"]) + len(neben["auktionen"]), len(self.voll["auktionen"]))
        self.assertEqual(haupt["ohne_preis"]["versand"], 2)   # HomePod, iPhone 13 mini
        self.assertIn("stand", haupt)
        self.assertNotIn("protokoll", haupt)                   # interne Infos bleiben draußen

    def test_null_werte_bleiben(self):
        a = self.seite.schlank({"id": "x", "gebot": 0.0, "gebote": 0, "versand": 0.0, "bastler": False,
                                "variante": {}, "im_letzten_scan": True})
        self.assertEqual(a, {"id": "x", "gebot": 0.0, "gebote": 0, "versand": 0.0})

    def test_verlauf_nur_fuer_bewertete(self):
        grau = [a for a in self.voll["auktionen"] if not a.get("kalkulation")]
        self.assertTrue(grau and all(a["verlauf"] == [] for a in grau))

    def test_naechster_scan_aus_veroeffentlichten_dateien(self):
        import tempfile
        from scan import lade_alt
        haupt, neben = self.seite.teile_daten(self.voll)
        with tempfile.TemporaryDirectory() as d:
            p1, p2 = os.path.join(d, "a.json"), os.path.join(d, "b.json")
            self.seite.schreibe_kompakt(p1, haupt)
            self.seite.schreibe_kompakt(p2, neben)
            with open(os.path.join(d, "kaputt.json"), "w") as f:
                f.write("<html>404</html>")
            alt = lade_alt([p1, p2, os.path.join(d, "kaputt.json"), os.path.join(d, "fehlt.json")])
        self.assertEqual(len(alt["auktionen"]), len(self.voll["auktionen"]))
        spaeter = self.jetzt + timedelta(minutes=30)
        d2 = fuehre_scan(MockApi(MOCK, self.jetzt, REGELN), REGELN, alt, spaeter)
        a = next(x for x in d2["auktionen"] if x["id"] == "v1|2001|0")
        self.assertEqual(a["erstmals_gesehen"], iso(self.jetzt))
        self.assertEqual(d2["statistik"]["neu"], 0)

    def test_groesse_bei_3800_auktionen(self):
        """Hochrechnung: Startdatei fürs iPhone soll klein bleiben."""
        vorlage = self.voll["auktionen"]
        viele = {"stand": self.voll["stand"], "auktionen": []}
        for i in range(3800):
            a = dict(vorlage[i % len(vorlage)], id=f"v1|{i}|0")
            if i % 20:                                         # ~95 % ohne Richtpreis
                a = dict(a, kalkulation=None, ampel="grau", verlauf=[])
            viele["auktionen"].append(a)
        haupt, neben = self.seite.teile_daten(viele)
        groesse = len(json.dumps(haupt, ensure_ascii=False, separators=(",", ":")))
        self.assertLess(groesse, 300_000, groesse)


class Push(unittest.TestCase):
    JETZT = datetime(2026, 12, 5, 12, 0, tzinfo=timezone.utc)

    def auktion(self, aid, ampel="gruen", in_min=60, **extra):
        a = {"id": aid, "titel": f"Apple iPhone 13 {aid}", "url": f"https://www.ebay.de/itm/{aid}",
             "gebot": 100.0, "gebote": 3, "versand": 5.0, "ampel": ampel,
             "ende": iso(self.JETZT + timedelta(minutes=in_min)), "im_letzten_scan": True,
             "kalkulation": {"vk": 300, "max_gebot": 200, "gewinn_bei_max": 40}}
        a.update(extra)
        return a

    def test_faellig_nur_gruen_kurz_vor_ende_ungemeldet(self):
        from push import faellige
        auk = [self.auktion("1"), self.auktion("2", ampel="gelb"), self.auktion("3", in_min=150),
               self.auktion("4", gemeldet=True), self.auktion("5", in_min=-5),
               self.auktion("6", im_letzten_scan=False), self.auktion("7", in_min=110)]
        self.assertEqual([a["id"] for a in faellige(auk, self.JETZT)], ["1", "7"])

    def test_melden_markiert_und_begrenzt(self):
        from push import melde
        gesendet_an = []

        def sender(server, d):
            gesendet_an.append(d)
            return True
        daten = {"auktionen": [self.auktion(str(i), in_min=10 + i) for i in range(12)]}
        regeln = {"push": {"max_je_scan": 10}}
        self.assertEqual(melde(daten, regeln, "topic-x", self.JETZT, sender), (10, 0, 2))
        self.assertEqual(sum(1 for a in daten["auktionen"] if a.get("gemeldet")), 10)
        d = gesendet_an[0]
        self.assertEqual((d["topic"], d["click"]), ("topic-x", "https://www.ebay.de/itm/0"))
        self.assertIn("Max-Gebot 200 €", d["message"])
        self.assertIn("13:10 Uhr", d["message"])  # Berlin-Zeit
        # zweiter Lauf: nur die zwei zurückgestellten
        self.assertEqual(melde(daten, regeln, "topic-x", self.JETZT, sender), (2, 0, 0))

    def test_fehler_bleibt_ungemeldet_und_ohne_topic_aus(self):
        from push import melde
        daten = {"auktionen": [self.auktion("1")]}
        self.assertEqual(melde(daten, {}, "t", self.JETZT, lambda s, d: 1 / 0), (0, 1, 0))
        self.assertFalse(daten["auktionen"][0].get("gemeldet"))
        self.assertEqual(melde(daten, {}, "", self.JETZT, lambda s, d: True), (0, 0, 0))

    def test_gemeldet_ueberlebt_scan_und_veroeffentlichung(self):
        import seite
        jetzt = datetime.now(timezone.utc).replace(microsecond=0)
        d1 = fuehre_scan(MockApi(MOCK, jetzt, REGELN), REGELN, None, jetzt)
        bewertet = next(a for a in d1["auktionen"] if a.get("kalkulation"))
        bewertet["gemeldet"] = True
        haupt, neben = seite.teile_daten(d1)
        d2 = fuehre_scan(MockApi(MOCK, jetzt, REGELN), REGELN,
                         {"auktionen": haupt["auktionen"] + neben["auktionen"]}, jetzt)
        a2 = next(a for a in d2["auktionen"] if a["id"] == bewertet["id"])
        self.assertTrue(a2.get("gemeldet"))


class Link(unittest.TestCase):
    def test_kurzer_link_ohne_hash(self):
        from scan import normalisiere
        a = normalisiere({"itemId": "v1|860201157394|0",
                          "itemWebUrl": "https://www.ebay.de/itm/860201157394?hash=itemc847:g:aJU"})
        self.assertEqual(a["url"], "https://www.ebay.de/itm/860201157394")


if __name__ == "__main__":
    unittest.main()
