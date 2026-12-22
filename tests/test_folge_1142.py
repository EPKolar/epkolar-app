# -*- coding: utf-8 -*-
"""v3.9.1142 - Folge-Korrekturen aus der A55-Live-Pruefung 3.9.1138 (28.11.2026).

(1) Abwesenheiten: drei Hinweise beschrieben noch das Verhalten VOR 1137 ("einzelne Tage anklicken -> wird
    automatisch beantragt", "Tipp auf einen Tag traegt ein:", "direkt im Kalender unten anklicken"). Seit 1137
    oeffnet ein Tipp eine Rueckfrage, erst "<Typ> ganzer Tag" legt an, Loeschen nur mit Rueckfrage, genehmigte
    nur Buero/Admin. Die Texte sagen das jetzt. Kein Verhalten geaendert.
(2) Mitarbeiter-Detail am Handy (1134 M10a): (a) der Sprung zum Detail landete zu tief - Kopf und Feld "Name"
    unter der Kopfleiste; jetzt rechnet _maDetSprung das Ziel aus der sichtbaren Oberkante (Rollbereich bzw.
    Unterkante einer festen Leiste darueber) und richtet einmal nach, wenn sich der Inhalt darueber noch
    verschiebt. (b) rechts abgeschnitten: .user-grid hat am Handy 1fr = minmax(auto,1fr); ein langer nicht
    umbrechender Inhalt im Detail (gemessen: Attest-Dateiname) zog die Spalte auf 807 px. Die Detail-Huelle hat
    jetzt minWidth 0, das Feldgitter minmax(0,1fr). Autospeichern und Feldlogik unveraendert (Entscheidung 6
    liegt bei Sebastian) - der Test prueft, dass beim Auswaehlen NICHTS geschrieben wird.

Gemessen wird die ECHTE App in Chromium (Playwright) bei 390x844, Supabase abgefangen (nur erfundene Namen),
jeder schreibende Aufruf wird protokolliert und nicht gesendet, jede fremde Adresse ausser 127.0.0.1 und den
SRI-gepinnten Bibliotheken auf cdnjs wird abgebrochen.

Gegenprobe: EPK_1142_INDEX=<Datei> laesst die Browser- und Text-Tests gegen eine andere index.html laufen
(z. B. `git show 4d5c113:index.html` = Stand 1138 oder eine Datei, in der genau EINE Kur zurueckgedreht ist).
Ausgefuehrt 29.11.2026 (12 Tests): Stand 1138 (4d5c113) 9 rot / 3 gruen (gruen: Positivkontrolle der Suche,
Detail normal, Leertaste - die Leertaste bestaetigte schon vorher nicht); nur Texte zurueck -> 3 rot; nur Sprung
zurueck -> 3 rot; nur Breite zurueck -> 3 rot; nur B2 zurueck -> 2 rot; wiederhergestellt (md5-gleich) -> 12 gruen.
Nachtrag 29.11. (GF Entscheidung 1: auch Loeschen per Enter): test_enter_auf_eingetragenem_tag_loescht_nicht_ohne_rueckfrage
(13 Tests). Gegenprobe: Stand 1138 rot (POST, dann DELETE /rest/v1/absences ohne Rueckfrage); nur B2 zurueck -> 3 rot
(Enter, zweites Enter, Loeschen); 1142 -> 13 gruen.
"""
import functools
import http.server
import io
import json
import os
import socketserver
import subprocess
import threading
import urllib.parse

import pytest

from _startmeldung import ist_startmeldung

WURZEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ALT_REF = "4d5c113"  # live 3.9.1138, Stand vor dieser Kur

ALTE_SAETZE = [
    "wird automatisch beantragt",
    "Tipp auf einen Tag trägt ein",
    "direkt im Kalender unten anklicken",
    "einzelne Tage im Kalender anklicken",
    "traegt SOFORT ein",
]
NEUE_SAETZE = [
    " ODER einen Tag im Kalender antippen → Rückfrage; erst „ganzer Tag“ trägt ein. Löschen nur mit Rückfrage, genehmigte Einträge nur Büro/Admin. Admin/PL genehmigt unter \\\"Anträge\\\".",
    '"Tipp auf einen Tag → Rückfrage für: "',
    "Einzelne Tage kannst du auch im Kalender unten antippen - mit Rückfrage vor dem Eintragen.",
]


