# -*- coding: utf-8 -*-
"""v3.9.1140 KI-Hilfe (Beta), Stufe 1 "App lernen" - Chat-Knopf + Panel, Worker gemockt.

Auftrag 29.11. (C:/repos/epk-overnight-ENTSCHEIDUNGEN.md, KI-Abschnitt): alle Rollen, KEINE Personendaten ans Modell,
nur kostenloser Cloudflare-Plan; ist das Tageskontingent aus, meldet der Chat das freundlich und die App laeuft normal.
1140 ist ohne Worker gefahrlos: KI_AGENT_URL ist LEER -> kein Knopf, kein Abruf. CSP bleibt unveraendert, bis die
Worker-Adresse feststeht (Schritt des Inhabers nach dem Deploy).

Geprueft in Chromium (Playwright, Offline-Sitzung, /rest/v1 und /auth/v1 abgefangen, Testnamen):
  - leer: kein Knopf, kein Abruf an die KI
  - mit (gemockter) Adresse + CSP-Ergaenzung wie im Deploy-Schritt: Knopf, Panel (Handy: Blatt unten, Tablet/PC: Seite),
    Token im Authorization-Kopf, gestreamter Text, Quellen, Kontingent-Meldung, 401-Meldung, Esc + Fokusfalle, Schrift >= 12 px
Gegenproben: Token nicht gesendet -> Pruefung rot; Kontingent-Flag ignoriert -> Pruefung rot.
"""
import functools
import http.server
import io
import json
import os
import re
import socketserver
import threading

import pytest

WURZEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HTML = os.path.join(WURZEL, "index.html")
SCHALTER = 'var KI_AGENT_URL="";'
KI = "https://ki.test.invalid"
KONTINGENT = "KI-Kontingent für heute aufgebraucht – bitte später wieder versuchen."


def _html():
    return io.open(HTML, encoding="utf-8", newline="").read()


def _csp(s):
    m = re.search(r'<meta http-equiv="Content-Security-Policy" content="([^"]*)">', s)
    assert m
    return m.group(1)


def _mit_url(s, url=KI, csp=True):
    assert s.count(SCHALTER) == 1
    s = s.replace(SCHALTER, 'var KI_AGENT_URL="%s";' % url)
    if csp:  # genau der dokumentierte Deploy-Schritt: connect-src um die Worker-Herkunft ergaenzen
        alt = "connect-src 'self' https://jiggujpruejkaomgxarp.supabase.co"
        assert s.count(alt) == 1
        s = s.replace(alt, "connect-src 'self' %s https://jiggujpruejkaomgxarp.supabase.co" % url, 1)
    return s


# ---------------------------------------------------------------- statisch

def test_ausgeliefert_aus_und_csp_unveraendert():
    s = _html()
    assert s.count(SCHALTER) == 1, "KI_AGENT_URL muss leer ausgeliefert werden"
    c = _csp(s)
    assert "workers.dev" not in c and "ki." not in c, "CSP erst nach Deploy erweitern"
    assert s.count("React.createElement(KiHilfe, { curUser: curUser, isMob: isMob })") == 1
    assert "if(!_kiAn()||!curUser)return null;" in s


def test_token_nur_ueber_bestehenden_helfer():
    s = _html()
    i = s.index("function _kiToken(){")
    j = s.index("function _kiSseTeile(", i)
    body = s[i:j]
    assert "_sbH()" in body and "_isJwtShape(t)" in body and "SUPABASE_KEY" in body
    assert "_sbAuthRefresh" not in s[i:s.index("function KiHilfe(", i)], "kein eigener Auth-Weg"
    assert "localStorage" not in s[s.index("var KI_AGENT_URL="):s.index("if(typeof window!=='undefined'){window._kiAn=")], "Verlauf nie am Geraet speichern"


# ---------------------------------------------------------------- Browser

sync_api = pytest.importorskip("playwright.sync_api")

