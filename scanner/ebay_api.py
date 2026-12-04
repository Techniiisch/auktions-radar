"""Zugriff auf die eBay Browse API (nur Standardbibliothek) und ein Mock für Tests."""
import base64
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

API = "https://api.ebay.com"
SCOPE = "https://api.ebay.com/oauth/api_scope"


class ApiFehler(RuntimeError):
    pass


class EbayApi:
    """Client-Credentials-Zugang (kein eBay-Login nötig). Zählt Browse-Abrufe."""

    def __init__(self, client_id, client_secret, marktplatz="EBAY_DE", timeout=30):
        client_id, client_secret = (client_id or "").strip(), (client_secret or "").strip()
        if not client_id or not client_secret:
            raise ApiFehler("EBAY_CLIENT_ID / EBAY_CLIENT_SECRET fehlen (GitHub Secrets).")
        self._id, self._secret = client_id, client_secret
        self.marktplatz = marktplatz
        self.timeout = timeout
        self.abrufe = 0
        self._token, self._token_bis = None, 0.0

    def _hole_token(self):
        if self._token and time.time() < self._token_bis - 60:
            return self._token
        auth = base64.b64encode(f"{self._id}:{self._secret}".encode()).decode()
        daten = urllib.parse.urlencode({"grant_type": "client_credentials", "scope": SCOPE}).encode()
        anfrage = urllib.request.Request(
            API + "/identity/v1/oauth2/token", data=daten, method="POST",
            headers={"Authorization": "Basic " + auth,
                     "Content-Type": "application/x-www-form-urlencoded"})
        antwort = self._senden(anfrage)
        self._token = antwort["access_token"]
        self._token_bis = time.time() + int(antwort.get("expires_in", 7200))
        return self._token

    def _senden(self, anfrage, versuche=3):
        for versuch in range(versuche):
            try:
                with urllib.request.urlopen(anfrage, timeout=self.timeout) as r:
                    return json.loads(r.read().decode("utf-8"))
            except urllib.error.HTTPError as e:
                text = e.read().decode("utf-8", "replace")[:500]
                if e.code in (429, 500, 502, 503, 504) and versuch < versuche - 1:
                    time.sleep(2 ** versuch * 2)
                    continue
                # Fehlertext nie mit Schlüsseln ausgeben – eBay liefert hier keine.
                raise ApiFehler(f"HTTP {e.code}: {text}") from None
            except urllib.error.URLError as e:
                if versuch < versuche - 1:
                    time.sleep(2 ** versuch * 2)
                    continue
                raise ApiFehler(f"Netzwerkfehler: {e.reason}") from None
        raise ApiFehler("Unbekannter Fehler")

    def get(self, pfad, params):
        token = self._hole_token()
        url = API + pfad + "?" + urllib.parse.urlencode(params)
        anfrage = urllib.request.Request(url, headers={
            "Authorization": "Bearer " + token,
            "X-EBAY-C-MARKETPLACE-ID": self.marktplatz,
            "Accept-Language": "de-DE",
        })
        return self._senden(anfrage)

    def suche(self, params):
        """item_summary/search. params: dict mit category_ids, filter, sort, limit, offset ..."""
        self.abrufe += 1
        return self.get("/buy/browse/v1/item_summary/search", params)


class MockApi:
    """Liefert Testdaten statt echter Abrufe.

    Datei-Aufbau: {"<kategorie>": {"versand": [items], "abholung": [items]}}
    itemEndDate darf relativ angegeben werden: "+5h", "-1h" (ab jetzt).
    """

    def __init__(self, pfad, jetzt=None, regeln=None):
        with open(pfad, encoding="utf-8") as f:
            self._daten = json.load(f)
        # Testdaten sind nach Kategorie-Kürzel sortiert; eBay-IDs darauf abbilden.
        self._kuerzel = {str(k.get("ebay_kategorie_id")): k["id"]
                         for k in (regeln or {}).get("kategorien", []) if k.get("ebay_kategorie_id")}
        self._jetzt = jetzt or datetime.now(timezone.utc)
        self.abrufe = 0

    def _zeit(self, wert):
        if isinstance(wert, str) and wert[:1] in "+-" and wert.endswith("h"):
            t = self._jetzt + timedelta(hours=float(wert[:-1]))
            return t.strftime("%Y-%m-%dT%H:%M:%S.000Z")
        return wert

    def suche(self, params):
        self.abrufe += 1
        art = "abholung" if "pickupPostalCode" in params.get("filter", "") else "versand"
        kat = self._kuerzel.get(params["category_ids"], params["category_ids"])
        items = self._daten.get(kat, {}).get(art, [])
        offset, limit = int(params.get("offset", 0)), int(params.get("limit", 200))
        seite = [dict(i, itemEndDate=self._zeit(i.get("itemEndDate"))) for i in items[offset:offset + limit]]
        return {"total": len(items), "offset": offset, "limit": limit, "itemSummaries": seite}