def _index_pfad():
    return os.environ.get("EPK_1142_INDEX") or os.path.join(WURZEL, "index.html")


@pytest.fixture(scope="module")
def src():
    return io.open(_index_pfad(), encoding="utf-8", newline="").read()


def _treffer(text, saetze):
    return [x for x in saetze if x in text]


# ── (1) Texte im Quelltext ───────────────────────────────────────────────────

def test_suche_findet_ueberhaupt_etwas(src):
    """Positivkontrolle der Suche: ein sicher vorhandener Text wird gefunden; im Altstand 1138 findet dieselbe
    Suche alle alten Saetze (sonst waere 'nichts gefunden' kein Beleg)."""
    assert _treffer(src, ['"So gehts:"']) == ['"So gehts:"']
    r = subprocess.run(["git", "-C", WURZEL, "show", ALT_REF + ":index.html"], capture_output=True)
    if r.returncode != 0:
        pytest.skip("Altstand %s nicht im Repo" % ALT_REF)
    alt = r.stdout.decode("utf-8")
    assert _treffer(alt, ALTE_SAETZE) == ALTE_SAETZE


def test_kein_alter_satz_mehr_in_index(src):
    rest = _treffer(src, ALTE_SAETZE)
    assert not rest, "alte Hinweise noch in index.html: %s" % rest


def test_neue_saetze_stehen_da(src):
    fehlt = [x for x in NEUE_SAETZE if x not in src]
    assert not fehlt, "neue Hinweise fehlen: %s" % fehlt


def test_sprung_rechnet_mit_kopfleiste_und_detail_darf_schrumpfen(src):
    a = src.index("function MitarbeiterView(")
    b = src.index("\nfunction ", a + 10)
    k = src[a:b]
    assert "return _maDetSprung(el);},[sel]);" in k
    assert "{ref:_maDetRef,'data-ma-detail':\"1\",style:{minWidth:0}}" in k
    assert 'gridTemplateColumns:isMob?"minmax(0,1fr)":"80px minmax(0,1fr)"' in k
    assert "function _maDetKante(sc){" in src and "function _maDetSprung(el){" in src


# ── (2) Browser ─────────────────────────────────────────────────────────────

sync_api = pytest.importorskip("playwright.sync_api")

UHR = "2026-11-26T09:00:00"
LANGER_NAME = "Krankmeldung_Testmann_Bernd_2026-11-03_bis_2026-11-07_Scan_Seite1_Arztpraxis.pdf"
WORKERS = ([{"id": "t1", "name": "Testmann", "vorname": "Bernd", "role": "Monteur", "eintritt": "2020-01-01"},
            {"id": "t2", "name": "Musterfrau", "vorname": "Eva", "role": "Techniker", "eintritt": "2020-01-01"}]
           + [{"id": "p%02d" % i, "name": "Probe%02d" % i, "vorname": "Vorname", "role": "Monteur",
               "eintritt": "2020-01-01", "fs": "B,C"} for i in range(20)])
USER = {"id": "1", "name": "Test Admin", "username": "admin", "email": "t@x", "role": "admin", "active": True,
        "monteur_id": None, "permissions": [], "perms_override": {}, "locked": False}
ATTEST = {"id": "af1", "worker_name": "Testmann", "worker_id": "t1", "file_name": LANGER_NAME, "file_size": 1000,
          "file_url": "", "storage_path": "x/y.pdf", "created_at": "2026-11-03T08:00:00Z"}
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