INIT = """
try{
  var b=function(s){return btoa(s).replace(/=+$/,'');};
  var jwt=b(JSON.stringify({alg:"HS256",typ:"JWT"}))+"."+b(JSON.stringify({sub:"1",role:"authenticated",exp:Math.floor(Date.now()/1000)+86400}))+".sig";
  window.__testJwt=jwt;
  localStorage.setItem('epkolar_auth',JSON.stringify({at:jwt,rt:"r",exp:Date.now()+86400000}));
  localStorage.setItem('epkolar_user',JSON.stringify({id:"1",username:"mm",name:"Max Mustermann",role:"__ROLLE__",monteurId:"w1",monteur_id:"w1",permissions:[],perms_override:{}}));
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


def _sse(*teile, quellen=("Seite Abwesenheiten",)):
    z = "".join("data: %s\n\n" % json.dumps({"t": t}, ensure_ascii=False) for t in teile)
    return z + "data: %s\n\n" % json.dumps({"fertig": True, "quellen": list(quellen)}, ensure_ascii=False)


APP_FERTIG = "() => !!document.querySelector('main') && [...document.querySelectorAll('.bottom-nav button, .tab-bar button')].some(b => b.getBoundingClientRect().height > 0)"


def _seite(browser, url, rolle="monteur", index_body=None, ki_antwort=None, breite=390):
    user = {"id": "1", "name": "Max Mustermann", "username": "mm", "email": "t@x", "role": rolle, "active": True,
            "monteur_id": "w1", "permissions": [], "perms_override": {}, "locked": False}
    ki_rufe = []

    def rest(route):
        u = route.request.url
        if "/rest/v1/users" in u:
            return route.fulfill(status=200, content_type="application/json", body=json.dumps([user]))
        return route.fulfill(status=200, content_type="application/json", body="[]")

    def ki(route):
        req = route.request
        if req.method == "OPTIONS":
            return route.fulfill(status=204, headers={"Access-Control-Allow-Origin": "*", "Access-Control-Allow-Headers": "Authorization, Content-Type", "Access-Control-Allow-Methods": "POST"})
        ki_rufe.append({"url": req.url, "method": req.method, "auth": req.headers.get("authorization"), "body": req.post_data})
        status, ct, body = ki_antwort or (200, "text/event-stream; charset=utf-8", _sse("Laut Seite Abwesenheiten ", "tippst du auf den Tag ", "und wählst Urlaub."))
        return route.fulfill(status=status, headers={"Content-Type": ct, "Access-Control-Allow-Origin": "*"}, body=body)

    mob = breite < 600
    ctx = browser.new_context(viewport={"width": breite, "height": 844 if mob else 900}, has_touch=mob, is_mobile=mob)
    ctx.add_init_script(INIT.replace("__ROLLE__", rolle))
    ctx.route("**/auth/v1/**", lambda r: r.abort())
    ctx.route("**/rest/v1/**", rest)
    ctx.route(KI + "/**", ki)
    if index_body is not None:
        ctx.route("**/index.html", lambda r: r.fulfill(status=200, content_type="text/html; charset=utf-8", body=index_body))
    s = ctx.new_page()
    fehler = []
    s.on("pageerror", lambda e: fehler.append(str(e)[:200]))
    s.goto(url, wait_until="domcontentloaded")
    # 29.11.2026 (Overnight Phase 2): statt fest 4,5 s auf die FERTIGE Seite warten - App gemountet und ein Reiter sichtbar.
    # Gemessen (Diagnose, 12 Laeufe ohne Last): rote Laeufe hatten eine nicht gestartete App (cdnjs langsam/abgebrochen).
    s.wait_for_function(APP_FERTIG, timeout=40000)
    return ctx, s, fehler, ki_rufe


def _fragen(s, frage="Wie trage ich Urlaub ein?"):
    s.click("[data-ki-knopf]")
    s.wait_for_selector("#epk-ki-panel", timeout=3000)
    s.fill("#epk-ki-panel textarea", frage)
    s.click("[data-ki-senden]")
    s.wait_for_function("() => { const a = document.querySelectorAll('[data-ki-antwort]'); return a.length && a[a.length-1].getAttribute('data-ki-antwort') !== 'laeuft'; }", timeout=5000)


def _pruefe_aufruf(rufe, jwt, frage):
    assert len(rufe) == 1, rufe
    r = rufe[0]
    assert r["method"] == "POST" and r["url"] == KI + "/chat", r
    assert r["auth"] == "Bearer " + jwt, "Token fehlt im Authorization-Kopf: %r" % r["auth"]
    assert json.loads(r["body"])["frage"] == frage


def test_leer_kein_knopf_kein_abruf(browser, server):
    ctx, s, fehler, rufe = _seite(browser, server)
    try:
        assert s.evaluate("() => !!document.querySelector('main')"), "App nicht gemountet"
        assert s.evaluate("() => document.querySelectorAll('[data-ki-knopf]').length") == 0
        assert s.evaluate("() => typeof _kiAn === 'function' && _kiAn() === false")
        assert rufe == [] and fehler == [], (rufe, fehler)
    finally:
        ctx.close()


def test_handy_blatt_token_stream_quelle(browser, server):
    ctx, s, fehler, rufe = _seite(browser, server, index_body=_mit_url(_html()))
    try:
        k = s.evaluate("() => { const b = document.querySelector('[data-ki-knopf]'); if (!b) return null; const r = b.getBoundingClientRect(); return {w: r.width, h: r.height, label: b.getAttribute('aria-label')}; }")
        assert k and k["w"] >= 44 and k["h"] >= 44 and k["label"] == "KI-Hilfe (Beta) öffnen", k
        assert s.evaluate("() => document.documentElement.scrollWidth") <= 390, "Kopf laeuft seitlich ueber"
        _fragen(s)
        jwt = s.evaluate("() => window.__testJwt")
        _pruefe_aufruf(rufe, jwt, "Wie trage ich Urlaub ein?")
        p = s.evaluate("""() => { const p = document.getElementById('epk-ki-panel'); const r = p.getBoundingClientRect();
          const a = [...document.querySelectorAll('[data-ki-antwort]')].pop();
          const klein = [...p.querySelectorAll('*')].filter(e => e.childNodes.length && [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim()) && parseFloat(getComputedStyle(e).fontSize) < 12).map(e => e.textContent.slice(0, 30));
          const ziele = [...p.querySelectorAll('button,textarea')].map(b => b.getBoundingClientRect()).filter(r => r.width < 44 || r.height < 44).length;
          return {art: p.getAttribute('data-ki-panel'), rolle: p.getAttribute('role'), modal: p.getAttribute('aria-modal'), unten: Math.round(r.bottom), breit: Math.round(r.width),
                  titel: document.getElementById('epk-ki-titel').textContent, privat: p.querySelector('[data-ki-privat]').textContent,
                  text: a.firstChild ? a.firstChild.textContent : '', quelle: a.textContent, klein, ziele}; }""")
        assert p["art"] == "blatt" and p["rolle"] == "dialog" and p["modal"] == "true", p
        assert p["unten"] == 844 and p["breit"] == 390, p
        assert p["titel"] == "KI-Hilfe (Beta)" and p["privat"] == "Die KI bekommt keine Namen oder Kundendaten.", p
        assert p["text"] == "Laut Seite Abwesenheiten tippst du auf den Tag und wählst Urlaub.", p
        assert "Quelle: Seite Abwesenheiten" in p["quelle"], p
        assert p["klein"] == [] and p["ziele"] == 0, p
        assert fehler == [], fehler
    finally:
        ctx.close()


def test_tablet_seitenpanel(browser, server):
    ctx, s, fehler, rufe = _seite(browser, server, rolle="buero", index_body=_mit_url(_html()), breite=1200)
    try:
        s.click("[data-ki-knopf]")
        s.wait_for_selector("#epk-ki-panel")
        p = s.evaluate("() => { const p = document.getElementById('epk-ki-panel'); const r = p.getBoundingClientRect(); return {art: p.getAttribute('data-ki-panel'), w: Math.round(r.width), rechts: Math.round(r.right), oben: Math.round(r.top)}; }")
        assert p == {"art": "seite", "w": 400, "rechts": 1200, "oben": 0}, p
        assert fehler == []
    finally:
        ctx.close()


def test_kontingent_meldung_und_app_laeuft(browser, server):
    antwort = (200, "application/json", json.dumps({"kontingent": True, "grund": "tag", "text": KONTINGENT}, ensure_ascii=False))
    ctx, s, fehler, rufe = _seite(browser, server, index_body=_mit_url(_html()), ki_antwort=antwort)
    try:
        _fragen(s)
        m = s.evaluate("() => { const a = document.querySelector('[data-ki-kontingent]'); return a ? a.textContent : null; }")
        assert m == KONTINGENT, m
        s.keyboard.press("Escape")
        s.wait_for_timeout(200)
        assert s.evaluate("() => !document.getElementById('epk-ki-panel')")
        # App bedienbar: Reiter wechseln
        s.evaluate("() => { const b = [...document.querySelectorAll('button[aria-label]')].find(x => x.getAttribute('aria-label') === 'Arbeitsscheine' && x.getBoundingClientRect().height > 0); b && b.click(); }")
        s.wait_for_timeout(800)
        assert fehler == [], fehler
    finally:
        ctx.close()


def test_401_meldung_neu_anmelden(browser, server):
    ctx, s, fehler, rufe = _seite(browser, server, index_body=_mit_url(_html()), ki_antwort=(401, "application/json", '{"fehler":"nicht angemeldet"}'))
    try:
        _fragen(s)
        a = s.evaluate("() => [...document.querySelectorAll('[data-ki-antwort]')].pop().getAttribute('data-ki-antwort')")
        assert a == "anmeldung"
    finally:
        ctx.close()


def test_escape_und_fokusfalle(browser, server):
    ctx, s, fehler, rufe = _seite(browser, server, index_body=_mit_url(_html()), breite=1200)
    try:
        s.click("[data-ki-knopf]")
        s.wait_for_selector("#epk-ki-panel")
        s.wait_for_timeout(100)
        assert s.evaluate("() => document.activeElement && document.activeElement.tagName") == "TEXTAREA"
        drin = []
        for _ in range(6):
            s.keyboard.press("Tab")
            drin.append(s.evaluate("() => !!document.activeElement.closest('#epk-ki-panel')"))
        assert all(drin), drin
        s.keyboard.press("Escape")
        s.wait_for_timeout(100)
        assert s.evaluate("() => document.activeElement && document.activeElement.hasAttribute('data-ki-knopf')")
    finally:
        ctx.close()


# ---------------------------------------------------------------- Gegenproben

def test_gegenprobe_ohne_token_ist_rot(browser, server):
    kaputt = _mit_url(_html()).replace('"Authorization":"Bearer "+tok', '"X-Kein":"1"', 1)
    ctx, s, fehler, rufe = _seite(browser, server, index_body=kaputt)
    try:
        _fragen(s)
        jwt = s.evaluate("() => window.__testJwt")
        with pytest.raises(AssertionError):
            _pruefe_aufruf(rufe, jwt, "Wie trage ich Urlaub ein?")
    finally:
        ctx.close()


def test_gegenprobe_kontingent_ignoriert_ist_rot(browser, server):
    kaputt = _mit_url(_html()).replace('if(j.kontingent)return {art:"kontingent"', 'if(false)return {art:"kontingent"', 1)
    antwort = (200, "application/json", json.dumps({"kontingent": True, "grund": "tag", "text": KONTINGENT}, ensure_ascii=False))
    ctx, s, fehler, rufe = _seite(browser, server, index_body=kaputt, ki_antwort=antwort)
    try:
        _fragen(s)
        m = s.evaluate("() => { const a = document.querySelector('[data-ki-kontingent]'); return a ? a.textContent : null; }")
        with pytest.raises(AssertionError):
            assert m == KONTINGENT
    finally:
        ctx.close()
