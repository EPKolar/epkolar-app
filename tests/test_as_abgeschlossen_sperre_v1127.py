# -*- coding: utf-8 -*-
"""v3.9.1127 Arbeitsscheine: Sperre fuer abgeschlossene Scheine gilt auch fuer Techniker und Obermonteur.

GF 26.11.2026 (C:/repos/epk-overnight-ENTSCHEIDUNGEN.md, 1126-Abschnitt Punkt 5): "Luecke Techniker/
Obermonteur (Sperre fuer abgeschlossene Scheine greift nicht, Status ruecksetzbar): JA schliessen, aber als
EIGENE Version". Vorher hing _asMtLocked an isMonteurRole (nur monteur/helfer).

Gemessen im ECHTEN Browser (Chromium, ganze App, Offline-Sitzung, /rest/v1 abgefangen, nichts ins Netz):
  * je Rolle admin, buero, projektleiter, monteur, helfer, techniker, obermonteur am ERLEDIGTEN Schein:
    Status waehlbar oder nicht, gesperrte Grunddaten (Spiegel von _MT_GRUND im Formular) gesperrt oder nicht,
    weiterhin erlaubte Felder (Durchgefuehrte Arbeiten, Notizen, Fahrzeit/Arbeitszeit) bleiben bedienbar,
    Hinweisleiste sichtbar oder nicht.
  * am OFFENEN Schein ist fuer alle Rollen nichts davon gesperrt (unveraendert).
  * Techniker speichert den erledigten Schein: der PUT traegt die Durchgefuehrten Arbeiten, aber weder
    scheinstatus noch eine Grunddaten-Spalte (auch nicht, wenn das gesperrte Statusfeld per Skript geaendert wird).
  * Listen-Status (updAs): Techniker setzt den erledigten Schein zurueck -> kein Schreibvorgang; Buero -> PUT.
Gegenprobe: derselbe Lauf gegen eine Fassung, in der techniker aus _asSperrRolle entfernt ist -> rot.
"""
import functools
import http.server
import io
import json
import os
import socketserver
import subprocess
import threading

import pytest

WURZEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HTML = os.path.join(WURZEL, "index.html")

sync_api = pytest.importorskip("playwright.sync_api")

HELFER = 'function _asSperrRolle(cu){var r=String((cu&&cu.role)||"");return r==="monteur"||r==="helfer"||r==="techniker"||r==="obermonteur";}'
STAFF = ("admin", "buero", "projektleiter")
FELD = ("monteur", "helfer", "techniker", "obermonteur")


def _schein(sid, nummer, status):
    return {"id": sid, "nummer": nummer, "kund_name": "Testkunde " + sid, "monteur": "w1", "scheinstatus": status,
            "juprowa_id": 7000 + len(sid), "projektnr": "PRJ-71", "kontakt": "Kontakt A", "stoerungsmelder": "Melder M",
            "prioritaet": "hoch", "verrechnung": "verrechenbar", "arbeitsanweisungen": "Anweisung X",
            "durchgefuehrte": "Gemacht G", "notizen": "Notiz N", "termin_bestaetigt": "2026-11-20",
            "termin_vorschlag": "2026-11-19", "push_pending": False, "fahrzeit": 0, "stunden": 0}


def _daten():
    return [_schein("F1", "S070001", "erledigt"), _schein("O1", "S070002", "in_bearbeitung")]


WORKERS = [{"id": "w1", "name": "Max Platzhalter", "role": "Monteur"}]