def _seite(browser, url, tabellen):
    schreib, fremd, versionsmeldung = [], [], []
    body = io.open(_index_pfad(), encoding="utf-8", newline="").read() if os.environ.get("EPK_1142_INDEX") else None

    def alles(route):
        req = route.request
        pu = urllib.parse.urlparse(req.url)
        if "/rest/v1/" in pu.path:
            if req.method == "OPTIONS":
                return route.fulfill(status=204, headers={"Access-Control-Allow-Origin": "*"})
            if req.method in ("GET", "HEAD"):
                tab = pu.path.split("/rest/v1/")[-1]
                return route.fulfill(status=200, content_type="application/json", body=json.dumps(tabellen.get(tab, [])))
            # 3.9.1146 Versionsmessung: genau EINE Messzeile action=app_start an activity_log beim Start ist erlaubt und kein
            # Schreibvorgang der geprueften Handlung. Nur diese eine Form wird ausgenommen (Pfad + Aktion), alles andere zaehlt weiter.
            if ist_startmeldung(req):  # 30.11.: streng - nur EINE Meldung genau der vereinbarten Form (tests/_startmeldung.py)
                versionsmeldung.append(req.post_data)
                return route.fulfill(status=201, content_type="application/json", body="")
            schreib.append(req.method + " " + pu.path)
            return route.fulfill(status=200, content_type="application/json", body="[]")
        if pu.hostname == "127.0.0.1":
            if body is not None and pu.path.endswith("/index.html"):
                return route.fulfill(status=200, content_type="text/html; charset=utf-8", body=body)
            return route.continue_()
        if pu.hostname == "cdnjs.cloudflare.com" and req.method == "GET":
            return route.fallback()  # React & Co.: lokal aus tests/_vendor (Netz-Waechter tests/_netz.py, 29.11.)
        fremd.append(req.method + " " + (pu.hostname or "") + pu.path)
        return route.abort()

    ctx = browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True,
                              device_scale_factor=2, service_workers="block")
    ctx.add_init_script(INIT)
    ctx.route("**/*", alles)
    s = ctx.new_page()
    s.clock.set_fixed_time(UHR)
    fehler = []
    s.on("pageerror", lambda e: fehler.append(str(e)[:200]))
    s.goto(url, wait_until="domcontentloaded")
    s.wait_for_function("() => [...document.querySelectorAll('.tab-bar button')].some(b => b.getAttribute('aria-label')==='Mitarbeiter')", timeout=40000)
    return ctx, s, schreib, fremd, fehler


def _reiter(s, name, warte):
    s.evaluate("(n) => [...document.querySelectorAll('.tab-bar button')].find(b=>b.getAttribute('aria-label')===n).click()", name)
    s.wait_for_function("(t) => document.body.innerText.includes(t)", arg=warte, timeout=15000)


def test_browser_abwesenheiten_zeigt_neue_hinweise(browser, server):
    ctx, s, schreib, fremd, fehler = _seite(browser, server, {"workers": WORKERS, "users": [USER]})
    try:
        _reiter(s, "Abwesenheiten", "So gehts")
        s.wait_for_timeout(500)
        t = s.evaluate("() => document.body.innerText")
        assert "einen Tag im Kalender antippen → Rückfrage; erst „ganzer Tag“ trägt ein." in t
        assert "genehmigte Einträge nur Büro/Admin" in t
        assert "Tipp auf einen Tag → Rückfrage für:" in t
        # der dritte Hinweis steht im zugeklappten Von/Bis-Antrag - der ist im Quelltext-Test oben abgedeckt
        for alt in ("wird automatisch beantragt", "Tipp auf einen Tag trägt ein", "direkt im Kalender unten anklicken"):
            assert alt not in t, alt
        assert not schreib, schreib
    finally:
        ctx.close()


MESSUNG = r"""(sel) => {
  const W = window.innerWidth, H = window.innerHeight;
  const mp = document.querySelector('.main-pad');
  let kante = mp.getBoundingClientRect().top;
  const bar = document.querySelector('[data-test-kopfleiste]');
  if (bar) kante = Math.max(kante, bar.getBoundingClientRect().bottom);
  const det = document.querySelector('[data-ma-detail="1"]');
  const karte = det && det.firstElementChild;
  const kopf = karte && karte.firstElementChild;
  const name = karte && karte.querySelector('input');
  const box = e => { const r = e.getBoundingClientRect(); return {top: r.top, bottom: r.bottom, left: r.left, right: r.right}; };
  const ueber = det ? [...det.querySelectorAll('*')].filter(e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 && (r.right > W + 0.5 || r.left < -0.5); })
      .slice(0, 6).map(e => e.tagName + ' ' + Math.round(e.getBoundingClientRect().right) + ' ' + (e.textContent || e.placeholder || '').slice(0, 30)) : ['kein Detail'];
  return {W, H, kante, kopf: kopf && box(kopf), kopfText: kopf && kopf.textContent, name: name && box(name), nameWert: name && name.value,
          ueber, scrollTop: mp.scrollTop};
}"""


