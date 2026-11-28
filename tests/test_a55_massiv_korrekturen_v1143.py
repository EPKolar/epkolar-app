# -*- coding: utf-8 -*-
"""v3.9.1143 - Korrekturen aus dem A55-Massivtest (GF 29.11.2026, Entscheidung 1).

Quelle: C:/repos/epk-a55-massiv-befunde-geprueft-2026-11-29.md (Zeilen = live 3.9.1138, 4d5c113).
Paket der bestaetigten Fehler ohne Lohnbezug: N1, N2, N3, N5, N6 (+ Nebenfund: Legende auf alle
15 Abwesenheitsarten), N9, N10, N13, N14. N4 (Buero-Portal Zurueck) ist eine eigene Version (1144).

Wo moeglich laeuft der ECHTE Code aus index.html in Node (N1/N2 Rollen, N6 Zell- gegen
Legendenfarbe, N10 Handy-/Desktop-Text, N13 Menuefarbe); sonst wird die Stelle im Quelltext gemessen.

Gegenprobe (Zaehne): jeder Fix einzeln zurueckgedreht -> sein Test rot; wieder eingesetzt ->
md5 gleich dem Stand 1143 -> gruen. Gegen einen anderen Stand:
    EPK_GEGENPROBE_INDEX=<pfad> pytest tests/test_a55_massiv_korrekturen_v1143.py
"""
import io
import json
import os
import re
import subprocess
import tempfile

import pytest

from conftest import EPK_TEST_TIMEOUT, _find_node

_REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


@pytest.fixture(scope="module")
def src():
    p = os.environ.get("EPK_GEGENPROBE_INDEX") or os.path.join(_REPO, "index.html")
    return io.open(p, encoding="utf-8").read()


def _node(js):
    exe = _find_node()
    if not exe:
        pytest.skip("Node.js fehlt")
    fd, pfad = tempfile.mkstemp(suffix=".js")
    try:
        with io.open(fd, "w", encoding="utf-8") as f:
            f.write(js)
        r = subprocess.run([exe, pfad], capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=EPK_TEST_TIMEOUT)
    finally:
        os.remove(pfad)
    assert r.returncode == 0, r.stderr[-2000:]
    return json.loads(r.stdout.strip().splitlines()[-1])


def _klammer_ende(s, i):
    """s[i] == '(' -> Index der passenden ')' (Zeichenketten '...' und "..." uebersprungen)."""
    assert s[i] == "("
    tiefe, q, j = 0, None, i
    while j < len(s):
        c = s[j]
        if q:
            if c == "\\":
                j += 2
                continue
            if c == q:
                q = None
        elif c in "'\"":
            q = c
        elif c == "(":
            tiefe += 1
        elif c == ")":
            tiefe -= 1
            if tiefe == 0:
                return j
        j += 1
    raise AssertionError("keine schliessende Klammer")


def _region(src, kopf, ende):
    a = src.index(kopf)
    b = src.index(ende, a + len(kopf))
    return src[a:b]


# ── N1/N2 Fahrzeug-Detail oben oeffnen, Listenposition zurueck ─────────────────────────

def test_n1_n2_fahrzeug_detail_rollen(src):
    m = re.search(r"function _fzDetailRollen\(st,sel\)\{.*?\r?\n\}\r?\n", src, re.S)
    assert m, "_fzDetailRollen fehlt"
    fv = _region(src, "function FahrzeugView({", "\nfunction ")
    assert ("_react.useLayoutEffect.call(void 0, ()=>{_fzDetailRollen(_fzRoll.current,sel);},[sel]);" in fv), \
        "FahrzeugView ruft _fzDetailRollen nicht bei jedem sel-Wechsel"
    js = m.group(0) + r"""
const mp={scrollTop:0};const LOG=[];
globalThis.document={querySelector:(q)=>q==='.main-pad'?mp:null};
globalThis.window={scrollY:0,scrollTo:(x,y)=>{LOG.push(y);window.scrollY=y;}};
globalThis.requestAnimationFrame=(f)=>f();
const st={vor:null,mp:0,win:0};const aus={};
_fzDetailRollen(st,null);aus.start=mp.scrollTop;
mp.scrollTop=1800;
_fzDetailRollen(st,"x");aus.offen=mp.scrollTop;
_fzDetailRollen(st,"y");aus.gewechselt=mp.scrollTop;
mp.scrollTop=300;/* Browser klemmt auf die Hoehe des Details */
_fzDetailRollen(st,null);aus.zu=mp.scrollTop;
console.log(JSON.stringify(aus));
"""
    d = _node(js)
    assert d == {"start": 0, "offen": 0, "gewechselt": 0, "zu": 1800}, d