# Felder im Formular, eindeutig ueber ihren Testwert gefunden (Spiegel von _MT_GRUND, soweit im Formular bedienbar;
# scheinart/sachbearbeiter sind dort fuer alle Rollen nur Text, terminBestaetigt/terminZeit sind seit 1119 fuer
# alle Nicht-Staff-Rollen gesperrt und werden hier nicht gezaehlt).
GESPERRT_JS = """() => {
  const sicht = e => e.getBoundingClientRect().height > 0;
  const f = sel => [...document.querySelectorAll(sel)].filter(sicht);
  const eins = (sel, wert) => { const k = f(sel).filter(e => e.value === wert); return k.length === 1 ? k[0] : null; };
  const felder = {
    scheinstatus: eins('select', window.__tStatus || ''),
    projektnr: eins('input', 'PRJ-71'), kontakt: eins('input', 'Kontakt A'), stoerungsmelder: eins('input', 'Melder M'),
    terminVorschlag: eins('input[type=date]', '2026-11-19'), arbeitsanweisungen: eins('textarea', 'Anweisung X'),
    prioritaet: eins('select', 'hoch'), verrechnung: eins('select', 'verrechenbar'),
    durchgefuehrte: eins('textarea', 'Gemacht G'), notizen: eins('textarea', 'Notiz N')};
  const aus = {};
  Object.keys(felder).forEach(k => { aus[k] = felder[k] ? (felder[k].disabled ? 'gesperrt' : 'frei') : 'fehlt'; });
  const zeit = f('input').filter(e => e.value === '00:00');
  aus.zeitfelder = zeit.length + ':' + zeit.filter(e => !e.disabled).length;
  aus.hinweis = /Dieser Schein ist abgeschlossen/.test(document.body.innerText);
  return aus;
}"""

INIT = """
try{
  var b=function(s){return btoa(s).replace(/=+$/,'');};
  var jwt=b(JSON.stringify({alg:"HS256",typ:"JWT"}))+"."+b(JSON.stringify({sub:"1",role:"authenticated",exp:Math.floor(Date.now()/1000)+86400}))+".sig";
  localStorage.setItem('epkolar_auth',JSON.stringify({at:jwt,rt:"r",exp:Date.now()+86400000}));
  localStorage.setItem('epkolar_user',JSON.stringify({id:"1",username:"mp",name:"Max Platzhalter",role:"%ROLLE%",monteurId:"w1",permissions:[],perms_override:{}}));
}catch(e){}
"""

NAV_DA = """() => [...document.querySelectorAll('button')].some(b => ((b.getAttribute('aria-label') || b.textContent || '').trim() === 'Arbeitsscheine') && b.getBoundingClientRect().height > 0)"""
NAV_AS = """() => { const k = [...document.querySelectorAll('button')].filter(b => ((b.getAttribute('aria-label') || b.textContent || '').trim() === 'Arbeitsscheine') && b.getBoundingClientRect().height > 0);
  if (k.length) { k[0].click(); return true; } return false; }"""