def _detail(browser, server, tabellen, kopfleiste=False, verschiebung=False):
    ctx, s, schreib, fremd, fehler = _seite(browser, server, tabellen)
    try:
        _reiter(s, "Mitarbeiter", "Musterfrau")
        s.wait_for_timeout(400)
        if kopfleiste:
            # feste Kopfleiste UEBER dem Rollbereich - so beschreibt das A55-Bild 70/71 die Lage
            s.evaluate("""() => { const mp = document.querySelector('.main-pad'); const t = mp.getBoundingClientRect().top;
              const d = document.createElement('div'); d.setAttribute('data-test-kopfleiste', '1');
              d.style.cssText = 'position:fixed;left:0;right:0;top:' + t + 'px;height:64px;background:#fff;z-index:70';
              document.body.appendChild(d); }""")
        s.evaluate("() => [...document.querySelectorAll('[role=button]')].find(x => x.textContent.includes('Testmann')).click()")
        if verschiebung:
            # Inhalt UEBER dem Detail wird waehrend des Rollens kleiner (nachladender Teil, zuklappender Hinweis)
            s.wait_for_timeout(150)
            s.evaluate("() => [...document.querySelectorAll('[role=button]')].filter(x => /Probe0[0-3]/.test(x.textContent)).forEach(x => { x.style.display = 'none'; })")
        s.wait_for_timeout(2600)
        m = s.evaluate(MESSUNG)
        assert not fehler, fehler
        # fremde Abrufe (z. B. Wetter) werden abgebrochen, nicht gesendet; schreibend darf keiner sein
        assert not [x for x in fremd if not x.startswith("GET ")], fremd
        return m, schreib
    finally:
        ctx.close()


def _pruefe(m, schreib):
    assert m["kopf"] and m["name"], "Detail nicht gefunden: %s" % m
    assert "Testmann" in m["kopfText"] and m["nameWert"] == "Testmann"
    assert m["scrollTop"] > 300, "Probe ohne Aussage: es wurde gar nicht gerollt (%s)" % m["scrollTop"]
    k = m["kante"]
    for teil in ("kopf", "name"):
        b = m[teil]
        assert b["top"] >= k - 0.5, "%s liegt unter der Kopfleiste: oben %.1f < Kante %.1f" % (teil, b["top"], k)
        assert b["bottom"] <= m["H"], "%s unten aus dem Bild" % teil
        assert b["right"] <= m["W"] + 0.5, "%s rechts abgeschnitten: %.1f > %d" % (teil, b["right"], m["W"])
    assert not m["ueber"], "Elemente im Detail breiter als der Bildschirm: %s" % m["ueber"]
    assert not schreib, "Auswaehlen hat geschrieben: %s" % schreib


def test_detail_normal(browser, server):
    _pruefe(*_detail(browser, server, {"workers": WORKERS, "users": [USER]}))


def test_detail_langer_attestname_nicht_breiter_als_bildschirm(browser, server):
    _pruefe(*_detail(browser, server, {"workers": WORKERS, "users": [USER], "absence_files": [ATTEST]}))


def test_detail_unter_fester_kopfleiste_sichtbar(browser, server):
    _pruefe(*_detail(browser, server, {"workers": WORKERS, "users": [USER], "absence_files": [ATTEST]}, kopfleiste=True))


def test_detail_inhalt_darueber_verschiebt_sich_beim_rollen(browser, server):
    _pruefe(*_detail(browser, server, {"workers": WORKERS, "users": [USER]}, verschiebung=True))


