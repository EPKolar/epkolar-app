"""Gemeinsame Ausnahme der Browser-Tests fuer die Versionsmeldung app_start (3.9.1146, GF 29.11. "2 ja").

Vorher (5 Dateien): jeder POST, dessen Text irgendwo '"action":"app_start"' enthielt, galt nicht als Schreibvorgang -
beliebig oft, mit beliebigen weiteren Feldern, auch als Liste mit anderen Zeilen. Jetzt (30.11.2026, angezogen):
ausgenommen ist NUR
  * POST auf .../rest/v1/activity_log,
  * Text = EIN JSON-Objekt mit genau user_id, action, entity_type, entity_id, details,
  * action=app_start, entity_type=system, entity_id start|resume,
  * details = JSON-Objekt mit genau ver, geraet, pwa, sid,
  * und hoechstens EINMAL je Browser-Kontext (die App sperrt je Benutzer+Sitzung+Version+Tag).
Alles andere zaehlt weiter als Schreibvorgang. Gegenproben: tests/test_startmeldung_abgelehnt_v1146.py.
"""
import json
import urllib.parse

KOPF = ["action", "details", "entity_id", "entity_type", "user_id"]
DETAILS = ["geraet", "pwa", "sid", "ver"]


def ist_form(methode, url, text):
    if methode != "POST" or not urllib.parse.urlparse(url).path.endswith("/rest/v1/activity_log"):
        return False
    try:
        b = json.loads(text or "")
    except ValueError:
        return False
    if not isinstance(b, dict) or sorted(b) != KOPF:
        return False
    if b["action"] != "app_start" or b["entity_type"] != "system" or b["entity_id"] not in ("start", "resume"):
        return False
    try:
        d = json.loads(b["details"]) if isinstance(b["details"], str) else None
    except ValueError:
        return False
    return isinstance(d, dict) and sorted(d) == DETAILS


def ist_startmeldung(req, zaehler=None):
    """True nur fuer die EINE erlaubte Startmeldung. zaehler: Liste je Kontext; ohne Angabe am Kontext der Seite."""
    if not ist_form(req.method, req.url, req.post_data):
        return False
    if zaehler is None:
        try:
            ctx = req.frame.page.context
        except Exception:
            return False  # Herkunft unklar -> zaehlt als Schreibvorgang (streng)
        zaehler = getattr(ctx, "_epk_startmeldungen", None)
        if zaehler is None:
            zaehler = []
            ctx._epk_startmeldungen = zaehler
    if zaehler:
        return False  # zweite Meldung im selben Kontext -> Schreibvorgang
    zaehler.append(req.post_data)
    return True
