# -*- coding: utf-8 -*-
"""v3.9.1152 - Abwesenheit ohne Protokoll ist nicht gespeichert: die App meldet es SOFORT und klar.

GF-Entscheidung 29.11.2026 (Abwesenheiten-Protokoll, Punkt a): "Aenderung scheitert, wenn das Protokoll nicht
geschrieben werden kann: JA. Beides in einer Transaktion. Die App zeigt dann eine klare Meldung ("Konnte nicht
gespeichert werden - bitte Admin verstaendigen"), keine stille Fehlfunktion. Test dafuer."

DB-Seite (Entwurf ABS_PROTOKOLL_v1): der Schreibzugriff auf public.absences scheitert mit P0001 "ABS_PROTOKOLL ..."
-> PostgREST HTTP 400. Vorher: der Eintrag lief durch den 5er-Zaehler der Warteschlange, erst nach 5 Laeufen
verworfen, mit allgemeiner Meldung; der Kalender zeigte weiter den optimistischen (falschen) Stand.

Gemessen wird die ECHTE App in Chromium (Playwright), Harness wie tests/test_folge_1142.py: Supabase abgefangen
(nur erfundene Namen), fremde Adressen abgebrochen, Uhr fest.
  (1) POST /rest/v1/absences -> 400 ABS_PROTOKOLL: Meldung sichtbar, Eintrag in syncQueueFailed, nicht mehr in
      syncQueue, genau EIN Sendeversuch, Kalender nach dem Neuladen wieder leer am Tag.
  (2) DELETE -> 400 ABS_PROTOKOLL: dasselbe, der Tag ist nach dem Neuladen wieder belegt.
  (3) anderer 400er (ohne Marke): alter Weg - Wiederholzaehler, keine neue Meldung, nichts verworfen.
  (4) 500: voruebergehend - bleibt in der Warteschlange, kein Zaehler, keine Meldung.
  (5) Erkennung als reine Funktion (Adresse, Status, Marke).

Gegenprobe: EPK_1152_INDEX=<Datei> laesst die Tests gegen eine andere index.html laufen, z. B.
`git show 655bb41:index.html` (Stand 3.9.1150). Dort muessen (1), (2) und (5) rot sein, (3) und (4) gruen.
"""
import functools
import http.server
import io
import json
import os
import socketserver
import threading
import urllib.parse

import pytest

WURZEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MELDUNG = "Konnte nicht gespeichert werden – bitte Admin verständigen"
ABS_PROT_BODY = json.dumps({
    "code": "P0001", "details": None, "hint": None,
    "message": "ABS_PROTOKOLL Protokoll konnte nicht geschrieben werden (new row for relation \"absences_protokoll\" "
               "violates check constraint) - Aenderung nicht gespeichert"})
ANDERER_400 = json.dumps({"code": "23514", "details": None, "hint": None,
                          "message": "new row for relation \"absences\" violates check constraint \"absences_type_check\""})


def _index_pfad():
    return os.environ.get("EPK_1152_INDEX") or os.path.join(WURZEL, "index.html")


sync_api = pytest.importorskip("playwright.sync_api")

UHR = "2026-11-26T09:00:00"
WORKERS = [{"id": "t1", "name": "Testmann", "vorname": "Bernd", "role": "Monteur", "eintritt": "2020-01-01"},
           {"id": "t2", "name": "Musterfrau", "vorname": "Eva", "role": "Techniker", "eintritt": "2020-01-01"}]
USER = {"id": "1", "name": "Test Admin", "username": "admin", "email": "t@x", "role": "admin", "active": True,
        "monteur_id": None, "permissions": [], "perms_override": {}, "locked": False}
# eine fremde Abwesenheit, damit der Server-Stand nicht leer ist (leer laesst der Ladeeffekt den Cache stehen)
ANDERE_ABS = {"id": "Musterfrau_2026-11-10", "worker_id": "t2", "type": "urlaub", "from_date": "2026-11-10",
              "to_date": "2026-11-10", "status": "genehmigt", "hours": 8.5}