# ── N3 Projekt > Mehr schliesst beim Reiterwechsel ─────────────────────────────────────

def test_n3_mehr_menue_schliesst_bei_reiterwechsel(src):
    ps = _region(src, "function ProjectShell({", "\nfunction ")
    assert "_react.useEffect.call(void 0, ()=>{setPfMehrAuf(false);_setPfMehrAuf(false);},[view]);" in ps, \
        "kein Effekt, der beide Mehr-Menues bei Reiterwechsel schliesst"
    # Der Effekt steht NACH der Deklaration von pfMehrAuf (kein Zugriff vor der Initialisierung).
    assert ps.index("const [pfMehrAuf,setPfMehrAuf]=") < ps.index("setPfMehrAuf(false);_setPfMehrAuf(false);},[view])")
    # Reiter-Verlauf unveraendert: genau ein Push je Reiterwechsel, kein useBackLayer fuer das Menue.
    assert "if(_pushProjView)_pushProjView(view);" in ps
    assert "useBackLayer(pfMehrAuf" not in ps and "useBackLayer(_pfMehrAuf" not in ps


# ── N5 Jahresuebersicht am Handy ───────────────────────────────────────────────────────

def test_n5_jahresuebersicht_monatsnamen_handy(src):
    assert "_605(0,3)])" not in src, "Monatsname immer 3 Zeichen (auch am Handy)"
    assert "_605 => _605(0,isMob?1:3)])" in src
    a = src.index("_abwJahrBalken(d=>ga(m,d),yr,mi)")
    spalte = src[a:a + 600]
    assert "flex:1,minWidth:0," in spalte and 'justifyContent:"flex-end"' in spalte, spalte


# ── N6 Team-Timeline: Legende = Zellfarbe, alle 15 Arten ───────────────────────────────

def test_n6_timeline_legende_alle_arten_in_zellfarbe(src):
    at = re.search(r"const AT_T=\{.*?\r?\n\};", src, re.S).group(0)
    colors = re.search(r"const COLORS=\{[^\r\n]*?\};", src).group(0)
    hilf = re.search(r"function _teamTlFarbe\(at\)\{[^\r\n]*\}", src)
    hilf = hilf.group(0) if hilf else ""
    a = src.index('_dayRow("req")')
    zell = re.search(r"const _bg=([^\r\n]*?);\r?\n", src[a - 6000:a]).group(1)
    i = src.index("Object.entries(AT_T)", a)
    j = _klammer_ende(src, src.index(".map(", i) + 4)
    legende = src[i:j + 1]
    js = colors + "\n" + at + "\n" + hilf + r"""
const React={createElement:(t,p,...c)=>({t,p:p||{},c})};
const leg=""" + legende + r""";
const aus={legende:[],zelle:{}};
for(const e of leg){aus.legende.push({k:e.key===undefined?e.p.key:e.p.key,bg:e.c[0].p.style.background,l:e.c[1]});}
for(const k of Object.keys(AT_T)){const at2=AT_T[k];const which="gen";const isToday=false;const we=false;
  aus.zelle[k]=(""" + zell + r""");}
aus.arten=Object.keys(AT_T);aus.farben=Object.keys(AT_T).map(k=>AT_T[k].c);
console.log(JSON.stringify(aus));
"""
    d = _node(js)
    assert len(d["arten"]) == 15, d["arten"]
    assert all(re.match(r"^#[0-9a-fA-F]{6}$", c) for c in d["farben"]), d["farben"]
    assert [e["k"] for e in d["legende"]] == d["arten"], "Legende zeigt nicht alle 15 Arten"
    for e in d["legende"]:
        assert e["bg"] == d["zelle"][e["k"]], ("Legende != Zelle", e, d["zelle"][e["k"]])
    assert any(e["l"] == "Feiertag" for e in d["legende"])


# ── N9 Flotte-Reiter am Handy ──────────────────────────────────────────────────────────

def test_n9_flotte_reiter_handy_einzeilig(src):
    assert ",isMob?null:h('span',{style:{fontSize:13,fontWeight:800,color:V.tx,marginRight:6}},'Fahrtenbuch')" in src
    assert "const _tabKurz={km:'km/Tag',speed:'Tempo'};" in src
    assert "const an=(tab===k);const _kz=isMob&&_tabKurz[k];" in src
    assert "fontFamily:'inherit',minHeight:36}},_kz||label);" in src
    assert "title:_kz?label:undefined,'aria-label':_kz?label:undefined," in src


