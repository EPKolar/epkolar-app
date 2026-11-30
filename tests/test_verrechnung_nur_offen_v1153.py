# -*- coding: utf-8 -*-
"""Buero-Portal > Verrechnung, Haken "nur offen" (v3.9.1153, Sebastian 30.11.2026) - im ECHTEN Browser.

Befund 30.11. (Playwright gegen 3.9.1142): mit "nur offen" verschwand ein Auftrag SOFORT, sobald der letzte Wochen-Haken
gesetzt oder "voll verrechnet" gespeichert war - ohne Hinweis, ohne Rueckweg (Haken nicht mehr sichtbar).
Kur: gerade veraenderte Auftraege bleiben stehen (Vermerk data-vr-frisch + Knopf Rueckgaengig), bis "nur offen" neu
gesetzt oder die Ansicht verlassen wird. Rueckgaengig stellt den Stand VORHER wieder her (nur verrechnung/_haken).

Gemessen (Supabase abgefangen, Testdaten, Schreibvorgaenge in einer Testtabelle im Speicher):
  * nur offen AN + alle Wochen-Haken -> Auftrag bleibt, Vermerk sichtbar; Rueckgaengig -> Haken wieder weg, Auftrag offen.
  * nur offen AN + Erfassen "voll verrechnet" -> Auftrag bleibt; Rueckgaengig -> Verrechnungsstand-Zeile wieder geloescht.
  * "nur offen" aus- und wieder einschalten -> Filter gilt wieder streng, der verrechnete Auftrag ist weg.
  * nur offen AUS -> kein Vermerk (nichts verdeckt).
Gegenprobe: dieselbe Messung gegen den Live-Stand 5ac7c58 (3.9.1142) findet den verschwundenen Auftrag.
"""
import json
import os
import subprocess
import urllib.parse

import pytest

import test_bueroportal_p15_leiste_browser as bp
from _startmeldung import ist_startmeldung

sync_api = pytest.importorskip("playwright.sync_api")
server, browser = bp.server, bp.browser
WURZEL = bp.WURZEL
ALT = "5ac7c58"

PROJ = [{"id": "p1", "nr": "PA100", "name": "Testbaustelle Krems", "kunde": "Testkunde", "status": "aktiv", "type": "projekt"},
        {"id": "p2", "nr": "PA200", "name": "Zweitbaustelle Tulln", "kunde": "Testkunde", "status": "aktiv", "type": "projekt"}]
TE = [{"id": "e%d" % i, "worker_id": "t1", "project_id": pid, "date": d, "hours": 8, "von": "07:00", "bis": "15:30", "taetigkeit": "Montage",
       "gewerk": "elektro", "pause": 30, "bemerkung": ""}
      for i, (pid, d) in enumerate([("p1", "2026-10-06"), ("p1", "2026-10-13"), ("p2", "2026-10-07"), ("p2", "2026-10-15")])]

ZUSTAND = """() => { const t=document.body.innerText; return {pa100: t.indexOf('PA100')>=0, pa200: t.indexOf('PA200')>=0,
  frisch: document.querySelectorAll('[data-vr-frisch]').length, rueck: document.querySelectorAll('[data-vr-rueckgaengig]').length}; }"""
NUR_OFFEN = """(an) => { const l=[...document.querySelectorAll('label')].find(x=>/nur offen/i.test(x.textContent||'')); if(!l) return null;
  const i=l.querySelector('input[type=checkbox]'); if(i.checked!==an) i.click(); return i.checked; }"""
ZEILE_KNOPF = """([nr, welcher]) => { const z=[...document.querySelectorAll('[data-vr-auftrag]')].find(d=>(d.textContent||'').indexOf(nr)>=0);
  if(!z) return 'keine Zeile'; const kn=[...z.querySelectorAll('button')];
  const k = welcher==='pfeil' ? kn.find(x=>x.hasAttribute('aria-expanded')) : welcher==='rueck' ? z.querySelector('[data-vr-rueckgaengig]') : kn.find(x=>/Erfassen/.test(x.textContent||''));
  if(!k) return 'kein Knopf'; k.click(); return 'ok'; }"""
VOLL_SPEICHERN = """() => { const l=[...document.querySelectorAll('label')].find(x=>/voll verrechnet/i.test(x.textContent||'') && x.getBoundingClientRect().height>0);
  if(!l) return 'kein Haken voll'; const i=l.querySelector('input[type=checkbox]'); if(!i.checked) i.click();
  const s=[...document.querySelectorAll('button')].find(x=>/^Speichern$/.test((x.textContent||'').trim()) && x.getBoundingClientRect().height>0); if(!s) return 'kein Speichern'; s.click(); return 'ok'; }"""