# 22.12.2026: exp aus UHR statt Date.now() - Init laeuft vor der festen Uhr mit echter Zeit; ab ~25 Tagen
# Abstand ueberlief setTimeout in der App (sofortiger Token-Refresh, POST /auth/v1/token). Siehe test_folge_1142.
INIT = """
try{
  var b=function(s){return btoa(s).replace(/=+$/,'');};
  var jwt=b(JSON.stringify({alg:"HS256",typ:"JWT"}))+"."+b(JSON.stringify({sub:"1",role:"authenticated",exp:Math.floor(new Date("2026-11-26T09:00:00").getTime()/1000)+86400}))+".sig";
  localStorage.setItem('epkolar_auth',JSON.stringify({at:jwt,rt:"r",exp:new Date("2026-11-26T09:00:00").getTime()+86400000}));
  localStorage.setItem('epkolar_user',JSON.stringify({id:"1",username:"admin",name:"Test Admin",role:"admin",permissions:[],perms_override:{}}));
}catch(e){}
"""


class _Still(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


@pytest.fixture(scope="module")
def server():
    srv = socketserver.TCPServer(("127.0.0.1", 0), functools.partial(_Still, directory=WURZEL))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield "http://127.0.0.1:%d/index.html" % srv.server_address[1]
    srv.shutdown()
    srv.server_close()


@pytest.fixture(scope="module")
def browser():
    with sync_api.sync_playwright() as pw:
        try:
            br = pw.chromium.launch()
        except Exception as e:  # pragma: no cover
            pytest.skip("Chromium nicht startbar: %s" % e)
        yield br
        br.close()


def _seite(browser, url, tabellen, antwort_abs):
    """antwort_abs: {Methode: (Status, Rumpf)} fuer schreibende Aufrufe auf /rest/v1/absences."""
    log = {"schreib": [], "abs_get": 0, "fremd": []}
    body = io.open(_index_pfad(), encoding="utf-8", newline="").read() if os.environ.get("EPK_1152_INDEX") else None

    def alles(route):
        req = route.request
        pu = urllib.parse.urlparse(req.url)
        if "/rest/v1/" in pu.path:
            tab = pu.path.split("/rest/v1/")[-1]
            if req.method == "OPTIONS":
                return route.fulfill(status=204, headers={"Access-Control-Allow-Origin": "*"})
            if req.method in ("GET", "HEAD"):
                if tab == "absences":
                    log["abs_get"] += 1
                return route.fulfill(status=200, content_type="application/json", body=json.dumps(tabellen.get(tab, [])))
            log["schreib"].append(req.method + " " + tab)
            if tab == "absences" and req.method in antwort_abs:
                st, rumpf = antwort_abs[req.method]
                if st < 300 and req.method == "POST":  # wie die DB: angenommene Zeile steht danach im Lesestand
                    zeile = json.loads(req.post_data or "{}")
                    tabellen.setdefault("absences", []).append(zeile)
                    rumpf = json.dumps([zeile])
                return route.fulfill(status=st, content_type="application/json", body=rumpf)
            return route.fulfill(status=200, content_type="application/json", body="[]")
        if pu.hostname == "127.0.0.1":
            if body is not None and pu.path.endswith("/index.html"):
                return route.fulfill(status=200, content_type="text/html; charset=utf-8", body=body)
            return route.continue_()
        if pu.hostname == "cdnjs.cloudflare.com" and req.method == "GET":
            return route.fallback()  # 30.11.: Bibliotheken lokal (Netz-Waechter tests/_netz.py), nicht ins Internet
        log["fremd"].append(req.method + " " + (pu.hostname or "") + pu.path)
        return route.abort()

    ctx = browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True,
                              device_scale_factor=2, service_workers="block")
    ctx.add_init_script(INIT)
    ctx.route("**/*", alles)
    s = ctx.new_page()
    s.clock.set_fixed_time(UHR)
    s.goto(url, wait_until="domcontentloaded")
    s.wait_for_function("() => [...document.querySelectorAll('.tab-bar button')].some(b => b.getAttribute('aria-label')==='Abwesenheiten')", timeout=40000)
    s.evaluate("() => [...document.querySelectorAll('.tab-bar button')].find(b=>b.getAttribute('aria-label')==='Abwesenheiten').click()")
    s.wait_for_function("() => document.body.innerText.includes('So gehts')", timeout=15000)
    s.wait_for_timeout(800)
    return ctx, s, log


