"""Push über ntfy: nur grüne Auktionen kurz vor Ende, jede nur einmal.

Das Topic kommt ausschließlich aus der Umgebungsvariable NTFY_TOPIC (GitHub Secret),
weil jeder, der das Topic kennt, die Nachrichten mitlesen kann.
"""
import json
import urllib.request
from datetime import datetime, timedelta, timezone

try:
    from zoneinfo import ZoneInfo
    BERLIN = ZoneInfo("Europe/Berlin")
except Exception:  # ohne Zeitzonendaten: UTC anzeigen
    BERLIN = timezone.utc


def _zeit(text):
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def _euro(wert):
    return f"{wert:,.0f} €".replace(",", ".")


def faellige(auktionen, jetzt, vor_ende_std=2):
    """Grün, im letzten Scan gesehen, noch nicht gemeldet, endet in < vor_ende_std."""
    grenze = jetzt + timedelta(hours=vor_ende_std)
    out = []
    for a in auktionen:
        if a.get("ampel") != "gruen" or a.get("gemeldet") or not a.get("im_letzten_scan", True):
            continue
        if not a.get("ende") or not a.get("kalkulation"):
            continue
        if jetzt < _zeit(a["ende"]) <= grenze:
            out.append(a)
    return sorted(out, key=lambda a: a["ende"])


def nachricht(a, topic, jetzt):
    k = a["kalkulation"]
    ende = _zeit(a["ende"])
    minuten = max(0, int((ende - jetzt).total_seconds() // 60))
    rest = f"{minuten // 60} h {minuten % 60:02d} min" if minuten >= 60 else f"{minuten} min"
    art = "nur Abholung" if a.get("nur_abholung") else (
        "Versand " + (_euro(a["versand"]) if a.get("versand") is not None else "unbekannt"))
    zeilen = [
        f"Gebot {_euro(a['gebot'])} ({a.get('gebote', 0)} Gebote) · Max-Gebot {_euro(k['max_gebot'])}",
        f"Gewinn bei Max {_euro(k.get('gewinn_bei_max', 0))} · VK-Schätzung {_euro(k['vk'])}",
        f"Endet {ende.astimezone(BERLIN):%H:%M} Uhr (in {rest}) · {art}",
    ]
    if a.get("bastler"):
        zeilen.append("Bastlerware")
    return {
        "topic": topic,
        "title": a.get("titel", "Auktion")[:120],
        "message": "\n".join(zeilen),
        "click": a.get("url") or "",
        "tags": ["green_circle"],
        "priority": 4,
    }


def sende_ntfy(server, daten, timeout=15):
    req = urllib.request.Request(server.rstrip("/"), data=json.dumps(daten).encode("utf-8"),
                                 headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return 200 <= r.status < 300


def melde(daten, regeln, topic, jetzt, sender=sende_ntfy):
    """Sendet fällige Meldungen, markiert sie als gemeldet. Gibt (gesendet, fehler, übrig) zurück."""
    cfg = regeln.get("push", {})
    if not topic or not cfg.get("aktiv", True):
        return 0, 0, 0
    liste = faellige(daten.get("auktionen", []), jetzt, cfg.get("vor_ende_std", 2))
    max_n = cfg.get("max_je_scan", 10)
    gesendet = fehler = 0
    for a in liste[:max_n]:
        try:
            ok = sender(cfg.get("server", "https://ntfy.sh"), nachricht(a, topic, jetzt))
        except Exception:
            ok = False
        if ok:
            a["gemeldet"] = True
            gesendet += 1
        else:
            fehler += 1
    return gesendet, fehler, max(0, len(liste) - max_n)