# ── B2 (Review live 1138): Tastatur auf einem Kalendertag ───────────────────
# Enter/Leertaste auf einem fokussierten Tag ruft tog -> _confirmModal. Vorher haengte die Rueckfrage ihren
# keydown-Lauscher an document, WAEHREND dasselbe Enter noch dorthin unterwegs war -> sofort "bestaetigt",
# POST ohne sichtbare Rueckfrage.

TAG_FOKUS = r"""() => {
  const zellen = [...document.querySelectorAll('div[tabindex="0"]')].filter(d => d.textContent.trim() === '24' && getComputedStyle(d).cursor === 'pointer');
  if (!zellen.length) return false;
  zellen[0].scrollIntoView({block: 'center'}); zellen[0].focus(); return document.activeElement === zellen[0];
}"""

# Schreibwege laufen ueber die Sync-Warteschlange (IndexedDB, SQ.push) - erst Sekunden spaeter ins Netz. Darum
# zaehlt der Test zusaetzlich die Abwesenheits-Eintraege in der Warteschlange, nicht nur Netzaufrufe.
WARTESCHLANGE = r"""async () => { const q = (await ODB.load('syncQueue')) || []; return q.filter(x => /absences/.test(x.url || '')).map(x => x.method + ' ' + x.url); }"""

RUECKFRAGE = r"""() => [...document.querySelectorAll('body > div')].filter(d => getComputedStyle(d).position === 'fixed' && /eintragen\?/.test(d.textContent)).map(d => d.textContent.slice(0, 80))"""


@pytest.mark.parametrize("taste", ["Enter", " "])
def test_taste_auf_kalendertag_oeffnet_rueckfrage_und_schreibt_nichts(browser, server, taste):
    ctx, s, schreib, fremd, fehler = _seite(browser, server, {"workers": WORKERS, "users": [USER]})
    try:
        _reiter(s, "Abwesenheiten", "So gehts")
        s.wait_for_timeout(500)
        assert s.evaluate(WARTESCHLANGE) == [], "Warteschlange vorher nicht leer - Probe ohne Aussage"
        assert s.evaluate(TAG_FOKUS), "Kalendertag 24 nicht fokussierbar - Probe ohne Aussage"
        s.keyboard.press(taste)
        s.wait_for_timeout(900)
        offen = s.evaluate(RUECKFRAGE)
        wq = s.evaluate(WARTESCHLANGE)
        assert not wq and not schreib, "%r auf dem Tag hat ohne zweite Handlung geschrieben: %s %s" % (taste, wq, schreib)
        assert offen, "nach %r keine Rueckfrage sichtbar" % taste
        # zweite, ausdrueckliche Handlung: Abbrechen -> weiterhin nichts geschrieben
        s.evaluate("() => [...document.querySelectorAll('button')].find(b => b.textContent === 'Abbrechen' && getComputedStyle(b.closest('body > div')).position === 'fixed').click()")
        s.wait_for_timeout(400)
        assert not s.evaluate(RUECKFRAGE)
        assert s.evaluate(WARTESCHLANGE) == [] and not schreib, schreib
    finally:
        ctx.close()


def test_zweites_enter_bestaetigt_weiterhin(browser, server):
    """Gegenstueck: die Rueckfrage bleibt per Tastatur bedienbar - ein ZWEITES Enter bestaetigt und legt an."""
    ctx, s, schreib, fremd, fehler = _seite(browser, server, {"workers": WORKERS, "users": [USER]})
    try:
        _reiter(s, "Abwesenheiten", "So gehts")
        s.wait_for_timeout(500)
        assert s.evaluate(TAG_FOKUS)
        s.keyboard.press("Enter")
        s.wait_for_timeout(600)
        assert s.evaluate(RUECKFRAGE) and s.evaluate(WARTESCHLANGE) == []
        s.keyboard.press("Enter")
        s.wait_for_timeout(900)
        assert not s.evaluate(RUECKFRAGE)
        assert s.evaluate(WARTESCHLANGE) == ["POST /api/absences"]
    finally:
        ctx.close()