TAG24 = r"""() => {
  const z = [...document.querySelectorAll('div[tabindex="0"]')].filter(d => /^24(\D|$)/.test(d.textContent.trim()) && getComputedStyle(d).cursor === 'pointer');
  return z.length === 1 ? z[0].textContent.trim() : 'zellen=' + z.length;
}"""
TAG24_FOKUS = r"""() => {
  const z = [...document.querySelectorAll('div[tabindex="0"]')].filter(d => /^24(\D|$)/.test(d.textContent.trim()) && getComputedStyle(d).cursor === 'pointer');
  if (z.length !== 1) return false;
  z[0].scrollIntoView({block: 'center'}); z[0].focus(); return document.activeElement === z[0];
}"""
BESTAETIGEN = r"""(re) => { const b = [...document.querySelectorAll('button')].find(x => new RegExp(re).test(x.textContent) && x.closest('body > div') && getComputedStyle(x.closest('body > div')).position === 'fixed'); if (b) { b.click(); return true; } return false; }"""
WS = r"""async () => { const q = (await ODB.load('syncQueue')) || []; return q.filter(x => /absences/.test(x.url || '')).map(x => ({m: x.method, u: x.url, r: x._retries || 0, id: x.body && x.body.id})); }"""
FAILED = r"""async () => { const q = (await ODB.load('syncQueueFailed')) || []; return q.filter(x => /absences/.test(x.url || '')).map(x => ({m: x.method, u: x.url, err: x.lastError || '', bk: x._bodyKeys, at: !!x.failedAt})); }"""
SICHTBAR = r"""(t) => document.body.innerText.includes(t)"""


def _eintragen(s):
    assert s.evaluate(TAG24) == "24", "Tag 24 vorher nicht leer - Probe ohne Aussage: %s" % s.evaluate(TAG24)
    assert s.evaluate(TAG24_FOKUS), "Kalendertag 24 nicht fokussierbar - Probe ohne Aussage"
    s.keyboard.press("Enter")
    s.wait_for_timeout(600)
    assert s.evaluate(BESTAETIGEN, " ganzer Tag$"), "Rueckfrage '<Typ> ganzer Tag' nicht gefunden"


def _sync_abwarten(s, log, methode, n=1, ms=12000):
    """wartet, bis n schreibende absences-Aufrufe dieser Methode gesendet wurden, dann bis der Lauf durch ist."""
    s.wait_for_function("() => true")
    schritt = 0
    while sum(1 for x in log["schreib"] if x == methode + " absences") < n and schritt < ms // 200:
        s.wait_for_timeout(200)
        schritt += 1
    assert sum(1 for x in log["schreib"] if x == methode + " absences") >= n, \
        "kein %s /rest/v1/absences gesendet - Probe ohne Aussage: %s" % (methode, log["schreib"])
    s.wait_for_function("() => !window._epkSyncInflight", timeout=10000)
    s.wait_for_timeout(1500)


def _noch_zwei_laeufe(s):
    for _ in range(2):
        s.evaluate("async () => { if (window.__doSync) await window.__doSync(); }")
        s.wait_for_function("() => !window._epkSyncInflight", timeout=10000)
        s.wait_for_timeout(500)


# ── (1) Anlegen scheitert am Protokoll ─────────────────────────────────────

