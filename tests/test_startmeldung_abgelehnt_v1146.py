"""Versionsmeldung app_start (3.9.1146): abgelehnt -> App laedt normal; dazu Gegenproben fuer die strenge Ausnahme.

1. Ohne Browser: tests/_startmeldung.ist_form/ist_startmeldung nehmen NUR die vereinbarte Form EINMAL aus
   (zweite Meldung, Zusatzfeld, Liste, falscher Pfad, PATCH, fremde Aktion, details mit Zusatzfeld -> Schreibvorgang).
2. Im Browser: activity_log antwortet 403 / 500 / Verbindung weg. Die App startet trotzdem normal (Reiter sichtbar,
   kein Seitenfehler), die Meldung ging genau einmal raus, und die Sperre bleibt nicht im Speicher haengen
   (__EPK_VERLOG wieder leer, epk_verlog nicht gesetzt -> naechster Start versucht es erneut).
3. Gegenprobe: dieselbe Messung gegen eine Fassung ohne .catch() -> Seitenfehler (der Test kann rot werden).
"""
import io
import json
import os
import types

import pytest

import test_projektzeit_viertel_v1124 as pz
from _startmeldung import ist_form, ist_startmeldung

sync_api = pytest.importorskip("playwright.sync_api")
server, browser = pz.server, pz.browser  # dieselben Fixtures (lokaler Server, Chromium)

URL = "https://x.supabase.co/rest/v1/activity_log"
GUT = json.dumps({"user_id": "7", "action": "app_start", "entity_type": "system", "entity_id": "start",
                  "details": json.dumps({"ver": "3.9.1150-supabase", "geraet": "Android", "pwa": True, "sid": "abcd1234"})})


def _req(text, methode="POST", url=URL):
    return types.SimpleNamespace(method=methode, url=url, post_data=text)


def _mit(**aend):
    b = json.loads(GUT)
    b.update(aend)
    return json.dumps(b)


def test_ausnahme_nur_genau_die_vereinbarte_form():
    assert ist_form("POST", URL, GUT)
    assert ist_form("POST", URL, _mit(entity_id="resume"))
    falsch = {
        "Zusatzfeld": _mit(extra=1),
        "Liste": json.dumps([json.loads(GUT), {"action": "loeschen"}]),
        "fremde Aktion": _mit(action="app_start_x"),
        "entity_type": _mit(entity_type="time_entries"),
        "entity_id": _mit(entity_id="w1"),
        "details Zusatzfeld": _mit(details=json.dumps({"ver": "x", "geraet": "x", "pwa": 1, "sid": "x", "ua": "Mozilla"})),
        "details kein JSON": _mit(details="{kaputt"),
        "kein JSON": "action=app_start",
        "Teilwort im Text": '{"note":"\\"action\\":\\"app_start\\""}',
    }
    for name, text in falsch.items():
        assert not ist_form("POST", URL, text), name
    assert not ist_form("PATCH", URL, GUT)
    assert not ist_form("POST", "https://x.supabase.co/rest/v1/time_entries", GUT)
    assert not ist_form("POST", "https://x.supabase.co/rest/v1/activity_log_x", GUT)


def test_zweite_meldung_zaehlt_als_schreibvorgang():
    z = []
    assert ist_startmeldung(_req(GUT), z)
    assert not ist_startmeldung(_req(GUT), z)
    assert not ist_startmeldung(_req(_mit(entity_id="resume")), z)
    assert len(z) == 1


def _lauf(browser, url, antwort, index_body=None):
    meldungen, schreib = [], []

    def rest(route):
        req = route.request
        if req.method == "OPTIONS":
            return route.fulfill(status=204, headers={"Access-Control-Allow-Origin": "*"})
        tab = req.url.split("/rest/v1/")[-1].split("?")[0]
        if req.method in ("GET", "HEAD"):
            return route.fulfill(status=200, content_type="application/json", body=json.dumps(pz.TABELLEN.get(tab, [])))
        if tab == "activity_log" and ist_form(req.method, req.url, req.post_data) and json.loads(req.post_data)["action"] == "app_start":
            meldungen.append(req.post_data)
            if antwort == "weg":
                return route.abort("connectionreset")
            return route.fulfill(status=antwort, content_type="application/json", body='{"message":"abgelehnt (Test)"}')
        schreib.append(req.method + " " + tab)
        return route.fulfill(status=200, content_type="application/json", body="[]")

    ctx = browser.new_context(viewport={"width": 390, "height": 844}, service_workers="block")
    ctx.add_init_script(pz.INIT)
    ctx.route("**/auth/v1/**", lambda r: r.abort())
    ctx.route("**/functions/v1/**", lambda r: r.abort())
    ctx.route("**/rest/v1/**", rest)
    if index_body is not None:
        ctx.route("**/index.html", lambda r: r.fulfill(status=200, content_type="text/html; charset=utf-8", body=index_body))
    s = ctx.new_page()
    s.clock.set_fixed_time(pz.UHR)
    fehler = []
    s.on("pageerror", lambda e: fehler.append(str(e)[:200]))
    try:
        s.goto(url, wait_until="domcontentloaded")
        s.wait_for_function("() => !!document.querySelector('main') && [...document.querySelectorAll('.bottom-nav button, .tab-bar button')]"
                            ".some(b => b.getBoundingClientRect().height > 0)", timeout=40000)
        # bis die Meldung beantwortet ist und die App darauf reagiert hat (Sperre geloest), hoechstens 15 s
        try:
            s.wait_for_function("() => window.__EPK_VERLOG === ''", timeout=15000)
        except sync_api.TimeoutError:
            pass  # Zustand wird unten gemessen und geprueft
        zustand = s.evaluate("() => ({verlog: window.__EPK_VERLOG, ls: localStorage.getItem('epk_verlog'),"
                             " reiter: [...document.querySelectorAll('.bottom-nav button, .tab-bar button')].filter(b => b.getBoundingClientRect().height > 0).length})")
    finally:
        ctx.close()
    return meldungen, schreib, fehler, zustand


@pytest.mark.parametrize("antwort", [403, 500, "weg"])
def test_startmeldung_abgelehnt_app_laedt_normal(browser, server, antwort):
    meldungen, schreib, fehler, z = _lauf(browser, server, antwort)
    assert len(meldungen) == 1, meldungen  # die Meldung wurde wirklich versucht (sonst beweist der Test nichts)
    assert fehler == [], fehler
    assert z["reiter"] >= 2, z
    assert z["verlog"] == "" and z["ls"] is None, z  # Sperre geloest, naechster Start versucht es erneut
    assert schreib == [], schreib


def test_gegenprobe_ohne_catch_wird_rot(browser, server):
    quelle = io.open(os.path.join(pz.WURZEL, "index.html"), encoding="utf-8", newline="").read()
    alt = '.catch(()=>{if(window.__EPK_VERLOG===key)window.__EPK_VERLOG="";});'
    assert quelle.count(alt) == 1
    kaputt = quelle.replace(alt, ";")
    meldungen, schreib, fehler, z = _lauf(browser, server, "weg", index_body=kaputt)
    assert len(meldungen) == 1, meldungen
    # ohne .catch: unbehandelte Ablehnung (Seitenfehler) UND die Sperre bleibt haengen -> der Haupttest waere rot
    assert fehler and z["verlog"] not in ("", None), (fehler, z)
