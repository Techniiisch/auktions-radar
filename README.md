# Auktions-Radar

Findet laufende eBay.de-Auktionen (Apple, Audio/HiFi), hält sie aktuell und berechnet ein Max-Gebot aus eigenen Richtpreisen. Kein automatisches Bieten.

Status: **0.x – ungetestet**

## Aufbau
- `scanner/` – Abruf über die eBay Browse API (läuft per GitHub Actions)
- `daten/` – aktuelle Scan-Ergebnisse (nur offene Auktionen, beendete werden gelöscht)
- `app/` – iPhone-App (PWA) für GitHub Pages
- `regeln.json` – Kategorien, Geräte, Richtpreise, Kalkulation
- `.github/workflows/` – Zeitplan

## Scanner lokal ausprobieren
```bash
python3 scanner/scan.py --mock                   # Testdaten, kein eBay-Abruf
python3 -m unittest discover -s scanner          # Tests
```
Ergebnis: `daten/auktionen.json` (wird nicht committet).

App lokal ansehen:
```bash
python3 scanner/seite.py && python3 -m http.server 8765 --directory _site
```

## Schlüssel
eBay-Schlüssel liegen nur als GitHub Secrets vor (`EBAY_CLIENT_ID`, `EBAY_CLIENT_SECRET`), nie im Code.

## Hinweis
Preisangaben sind eigene Schätzungen, nicht aus eBay-Daten abgeleitet.