def test_anlegen_ohne_protokoll_meldet_sofort_und_verwirft(browser, server):
    ctx, s, log = _seite(browser, server, {"workers": WORKERS, "users": [USER], "absences": [ANDERE_ABS]},
                         {"POST": (400, ABS_PROT_BODY)})
    try:
        assert not s.evaluate(SICHTBAR, MELDUNG), "Meldung schon vor dem Fehler sichtbar - Probe ohne Aussage"
        gets_vorher = log["abs_get"]
        _eintragen(s)
        s.wait_for_timeout(300)
        assert s.evaluate(TAG24) != "24", "Aufbau: Tag 24 nach dem Eintragen nicht belegt (optimistisch)"
        _sync_abwarten(s, log, "POST")
        assert s.evaluate(SICHTBAR, MELDUNG), "Meldung '%s' nach dem ersten Fehlschlag nicht sichtbar" % MELDUNG
        ws, fl = s.evaluate(WS), s.evaluate(FAILED)
        assert ws == [], "Eintrag liegt noch in der Warteschlange: %s" % ws
        assert len(fl) == 1 and fl[0]["m"] == "POST" and fl[0]["u"] == "/api/absences", fl
        assert "ABS_PROTOKOLL" in fl[0]["err"] and fl[0]["err"].startswith("HTTP400") and fl[0]["at"], fl
        assert "id" in (fl[0]["bk"] or ""), fl
        # Kalender: Server-Stand neu geladen, der optimistische Eintrag ist weg
        s.wait_for_function("(n) => true", arg=0)
        assert log["abs_get"] > gets_vorher, "Abwesenheiten wurden nach dem Fehlschlag nicht neu geladen"
        s.wait_for_timeout(800)
        assert s.evaluate(TAG24) == "24", "Kalender zeigt nach dem Fehlschlag weiter den falschen Stand: %s" % s.evaluate(TAG24)
        # kein sinnloses Wiederholen
        _noch_zwei_laeufe(s)
        assert log["schreib"].count("POST absences") == 1, log["schreib"]
        assert s.evaluate(SICHTBAR, MELDUNG), "Meldung nach weiteren Laeufen verschwunden"
    finally:
        ctx.close()


# ── (2) Loeschen scheitert am Protokoll ────────────────────────────────────

def test_loeschen_ohne_protokoll_meldet_sofort_und_zeigt_server_stand(browser, server):
    """Aufbau in EINER Sitzung: Tag 24 eintragen, der POST wird angenommen (steht danach im Lesestand wie in der DB).
    Dann scheitert das Loeschen am Protokoll -> die Zeile steht weiter in der DB, der Kalender muss sie wieder zeigen."""
    antwort = {"POST": (200, "[]")}
    tabellen = {"workers": WORKERS, "users": [USER], "absences": [ANDERE_ABS]}
    ctx, s, log = _seite(browser, server, tabellen, antwort)
    try:
        _eintragen(s)
        _sync_abwarten(s, log, "POST")
        assert s.evaluate(WS) == [] and s.evaluate(FAILED) == [], "Aufbau: Anlegen nicht sauber synchronisiert"
        assert len(tabellen["absences"]) == 2, tabellen["absences"]
        antwort["DELETE"] = (400, ABS_PROT_BODY)
        belegt = s.evaluate(TAG24)
        assert belegt != "24" and belegt.startswith("24"), "Aufbau: Tag 24 nicht als belegt geladen: %s" % belegt
        gets_vorher = log["abs_get"]
        assert s.evaluate(TAG24_FOKUS)
        s.keyboard.press("Enter")
        s.wait_for_timeout(600)
        assert s.evaluate(BESTAETIGEN, "^Löschen$"), "Loesch-Rueckfrage nicht gefunden"
        s.wait_for_timeout(300)
        assert s.evaluate(TAG24) == "24", "Aufbau: Tag 24 nach dem Loeschen nicht (optimistisch) leer"
        _sync_abwarten(s, log, "DELETE")
        assert s.evaluate(SICHTBAR, MELDUNG), "Meldung nach dem ersten Fehlschlag nicht sichtbar"
        ws, fl = s.evaluate(WS), s.evaluate(FAILED)
        assert ws == [], ws
        assert len(fl) == 1 and fl[0]["m"] == "DELETE" and fl[0]["u"].startswith("/api/absences/"), fl
        assert "ABS_PROTOKOLL" in fl[0]["err"], fl
        assert log["abs_get"] > gets_vorher, "Abwesenheiten wurden nach dem Fehlschlag nicht neu geladen"
        s.wait_for_timeout(800)
        assert s.evaluate(TAG24) == belegt, "Tag 24 zeigt nicht den Server-Stand (Eintrag steht noch in der DB): %s" % s.evaluate(TAG24)
        _noch_zwei_laeufe(s)
        assert log["schreib"].count("DELETE absences") == 1, log["schreib"]
    finally:
        ctx.close()


