# Changelog

Versionsschema MAJOR.MINOR.PATCH. 0.x = ungetestet.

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