class _Still(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


@pytest.fixture(scope="module")
def server():
    srv = socketserver.TCPServer(("127.0.0.1", 0), functools.partial(_Still, directory=WURZEL))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield "http://127.0.0.1:%d/index.html" % srv.server_address[1]
    srv.shutdown()


@pytest.fixture(scope="module")
def browser():
    with sync_api.sync_playwright() as pw:
        try:
            br = pw.chromium.launch()
        except Exception as e:  # pragma: no cover
            pytest.skip("Chromium nicht startbar: %s" % e)
        yield br
        br.close()


def _ohne_techniker():
    s = io.open(HTML, encoding="utf-8", newline="").read()
    assert s.count(HELFER) == 1
    return s.replace(HELFER, HELFER.replace('||r==="techniker"', ""))


# Stapel 1126+1127 (3.9.1133): seit 1126 stehen abgeschlossene Scheine fuer die Feldrollen im zugeklappten
# Bereich "Erledigt (n)" (AS_FELD_SICHT ausgeliefert "eingeklappt") - dort gibt es kein Listen-Statusfeld.
# Der updAs-Riegel wird darum in der Schalter-Variante "alle" gemessen (bleibt im Code, wie in 1126 getestet);
# das Formular wird ausgeliefert ueber die Karte im Bereich "Erledigt" geoeffnet.
SCHALTER = 'const AS_FELD_SICHT={modus:"eingeklappt",tage:7};'


def _modus_alle(s=None):
    s = s if s is not None else io.open(HTML, encoding="utf-8", newline="").read()
    assert s.count(SCHALTER) == 1
    return s.replace(SCHALTER, 'const AS_FELD_SICHT={modus:"alle",tage:7};')


def _seite(browser, url, rolle, index_body=None, breite=1440, hoehe=900):
    log = []
    daten = _daten()
    user = {"id": "1", "name": "Max Platzhalter", "username": "mp", "email": "t@x", "role": rolle, "active": True,
            "monteur_id": "w1", "permissions": [], "perms_override": {}, "locked": False}

    def rest(route):
        req = route.request
        u = req.url
        if req.method == "GET":
            if "/rest/v1/arbeitsscheine" in u:
                return route.fulfill(status=200, content_type="application/json", body=json.dumps(daten))
            if "/rest/v1/users" in u:
                return route.fulfill(status=200, content_type="application/json", body=json.dumps([user]))
            if "/rest/v1/workers" in u:
                return route.fulfill(status=200, content_type="application/json", body=json.dumps(WORKERS))
            return route.fulfill(status=200, content_type="application/json", body="[]")
        teil = u.split("/rest/v1/")[-1]
        if teil.startswith("rpc/"):
            return route.abort()
        if teil.startswith("arbeitsscheine"):
            try:
                body = json.loads(req.post_data or "{}")
            except Exception:
                body = {"_roh": req.post_data}
            log.append({"methode": req.method, "pfad": teil, "body": body})
        return route.fulfill(status=200, content_type="application/json", body="[{\"id\":\"x\"}]")

    ctx = browser.new_context(viewport={"width": breite, "height": hoehe})
    ctx.add_init_script(INIT.replace("%ROLLE%", rolle))
    ctx.route("**/auth/v1/**", lambda r: r.abort())
    ctx.route("**/rest/v1/**", rest)
    if index_body is not None:
        ctx.route("**/index.html", lambda r: r.fulfill(status=200, content_type="text/html; charset=utf-8", body=index_body))
    seite = ctx.new_page()
    fehler = []
    seite.on("pageerror", lambda e: fehler.append(str(e)[:200]))
    seite.goto(url, wait_until="domcontentloaded")
    # 29.11.2026 (Overnight Phase 2): statt fest 4,5 s + 1,5 s auf die FERTIGE Seite warten - Reiter sichtbar, dann
    # die Liste mit dem offenen Schein. Gemessen: rote Laeufe ohne Last hatten eine nicht gestartete App (cdnjs langsam).
    seite.wait_for_function(NAV_DA, timeout=40000)
    assert seite.evaluate(NAV_AS), "Reiter Arbeitsscheine fehlt"
    seite.wait_for_function("() => document.body.innerText.indexOf('S070002') >= 0", timeout=20000)
    return ctx, seite, log, fehler


def _oeffnen(seite, nummer, rolle=None):
    ok = seite.evaluate("(n) => { const td = [...document.querySelectorAll('td')].find(e => (e.textContent || '').indexOf(n) >= 0); if (!td) return false; td.click(); return true; }", nummer)
    if not ok and rolle in FELD and nummer == "S070001":
        # Stapel 1126+1127: der erledigte Schein steht fuer Feldrollen nur im Bereich "Erledigt (n)"
        ok = seite.evaluate("""(n) => { const b = document.querySelector('[data-as-eingeklappt] button'); if (!b) return false; b.click(); return true; }""", nummer)
        seite.wait_for_timeout(500)
        ok = ok and seite.evaluate("""(n) => { const k = document.querySelector('[data-as-ekl-nr="' + n + '"]'); if (!k) return false; k.click(); return true; }""", nummer)
    assert ok, "Zeile %s fehlt" % nummer
    seite.wait_for_timeout(1500)


def _messen(seite, status):
    seite.evaluate("(s) => { window.__tStatus = s; }", status)
    return seite.evaluate(GESPERRT_JS)


GRUND = ("scheinstatus", "projektnr", "kontakt", "stoerungsmelder", "terminVorschlag", "arbeitsanweisungen", "prioritaet", "verrechnung")


def pruefe_formular(browser, url, rolle, index_body=None):
    ctx, s, log, fehler = _seite(browser, url, rolle, index_body)
    try:
        _oeffnen(s, "S070001", rolle)
        m = _messen(s, "erledigt")
        soll = "gesperrt" if rolle in FELD else "frei"
        for k in GRUND:
            assert m[k] == soll, (rolle, "erledigt", k, m)
        assert m["durchgefuehrte"] == "frei" and m["notizen"] == "frei", (rolle, m)
        assert m["zeitfelder"] == "2:2", (rolle, m)
        assert m["hinweis"] is (rolle in FELD), (rolle, m)
        assert fehler == [], fehler
    finally:
        ctx.close()
    ctx, s, log, fehler = _seite(browser, url, rolle, index_body)
    try:
        _oeffnen(s, "S070002")
        m = _messen(s, "in_bearbeitung")
        for k in GRUND + ("durchgefuehrte", "notizen"):
            assert m[k] == "frei", (rolle, "offen", k, m)
        assert m["hinweis"] is False, (rolle, m)
        assert fehler == [], fehler
    finally:
        ctx.close()


@pytest.mark.parametrize("rolle", STAFF + FELD)
def test_formular_je_rolle(browser, server, rolle):
    pruefe_formular(browser, server, rolle)


def pruefe_speichern_techniker(browser, url, index_body=None):
    ctx, s, log, fehler = _seite(browser, url, "techniker", index_body)
    try:
        _oeffnen(s, "S070001", "techniker")
        s.evaluate("""() => { const t = [...document.querySelectorAll('textarea')].find(e => e.value === 'Gemacht G');
          const set = Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, 'value').set; set.call(t, 'Gemacht G plus Nachtrag');
          t.dispatchEvent(new Event('input', {bubbles: true})); }""")
        # das gesperrte Statusfeld per Skript umstellen (DevTools-Weg): der onChange-Riegel und der Save-Riegel muessen halten
        s.evaluate("""() => { const sel = [...document.querySelectorAll('select')].find(e => e.value === 'erledigt'); if (!sel) return;
          const set = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, 'value').set; set.call(sel, 'in_bearbeitung');
          sel.dispatchEvent(new Event('change', {bubbles: true})); }""")
        s.wait_for_timeout(500)
        s.evaluate("""() => { const b = [...document.querySelectorAll('button')].find(e => /Aktualisieren/.test(e.textContent || '') && e.getBoundingClientRect().height > 0); b.click(); }""")
        s.wait_for_timeout(2500)
        puts = [x for x in log if x["pfad"].startswith("arbeitsscheine") and "F1" in x["pfad"]]
        assert len(puts) >= 1, log
        body = {}
        for x in puts:
            body.update(x["body"])
        assert body.get("durchgefuehrte") == "Gemacht G plus Nachtrag", body
        for spalte in ("scheinstatus", "projektnr", "kontakt", "stoerungsmelder", "termin_vorschlag", "arbeitsanweisungen", "prioritaet", "verrechnung"):
            assert spalte not in body, (spalte, body)
        assert fehler == [], fehler
    finally:
        ctx.close()


def test_techniker_speichert_nur_erlaubtes(browser, server):
    pruefe_speichern_techniker(browser, server)


def pruefe_liste(browser, url, rolle, index_body=None):
    ctx, s, log, fehler = _seite(browser, url, rolle, _modus_alle(index_body))  # Stapel 1126+1127
    try:
        n = s.evaluate("""() => { const tr = [...document.querySelectorAll('tr')].find(e => (e.textContent || '').indexOf('S070001') >= 0);
          if (!tr) return -1; const sel = [...tr.querySelectorAll('select')].find(e => e.value === 'erledigt'); if (!sel) return 0;
          sel.setAttribute('data-t-liste', '1'); return 1; }""")
        assert n == 1, "Listen-Statusfeld fehlt (%s)" % n
        s.select_option("[data-t-liste]", "in_bearbeitung")
        s.wait_for_timeout(800)
        s.evaluate("""() => { const b = [...document.querySelectorAll('button')].find(e => (e.textContent || '').trim() === '\\u00dcbernehmen' && e.getBoundingClientRect().height > 0); if (b) b.click(); }""")
        s.wait_for_timeout(2500)
        st = [x for x in log if "F1" in x["pfad"] and "scheinstatus" in x["body"]]
        if rolle in FELD:
            assert st == [], (rolle, st)
        else:
            assert len(st) == 1 and st[0]["body"]["scheinstatus"] == "in_bearbeitung", (rolle, log)
        assert fehler == [], fehler
    finally:
        ctx.close()


@pytest.mark.parametrize("rolle", ("buero", "techniker", "obermonteur"))
def test_listen_status_ruecksetzen(browser, server, rolle):
    pruefe_liste(browser, server, rolle)


@pytest.mark.parametrize("rolle", ("techniker", "obermonteur"))
def test_ausgeliefert_kein_listen_status_fuer_feldrollen(browser, server, rolle):
    """Stapel 1126+1127: ausgeliefert (eingeklappt) steht der erledigte Schein fuer Feldrollen nicht in der
    Tabelle, sondern im Bereich "Erledigt (n)" - dort gibt es kein Statusfeld; Buero sieht ihn in der Tabelle."""
    ctx, s, log, fehler = _seite(browser, server, rolle)
    try:
        r = s.evaluate("""() => { const tr = [...document.querySelectorAll('tr')].find(e => (e.textContent || '').indexOf('S070001') >= 0);
          const ekl = document.querySelector('[data-as-eingeklappt]');
          return {zeile: !!tr, ekl: ekl ? ekl.getAttribute('data-as-eingeklappt') : null}; }""")
        assert r == {"zeile": False, "ekl": "zu"}, (rolle, r)
        assert fehler == [], fehler
    finally:
        ctx.close()


def test_gegenprobe_ohne_techniker_formular_rot(browser, server):
    with pytest.raises(AssertionError):
        pruefe_formular(browser, server, "techniker", index_body=_ohne_techniker())


def test_gegenprobe_ohne_techniker_liste_rot(browser, server):
    with pytest.raises(AssertionError):
        pruefe_liste(browser, server, "techniker", index_body=_ohne_techniker())


def test_gegenprobe_ohne_techniker_speichern_rot(browser, server):
    with pytest.raises(AssertionError):
        pruefe_speichern_techniker(browser, server, index_body=_ohne_techniker())


def test_helfer_rollen_in_node():
    """_asSperrRolle als echter Code in Node: genau die vier Aussendienst-Rollen."""
    s = io.open(HTML, encoding="utf-8", newline="").read()
    assert s.count(HELFER) == 1
    js = HELFER + ";var out={};['admin','buero','projektleiter','monteur','helfer','techniker','obermonteur','lager_display','',null].forEach(function(r){out[String(r)]=_asSperrRolle(r===null?null:{role:r});});console.log(JSON.stringify(out));"
    r = subprocess.run(["node", "-e", js], capture_output=True, text=True)
    if r.returncode != 0 and "not found" in (r.stderr or "").lower():  # pragma: no cover
        pytest.skip("node fehlt")
    assert r.returncode == 0, r.stderr
    out = json.loads(r.stdout)
    assert out == {"admin": False, "buero": False, "projektleiter": False, "monteur": True, "helfer": True,
                   "techniker": True, "obermonteur": True, "lager_display": False, "": False, "null": False}


def test_riegel_haengen_am_helfer():
    """Die drei Riegel (Formular-Sperre, Storno, updAs fuer abgeschlossene Scheine) haengen an _asSperrRolle;
    isMonteurRole selbst bleibt monteur/helfer (Sicht-Filter, Anlege-Riegel, Monteur-Zuweisung unveraendert)."""
    s = io.open(HTML, encoding="utf-8", newline="").read()
    assert s.count("const _asMtLocked=_asSperrRolle(curUser)&&!isAdmin&&!!editId&&!AS_GRP_OFFEN.includes(_asAuthStatus);") == 1
    assert s.count("if(_asSperrRolle(curUser)&&!isAdmin&&_sPre&&!AS_GRP_OFFEN.includes(_sPre.scheinstatus))") == 1
    assert s.count("if(_isMt){if('monteur'in _u)delete _u.monteur;}if(!isAdmin&&(isMonteurRole||_asSperrRolle(curUser))){") == 1
    assert s.count('const isMonteurRole=curUser.role==="monteur"||curUser.role==="helfer";') == 1