HAKEN_ALLE = """() => { const h=[...document.querySelectorAll('[data-vr-kw-haken]')].filter(x=>!x.checked && !x.disabled && x.getBoundingClientRect().height>0); if(h.length){h[0].click(); return h.length;} return 0; }"""


def _index(alt=False):
    if not alt:
        with open(os.path.join(WURZEL, "index.html"), "rb") as f:
            return f.read()
    r = subprocess.run(["git", "-C", WURZEL, "show", ALT + ":index.html"], capture_output=True)
    if r.returncode != 0:
        pytest.skip("Altstand %s nicht im Repo" % ALT)
    return r.stdout


def _oeffnen(browser, url, body, kaputt=None):
    db = {"verrechnung": [], "verrechnung_haken": []}
    daten = dict(bp.DATEN, projects=PROJ, time_entries=TE, verrechnung=db["verrechnung"], verrechnung_haken=db["verrechnung_haken"])
    log = {"schreib": [], "fehler": []}

    def _passt(z, q):
        return all(str(z.get(k)) == v[3:] for k, v in urllib.parse.parse_qsl(q) if v.startswith("eq."))

    def weiter(route):
        req = route.request
        u = req.url
        if u.startswith("http://127.0.0.1"):
            return route.continue_()
        if "/rest/v1/" in u:
            teil = u.split("/rest/v1/")[-1]
            tab = teil.split("?")[0]
            q = teil.split("?", 1)[1] if "?" in teil else ""
            if req.method == "OPTIONS":
                return route.fulfill(status=204, headers={"Access-Control-Allow-Origin": "*"})
            if req.method == "GET" and tab == kaputt:
                return route.fulfill(status=500, content_type="application/json", body='{"message":"Test: nicht lesbar"}')
            if req.method == "GET":
                return route.fulfill(status=200, content_type="application/json", body=json.dumps(bp._filtern(daten.get(tab, []), q)))
            if ist_startmeldung(req):  # 3.9.1155 Versionsmeldung: genau EINE vereinbarte Startmeldung, kein Schreibvorgang der Verrechnung
                return route.fulfill(status=201, content_type="application/json", body="")
            log["schreib"].append(req.method + " " + tab)
            if tab in db and req.method == "POST":
                b = json.loads(req.post_data or "{}")
                for z in (b if isinstance(b, list) else [b]):
                    if tab == "verrechnung":
                        db[tab][:] = [x for x in db[tab] if not (x.get("bezug_typ") == z.get("bezug_typ") and x.get("bezug_ref") == z.get("bezug_ref"))]
                    db[tab].append(z)
                return route.fulfill(status=201, content_type="application/json", body=json.dumps(b if isinstance(b, list) else [b]))
            if tab in db and req.method == "DELETE":
                db[tab][:] = [z for z in db[tab] if not _passt(z, q)]
                return route.fulfill(status=204, body="")
            if tab == "activity_log":
                return route.fulfill(status=201, content_type="application/json", body="")
            return route.fulfill(status=200, content_type="application/json", body="[]")
        if "supabase.co" in u:
            return route.abort()
        return route.fallback()

    ctx = browser.new_context(viewport={"width": 1366, "height": 900}, service_workers="block", locale="de-AT", timezone_id="Europe/Vienna")
    ctx.add_init_script(bp.INIT.replace("'abschluss'", "'verrechnung'"))
    ctx.route("**/*", weiter)
    ctx.route("**/index.html", lambda r: r.fulfill(status=200, content_type="text/html; charset=utf-8", body=body))
    s = ctx.new_page()
    s.clock.set_fixed_time("2026-11-30T10:00:00")
    s.on("pageerror", lambda e: log["fehler"].append(str(e)[:200]))
    s.goto(url, wait_until="domcontentloaded")
    s.wait_for_function(bp.APP_BEREIT, polling=100, timeout=bp.WARTE_MS)
    bp._ruhig(s)
    s.evaluate(bp.NAV, "Büro-Portal")
    bp._ruhig(s)
    s.evaluate(bp.NAV, "Verrechnung")
    s.wait_for_function("() => document.body.innerText.indexOf('PA100')>=0", timeout=bp.WARTE_MS)
    bp._ruhig(s)
    return ctx, s, db, log


