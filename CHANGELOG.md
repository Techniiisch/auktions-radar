# Changelog

Versionsschema MAJOR.MINOR.PATCH. 0.x = ungetestet.

## [0.7.1] – 2026-12-04
### Behoben
- „Zur Auktion“ öffnete auf dem iPhone eine Fehlerseite. Links haben jetzt die kurze Form `ebay.de/itm/Nummer`, ohne den Zusatz `?hash=…` (App und Push)

## [0.7.0] – 2026-12-04
### Zeitplan + Push (Schritt 5)
- Scan läuft automatisch alle 30 min von 6–23 Uhr (Berlin), ca. 36 Scans ≈ 1.260 Abrufe/Tag
- Push über ntfy für grüne Auktionen weniger als 2 h vor Ende, jede Auktion nur einmal, höchstens 10 je Scan. Tippen öffnet die eBay-Auktion
- Topic nur als GitHub Secret `NTFY_TOPIC`. Ohne Secret ist der Push aus
- Push rechnet mit den Standardwerten aus `regeln.json`, nicht mit den App-Einstellungen am iPhone

## [0.6.0] – 2026-12-04
### Performance
- Daten aufgeteilt: `auktionen.json` (nur mit Richtpreis, lädt sofort) und `ohne_preis.json` (lädt erst beim Antippen von „Ohne Preis“). Kompakt gespeichert, nur benötigte Felder. Hochrechnung bei 3.800 Auktionen: Startdatei ca. 3 MB → ca. 90–150 KB
- Gebotsverlauf nur noch für Auktionen mit Richtpreis
- Vorschaubilder in kleiner eBay-Größe (s-l140)
- Restzeit wird jede Minute direkt aktualisiert, die Liste wird nicht mehr neu gezeichnet (kein Springen beim Scrollen)
### Updates
- Workflow „Scan + Veröffentlichen“ startet auch bei jedem Push auf App/Scanner/Regeln → Änderungen nach 1–2 Minuten online
- App erkennt neue Versionen und lädt sich automatisch neu; Seite wird zuerst aus dem Netz geladen (offline aus dem Cache)
- Nächster Scan liest den letzten Stand aus beiden veröffentlichten Dateien (`scan.py --alt`)

## [0.5.3] – 2026-12-04
### Geändert
- Jede Karte hat einen deutlichen Knopf „Zur Auktion ↗“; auch der Titel ist ein Link
- Fehlt die eBay-URL, wird der Link aus der Artikelnummer gebaut (App und Scanner)

## [0.5.2] – 2026-12-04
### Geändert
- Karte zeigt „Gewinn bei Max“ (Gewinn, wenn du zum empfohlenen Max-Gebot gewinnst) statt „Gewinn jetzt“
- Sortierung „Höchster Gewinn“ entfernt (bezog sich auf den Gewinn beim aktuellen Gebot)
- Scanner liefert zusätzlich `gewinn_bei_max`

## [0.5.1] – 2026-12-04
### Behoben
- Einstellungen: Enter in einem Feld setzte alles auf Standard zurück (erster Knopf war „Standard“). Enter speichert jetzt; „Standard“ füllt nur die Felder, „Abbrechen“ neu.
- Zahlenfelder akzeptieren deutsches Komma („3,5“); ungültige oder leere Eingaben werden angezeigt statt als 0 gespeichert
- „Mehr anzeigen (-58 weitere)“ war sichtbar, obwohl ausgeblendet
- Suche zeichnet erst nach kurzer Tipp-Pause neu (flüssiger bei vielen Auktionen)

## [0.5.0] – 2026-12-04
### Neu
- iPhone-App (PWA) in `app/`: Ansichten „Versand DE“ und „Abholung ≤ 100 km“, Ampel-Filter mit Zählern, Suche, Sortierung (Endzeit, Gewinn, Luft bis Max), Restzeit, Gerät/Variante, Bastler- und „Variante unklar“-Hinweise, Link zu eBay
- Einstellungen lokal am Gerät (Steuer-Modus, Mindestgewinn, Risiko, Bastler-Risiko, Verpackung); Max-Gebot wird in der App neu berechnet, bei Abholung ohne Versand
- „Zuletzt aktualisiert“ mit Warnung ab 6 h, Version im Footer, Offline-Hülle per Service Worker, Icons
- `scanner/seite.py` baut die Seite; Workflow „Scan + Veröffentlichen“ (manuell) für GitHub Pages, holt vorher den letzten Stand für den Gebotsverlauf

## [0.4.0] – 2026-12-04
### Neu
- Erster echter Testlauf erfolgreich (Lauf #5): 3.800 Auktionen < 48 h, 34 Abrufe je Scan (ca. 1.190/Tag)
- eBay-Kategorie-IDs in `regeln.json` eingetragen (Kategoriebaum EBAY_DE 77)
### Geändert
- Seitenlimit je Suche 5 → 8 (Kopfhörer/Lautsprecher/iPhone liegen nahe 1.000 Treffern)
- Testdaten-Mock bildet eBay-IDs auf Kategorie-Kürzel ab

## [0.3.1] – 2026-12-04
### Behoben
- Schlüssel werden von Leerzeichen/Zeilenumbrüchen befreit
- Schlüssel-Diagnose im Testlauf (nur Format, keine Werte)

## [0.3.0] – 2026-12-04
### Neu
- `scanner/kategorien.py`: prüft die Schlüssel und schlägt eBay-Kategorie-IDs vor (Taxonomy API)
- Workflow „Testlauf (manuell)“: Tests, Kategorien, ein echter Scan; Protokoll nur mit Zahlen, Ergebnis als Artefakt (1 Tag)
### Geändert
- Scanner: Fehler einer Suche brechen den Scan nicht mehr ab; Statistik je Kategorie und Hochrechnung der Abrufe/Tag

## [0.2.0] – 2026-12-02
### Neu
- Scanner (`scanner/scan.py`, Python, ohne Zusatzpakete): Kategorien-Suche über die Browse API (Versand DE + eigene Abholsuche ≤ 100 km), nur Auktionen < 48 h
- Zuordnung per Titel-Muster, Speicher-/RAM-/Größen-/Mobilfunk-Erkennung aus dem Titel, Bastlerware mit 20 % Risiko und Reparaturabzug
- Max-Gebot für Privat / Kleinunternehmer / §25a, Ampel grün/gelb/rot/grau
- Laufende Aktualisierung mit Gebotsverlauf; beendete Auktionen und Daten > 6 h werden gelöscht
- Mock-Modus mit nachgebauten Testdaten, 17 Tests
### Geändert
- `regeln.json`: Ampel-Grenze, Versand-Pauschale bei unbekanntem Versand, Seitenlimit; iPad-Muster gelockert
- Scan-Ergebnisse werden nicht committet

## [0.1.0] – 2026-12-02
### Neu
- Storyboard (CLAUDE.md) inkl. Lizenzprüfung eBay API und Entscheidung Variante A
- `regeln.json`: 9 Kategorien, 15 Geräte mit Richtpreisen, Speicher-/RAM-Aufpreisen, Reparaturkosten, Bastlerware-Regeln
- Ordnerstruktur für Scanner, App, Daten, Workflows