TAG_FOKUS_BELEGT = r"""() => {
  const zellen = [...document.querySelectorAll('div[tabindex="0"]')].filter(d => /^24(\D|$)/.test(d.textContent.trim()) && getComputedStyle(d).cursor === 'pointer');
  if (zellen.length !== 1) return 'zellen=' + zellen.length;
  zellen[0].scrollIntoView({block: 'center'}); zellen[0].focus(); return document.activeElement === zellen[0] ? 'ok:' + zellen[0].textContent.trim().slice(0, 20) : 'kein Fokus';
}"""
RUECKFRAGE_LOESCHEN = r"""() => [...document.querySelectorAll('body > div')].filter(d => getComputedStyle(d).position === 'fixed' && /löschen\?/.test(d.textContent)).map(d => d.textContent.slice(0, 80))"""
OFFENE_RUECKFRAGE_BESTAETIGEN = r"""() => { const b = [...document.querySelectorAll('button')].find(x => / ganzer Tag$/.test(x.textContent) && getComputedStyle(x.closest('body > div')).position === 'fixed'); if (b) { b.click(); return true; } return false; }"""


def test_enter_auf_eingetragenem_tag_loescht_nicht_ohne_rueckfrage(browser, server):
    """GF 29.11. (Entscheidung 1): Enter auf einem Kalendertag legt nichts an UND loescht nichts ohne sichtbare Rueckfrage.
    Aufbau: Tag 24 ueber Enter + Klick auf "<Typ> ganzer Tag" eintragen (auf 1138 traegt schon das erste Enter ein - der Aufbau
    gelingt in beiden Staenden). Dann EIN Enter auf denselben Tag: es darf kein DELETE entstehen, die Loesch-Rueckfrage muss
    sichtbar sein; Abbrechen -> weiterhin kein DELETE. Gegenprobe: gegen 4d5c113 (Stand 1138) rot."""
    ctx, s, schreib, fremd, fehler = _seite(browser, server, {"workers": WORKERS, "users": [USER]})
    try:
        _reiter(s, "Abwesenheiten", "So gehts")
        s.wait_for_timeout(500)
        assert s.evaluate(WARTESCHLANGE) == [], "Warteschlange vorher nicht leer - Probe ohne Aussage"
        assert s.evaluate(TAG_FOKUS), "Kalendertag 24 nicht fokussierbar - Probe ohne Aussage"
        s.keyboard.press("Enter")
        s.wait_for_timeout(600)
        s.evaluate(OFFENE_RUECKFRAGE_BESTAETIGEN)
        s.wait_for_timeout(900)
        alles = s.evaluate(WARTESCHLANGE) + schreib
        assert any(x.startswith("POST") and "absences" in x for x in alles), "Aufbau: Tag 24 nicht eingetragen - Probe ohne Aussage: %s" % alles
        assert not any(x.startswith("DELETE") for x in alles), alles
        f = s.evaluate(TAG_FOKUS_BELEGT)
        assert f.startswith("ok:") and f != "ok:24", "Kalendertag 24 nach dem Eintragen nicht (belegt) fokussierbar - Probe ohne Aussage: %s" % f
        s.keyboard.press("Enter")
        s.wait_for_timeout(900)
        offen = s.evaluate(RUECKFRAGE_LOESCHEN)
        alles = s.evaluate(WARTESCHLANGE) + schreib
        assert not any(x.startswith("DELETE") for x in alles), "Enter auf dem eingetragenen Tag hat ohne Rueckfrage geloescht: %s" % alles
        assert offen, "nach Enter auf dem eingetragenen Tag keine Loesch-Rueckfrage sichtbar"
        s.evaluate("() => [...document.querySelectorAll('button')].find(b => b.textContent === 'Abbrechen' && getComputedStyle(b.closest('body > div')).position === 'fixed').click()")
        s.wait_for_timeout(400)
        assert not s.evaluate(RUECKFRAGE_LOESCHEN)
        alles = s.evaluate(WARTESCHLANGE) + schreib
        assert not any(x.startswith("DELETE") for x in alles), alles
    finally:
        ctx.close()