def _alle_haken(s):
    assert s.evaluate(ZEILE_KNOPF, ["PA100", "pfeil"]) == "ok"
    bp._ruhig(s)
    for _ in range(6):
        n = s.evaluate(HAKEN_ALLE)
        bp._ruhig(s)
        if not n:
            break


def _messung_haken(browser, url, body, kaputt=None):
    ctx, s, db, log = _oeffnen(browser, url, body, kaputt)
    try:
        assert s.evaluate(NUR_OFFEN, True) is True
        bp._ruhig(s)
        _alle_haken(s)
        return s.evaluate(ZUSTAND), db, log, (ctx, s)
    except Exception:
        ctx.close()
        raise


def test_nur_offen_haken_auftrag_bleibt_und_rueckgaengig(browser, server):
    z, db, log, (ctx, s) = _messung_haken(browser, server, _index())
    try:
        assert sorted(h["schluessel"] for h in db["verrechnung_haken"]) == ["KW 41/2026", "KW 42/2026"], db
        assert z["pa100"] and z["frisch"] == 1 and z["rueck"] == 1, z
        assert z["pa200"], z
        assert s.evaluate(ZEILE_KNOPF, ["PA100", "rueck"]) == "ok"
        bp._ruhig(s)
        nach = s.evaluate(ZUSTAND)
        assert db["verrechnung_haken"] == [], db  # beide Haken wieder geloescht
        assert nach["pa100"] and nach["frisch"] == 0, nach  # wieder offen -> steht ohne Vermerk
        assert log["fehler"] == [], log["fehler"]
        assert set(log["schreib"]) <= {"POST verrechnung_haken", "DELETE verrechnung_haken"}, log["schreib"]
    finally:
        ctx.close()


def test_nur_offen_voll_verrechnet_bleibt_und_rueckgaengig_loescht_stand(browser, server):
    ctx, s, db, log = _oeffnen(browser, server, _index())
    try:
        assert s.evaluate(NUR_OFFEN, True) is True
        bp._ruhig(s)
        assert s.evaluate(ZEILE_KNOPF, ["PA100", "erfassen"]) == "ok"
        bp._ruhig(s)
        assert s.evaluate(VOLL_SPEICHERN) == "ok"
        bp._ruhig(s)
        z = s.evaluate(ZUSTAND)
        assert [(r["bezug_ref"], r["voll"]) for r in db["verrechnung"]] == [("p1", True)], db
        assert z["pa100"] and z["frisch"] == 1, z
        assert s.evaluate(ZEILE_KNOPF, ["PA100", "rueck"]) == "ok"
        bp._ruhig(s)
        assert db["verrechnung"] == [], db  # vorher gab es keinen Stand -> Zeile wieder geloescht
        assert s.evaluate(ZUSTAND)["pa100"]
        assert log["fehler"] == [], log["fehler"]
    finally:
        ctx.close()


def test_nur_offen_neu_gesetzt_filtert_wieder_streng(browser, server):
    z, db, log, (ctx, s) = _messung_haken(browser, server, _index())
    try:
        assert z["pa100"] and z["frisch"] == 1, z
        assert s.evaluate(NUR_OFFEN, False) is False
        bp._ruhig(s)
        assert s.evaluate(ZUSTAND)["frisch"] == 0  # ohne Filter nichts verdeckt -> kein Vermerk
        assert s.evaluate(NUR_OFFEN, True) is True
        bp._ruhig(s)
        nach = s.evaluate(ZUSTAND)
        assert not nach["pa100"] and nach["pa200"], nach
    finally:
        ctx.close()


def test_gegenprobe_altstand_auftrag_verschwindet(browser, server):
    z, db, log, (ctx, s) = _messung_haken(browser, server, _index(alt=True))
    try:
        assert len(db["verrechnung_haken"]) == 2, db  # dieselben Haken geschrieben
        assert not z["pa100"], z  # 3.9.1142: Auftrag sofort weg - genau der Befund
    finally:
        ctx.close()


def test_stand_nicht_geladen_kein_rueckgaengig(browser, server):
    """Sicherheitspruefung 30.11.: war der Verrechnungsstand nicht lesbar, saehe 'vorher' leer aus - Rueckgaengig wuerde
    echte Eintraege loeschen. Dann bleibt der Auftrag zwar stehen, aber OHNE Rueckgaengig."""
    z, db, log, (ctx, s) = _messung_haken(browser, server, _index(), kaputt="verrechnung")
    try:
        assert len(db["verrechnung_haken"]) == 2, db
        assert z["pa100"] and z["frisch"] == 1 and z["rueck"] == 0, z
    finally:
        ctx.close()