# ── N10 Kamera-Hilfe am Handy ohne chrome:// und Strg+F5 ───────────────────────────────

def test_n10_kamera_hilfe_handy_text(src):
    zeilen = [z for z in re.findall(r"^(?:var KAMERA_LNA_[A-Z_]+=.*|function _kamIstHandy\(\).*)$", src, re.M)]
    blockiert = re.search(r"titel:'Kamera-Server im Büro: vom Browser blockiert',text:(.*?),wer:", src).group(1)
    freigabe = re.search(r"titel:'Kamera-Server im Büro: Browser-Freigabe fehlt',text:(KAMERA_LNA_FREIGABE[^,]*|_kamIstHandy[^,]*),wer:", src).group(1)
    js = "\n".join(z.rstrip("\r") for z in zeilen) + r"""
if(typeof _kamIstHandy==='undefined')globalThis._kamIstHandy=()=>false;
function lauf(ua,tp){Object.defineProperty(globalThis,'navigator',{value:{userAgent:ua,maxTouchPoints:tp||0},configurable:true,writable:true});
  return {blockiert:(""" + blockiert + r"""),freigabe:(""" + freigabe + r""")};}
console.log(JSON.stringify({
  a55:lauf('Mozilla/5.0 (Linux; Android 14; SM-A556B) AppleWebKit/537.36 (KHTML, like Gecko) SamsungBrowser/26.0 Chrome/122.0.0.0 Mobile Safari/537.36'),
  ipad:lauf('Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 Version/17.0 Safari/605.1.15',5),
  pc:lauf('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/146.0.0.0 Safari/537.36')}));
"""
    d = _node(js)
    for ger in ("a55", "ipad"):
        for k, t in d[ger].items():
            assert "chrome://" not in t and "Strg" not in t, (ger, k, t)
            assert "„Erneut prüfen“" in t and "neu laden" in t, (ger, k, t)
            assert "Samsung" not in t, (ger, k, t)  # kein erfundener Menueweg
    for k, t in d["pc"].items():
        assert "chrome://settings/content/localNetworkAccess" in t and "Strg+F5" in t, (k, t)
    # Desktop-Wortlaut byte-gleich zu 4d5c113
    assert ("var KAMERA_LNA_WEG='Schloss-Symbol links neben der Adresse → Website-Einstellungen → „Lokales Netzwerk“ "
            "(bzw. „Geräte im lokalen Netzwerk“) auf „Zulassen“ – alternativ chrome://settings/content/localNetworkAccess "
            "öffnen und diese App (epkolar.github.io) zulassen. Danach Strg+F5 und „Erneut prüfen“.';") in src


# ── N13 Projekt-Menue: Loeschen in Gefahr-Farbe ────────────────────────────────────────

def test_n13_loeschen_in_gefahr_farbe(src):
    mes = re.search(r"const _meS=\(warn\)=>\(\{.*?\}\);", src).group(0)
    arg = re.search(r"deleteP\(p\.id\);\},style:_meS\(([^)]*)\)", src).group(1)
    arch = re.search(r"archiveP\(p\.id\);\},style:_meS\(([^)]*)\)", src).group(1)
    js = "const UI={fehler:'FEHLER',achtungTxt:'ACHTUNG',tinte:'TINTE',fText:14};\n" + mes + \
        "\nconsole.log(JSON.stringify({loeschen:_meS(" + arg + ").color,archiv:_meS(" + arch + ").color}));"
    d = _node(js)
    assert d == {"loeschen": "FEHLER", "archiv": "TINTE"}, d


# ── N14 Home-Kachelauswahl mit Titel und Fertig ────────────────────────────────────────

def test_n14_kachelauswahl_titel_und_fertig(src):
    assert "'aria-label': \"Bereiche anpassen\", 'aria-expanded': showDashCfg?\"true\":\"false\"}" in src
    a = src.index("showDashCfg&&React.createElement('div', { 'data-dash-cfg': \"1\"")
    feld = src[a:a + 1200]
    assert "\"Auf Home anzeigen\"" in feld
    assert "'data-dash-cfg-fertig': \"1\", onClick: ()=>setShowDashCfg(false)" in feld
    assert feld.index("\"Fertig\"") < feld.index("DASH_SECS.map(")