# ── (3) anderer 400er: alter Weg ───────────────────────────────────────────

def test_anderer_400_bleibt_beim_wiederholzaehler(browser, server):
    ctx, s, log = _seite(browser, server, {"workers": WORKERS, "users": [USER], "absences": [ANDERE_ABS]},
                         {"POST": (400, ANDERER_400)})
    try:
        _eintragen(s)
        _sync_abwarten(s, log, "POST")
        ws = s.evaluate(WS)
        assert len(ws) == 1 and ws[0]["m"] == "POST" and ws[0]["r"] == 1, ws
        assert s.evaluate(FAILED) == []
        assert not s.evaluate(SICHTBAR, MELDUNG)
        s.evaluate("async () => { if (window.__doSync) await window.__doSync(); }")
        s.wait_for_function("() => !window._epkSyncInflight", timeout=10000)
        s.wait_for_timeout(500)
        ws = s.evaluate(WS)
        assert len(ws) == 1 and ws[0]["r"] == 2, ws
        assert log["schreib"].count("POST absences") == 2, log["schreib"]
        assert not s.evaluate(SICHTBAR, MELDUNG)
        assert s.evaluate(TAG24) != "24", "alter Weg: der optimistische Eintrag bleibt bis zum Verwerfen stehen"
    finally:
        ctx.close()


# ── (4) 500: voruebergehend, unveraendert ──────────────────────────────────

def test_500_bleibt_voruebergehend(browser, server):
    ctx, s, log = _seite(browser, server, {"workers": WORKERS, "users": [USER], "absences": [ANDERE_ABS]},
                         {"POST": (500, json.dumps({"message": "ABS_PROTOKOLL im 500er zaehlt nicht"}))})
    try:
        _eintragen(s)
        _sync_abwarten(s, log, "POST")
        ws = s.evaluate(WS)
        assert len(ws) == 1 and ws[0]["m"] == "POST" and ws[0]["r"] == 0, ws
        assert s.evaluate(FAILED) == []
        assert not s.evaluate(SICHTBAR, MELDUNG)
    finally:
        ctx.close()


# ── (5) Erkennung als reine Funktion ───────────────────────────────────────

ERKENNUNG = r"""() => { const f = window._absProtokollFehler; if (typeof f !== 'function') return 'fehlt';
  const M = 'HTTP400 {"code":"P0001","message":"ABS_PROTOKOLL Protokoll konnte nicht geschrieben werden (x) - Aenderung nicht gespeichert"}';
  return [
    f({url: '/api/absences'}, M), f({url: '/api/absences/Testmann_2026-11-24'}, M), f({url: '/api/absences/a%20b'}, M),
    f({url: '/api/absence-files'}, M), f({url: '/api/entries'}, M), f({url: '/api/absencesX'}, M),
    f({url: '/api/absences'}, 'HTTP400 {"code":"23514","message":"check"}'),
    f({url: '/api/absences'}, M.replace('HTTP400', 'HTTP500')), f({url: '/api/absences'}, 'Failed to fetch ABS_PROTOKOLL'),
    f({url: '/api/absences'}, 'Auth:401'), f(null, M), f({url: '/api/absences'}, null)
  ]; }"""


def test_erkennung_nur_absences_4xx_mit_marke(browser, server):
    ctx, s, log = _seite(browser, server, {"workers": WORKERS, "users": [USER]}, {})
    try:
        r = s.evaluate(ERKENNUNG)
        assert r == [True, True, True, False, False, False, False, False, False, False, False, False], r
        assert s.evaluate("() => ABS_PROTOKOLL_MELDUNG") == MELDUNG
    finally:
        ctx.close()
