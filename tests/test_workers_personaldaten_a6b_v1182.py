# -*- coding: utf-8 -*-
"""v3.9.1182 A6b (Entscheid GF 28.12.2026): Geburtsdatum, FS-Nr., Reisepass wie SV-Nr./Adresse.

SEHEN (alle fuenf: svnr, adresse, geb_dat, fs_nr, reisepass):
  admin, buero, projektleiter, lagerleitung alle Zeilen; jede andere Nicht-Kiosk-Rolle nur die eigene;
  lager_display, stempel_terminal nie.
AENDERN:
  svnr/adresse: admin, buero, projektleiter, lagerleitung (A6, unveraendert);
  geb_dat/fs_nr/reisepass: NUR admin und buero.
Dazu: Bescheinigung lenkfreier Tage (VO 561) fuellt Geburtsdatum/FS-Nr. weiter aus dem Mitarbeiterstand -
fuer Rollen ohne Sicht bleibt das Feld leer, nie ein Fehler. Eigenes Profil: eigene Werte nur ansehen, nur mit Wert.
Die Matrix wird mit dem echten Code aus index.html in node ausgefuehrt.
"""
import json
import os
import shutil
import subprocess
import tempfile

import pytest

NODE = shutil.which("node")
needs_node = pytest.mark.skipif(not NODE, reason="node fehlt")

ALLE_SEHEN = ["admin", "buero", "projektleiter", "lagerleitung"]
NUR_EIGENE = ["monteur", "helfer", "techniker", "obermonteur"]
KIOSK = ["lager_display", "stempel_terminal"]
ROLLEN = ALLE_SEHEN + NUR_EIGENE + KIOSK
DREI_AENDERN = ["admin", "buero"]


def _block(src, kopf, ende="\n}"):
    assert src.count(kopf) == 1, "Anker nicht eindeutig: " + kopf[:80]
    i = src.index(kopf)
    return src[i:src.index(ende, i + len(kopf)) + len(ende)]


def _zeile(src, kopf):
    assert src.count(kopf) == 1, "Anker nicht eindeutig: " + kopf[:80]
    i = src.index(kopf)
    return src[i:src.index("\n", i)]


def _teil(src, a, b):
    assert src.count(a) == 1, "Anker nicht eindeutig: " + a[:80]
    i = src.index(a)
    return src[i:src.index(b, i)]


def _node(js):
    fd, pfad = tempfile.mkstemp(suffix=".js", prefix="pd_a6b_")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(js)
        r = subprocess.run([NODE, pfad], capture_output=True, text=True, encoding="utf-8", timeout=120)
    finally:
        os.remove(pfad)
    assert r.returncode == 0, r.stderr[-2000:]
    return json.loads(r.stdout.strip().splitlines()[-1])


def _rollen_code(src):
    return "\n".join([_block(src, "function _maPersDatenRolle(u){"), _block(src, "function _maSvAdrRolle(u){"),
                      _block(src, "function _maStaffRolle(u){")])


# ── 1. Datenweg je Rolle: Server -> Mischung -> _mapWorker (und Geraetespeicher) ──
def _datenweg(src):
    code = "\n".join([
        _zeile(src, 'const _WORKER_SAFE_COLS="'),
        _zeile(src, 'const _WORKER_PERS_COLS="'),
        _zeile(src, "function _kontoJetzt(){"),
        _zeile(src, "function _istKioskRolle(r){"),
        _rollen_code(src),
        _block(src, "async function _sbRpcLesen(fn){"),
        _block(src, "async function _workersPersonaldatenLesen(){"),
        _block(src, "async function _workersMitPersonaldaten(rows){"),
        _block(src, "function _workersPersSchnitt(liste){"),
        _block(src, "function _mapWorker(w){"),
    ])
    return r"""
var SB_REST="https://x/rest/v1";var ROLLE="",MID="";
var localStorage={getItem:function(){return JSON.stringify({role:ROLLE,monteurId:MID});}};
async function _authRetry(f){return f();} function _fT(o){return o;} function _sbH(h){return h||{};}
function _rlsLeer(l){return !!(l&&l.__rlsFehler);}
const DB=[{id:"w1",name:"A",role:"Monteur",fs:"B",phone:"1",svnr:"S1",adresse:"A1",geb_dat:"2000-01-01",fs_nr:"F1",reisepass:"R1",stundensatz:40},
          {id:"w2",name:"B",role:"Monteur",fs:"C",phone:"2",svnr:"S2",adresse:"A2",geb_dat:"1999-02-02",fs_nr:"F2",reisepass:"R2",stundensatz:50}];
const VIER=["admin","buero","projektleiter","lagerleitung"];
async function fetch(url){
  /* Server wie im Satz: alle Zeilen fuer die vier Rollen, sonst nur die eigene, Kiosk 42501 */
  if(ROLLE==="lager_display"||ROLLE==="stempel_terminal")return {ok:false,status:403,json:async()=>null,text:async()=>'{"code":"42501"}'};
  const ks=_WORKER_PERS_COLS.split(",");
  const z=DB.filter(w=>VIER.includes(ROLLE)||w.id===MID).map(w=>{const o={id:w.id};ks.forEach(k=>o[k]=w[k]);return o;});
  return {ok:true,status:200,json:async()=>z,text:async()=>""};
}
async function _sbGet(){throw new Error("unerwartet");}
function serverZeilen(){const ks=_WORKER_SAFE_COLS.split(",");return DB.map(w=>{const o={};ks.forEach(k=>{if(k in w)o[k]=w[k];});return o;});}
%s
""" % code


@needs_node
@pytest.mark.parametrize("rolle", ROLLEN)
def test_sehen_matrix_datenweg(index_html, rolle):
    js = _datenweg(index_html) + r"""
(async()=>{
  ROLLE=%s;MID="w1";
  const roh=await _workersMitPersonaldaten(serverZeilen());
  const srv=(roh||[]).map(_mapWorker);
  /* Geraetespeicher aus einer alten Version mit allen Feldern */
  const cache=_workersPersSchnitt(DB.map(_mapWorker));
  console.log(JSON.stringify({srv,cache}));
})().catch(e=>{console.error(e&&e.stack||e);process.exit(1);});
""" % json.dumps(rolle)
    o = _node(js)
    for quelle in ("srv", "cache"):
        eigen, fremd = o[quelle][0], o[quelle][1]
        assert fremd["n"] == "B" and fremd["fs"] == "C" and fremd["tel"] == "2" and fremd["stundensatz"] == 50, (quelle, fremd)
        if rolle in ALLE_SEHEN:
            assert (fremd["svnr"], fremd["gebDat"], fremd["fsNr"], fremd["reisepass"]) == ("S2", "1999-02-02", "F2", "R2"), (quelle, fremd)
        else:
            assert (fremd["svnr"], fremd["gebDat"], fremd["fsNr"], fremd["reisepass"]) == ("", "", "", ""), (quelle, fremd)
        if rolle in KIOSK:
            assert (eigen["svnr"], eigen["gebDat"], eigen["fsNr"], eigen["reisepass"]) == ("", "", "", ""), (quelle, eigen)
        else:
            assert (eigen["svnr"], eigen["gebDat"], eigen["fsNr"], eigen["reisepass"]) == ("S1", "2000-01-01", "F1", "R1"), (quelle, eigen)


# ── 2. Mitarbeiter-Detail: sehen/aendern je Rolle ───────────────────────────
def _detail(src):
    return _teil(src, ", React.createElement('span', { style: {color:V.dm}}, \"FS-Nr.\")",
                 ", React.createElement('span', { style: {color:V.dm}}, \"Eintritt\")")


@needs_node
def test_detail_matrix(index_html):
    js = r"""
const window={};
%s;
%s
const V={dm:"#888"},mono="monospace";const II=()=>({});const updMonteur=()=>{};const fdt=d=>"D:"+d;
const React={createElement:(t,p,...k)=>({t,p:p||{},k})};
function teile(n,acc){
  if(n==null||n===false||n===true)return acc;
  if(Array.isArray(n)){n.forEach(x=>teile(x,acc));return acc;}
  if(typeof n==="object"){if(n.t==="input")acc.push("IN:"+n.p.value);teile(n.k,acc);return acc;}
  acc.push(String(n));return acc;
}
const selM={id:"w2",svnr:"9876 150372",reisepass:"P 4455667",gebDat:"1999-02-02",fsNr:"F2"};
const out={};
for(const role of %s){const curUser={role};const isAdmin=_maStaffRolle(curUser);out[role]=teile([0 %s].slice(1),[]);}
console.log(JSON.stringify(out));
""" % (_block(index_html, "window._maskSVNR=(svnr,isAdmin)=>{", "};"), _rollen_code(index_html), json.dumps(ROLLEN), _detail(index_html))
    o = _node(js)
    for role in ROLLEN:
        t = o[role]
        ein = [x for x in t if x.startswith("IN:")]
        if role in DREI_AENDERN:
            assert ein == ["IN:F2", "IN:9876 150372", "IN:P 4455667", "IN:1999-02-02"], (role, t)
        elif role in ("projektleiter", "lagerleitung"):
            assert ein == ["IN:9876 150372"], (role, t)          # nur SV-Nr. aendern
            assert "F2" in t and "P 4455667" in t and "D:1999-02-02" in t, (role, t)  # die drei nur sehen
        else:
            assert ein == [], (role, t)
            alles = " ".join(t)
            assert "F2" not in alles and "4455667" not in alles and "1999" not in alles and "150372" not in alles, (role, t)


# ── 3. Neu-Formular: Geburtsdatum/FS-Nr./Reisepass nur admin+buero ────────────
def test_neu_formular(index_html):
    for feld in ("gebDat", "fsNr", "reisepass"):
        assert ("_maPersDatenRolle(curUser)&&React.createElement('div', {}, React.createElement('label', { htmlFor:\"lbl_monteurNew_"
                + feld + "\"") in index_html, feld
    assert "_maSvAdrRolle(curUser)&&React.createElement('div', {}, React.createElement('label', { htmlFor:\"lbl_monteurNew_svnr\"" in index_html


# ── 4. updMonteur: Aendern-Matrix ───────────────────────────────────────────
FELDER = ["svnr", "adresse", "gebDat", "fsNr", "reisepass", "n", "tel"]


def _darf(rolle, feld):
    if feld in ("gebDat", "fsNr", "reisepass"):
        return rolle in DREI_AENDERN
    if feld in ("svnr", "adresse"):
        return rolle in ALLE_SEHEN
    return rolle in ("admin", "buero", "projektleiter")


@needs_node
def test_aendern_matrix(index_html):
    zeile = _zeile(index_html, "const updMonteur=(id,f,v)=>{")
    js = _rollen_code(index_html) + r"""
let n=0;const setMonteure=()=>{};const _wmTimer={current:{}};
const SQ={push:x=>n++};const setTimeout=f=>{f();return 1;};const clearTimeout=()=>{};
const out={};
for(const role of %s){for(const feld of %s){
  const curUser={role};const isAdmin=_maStaffRolle(curUser);n=0;
  %s
  updMonteur("w1",feld,"x");out[role+"|"+feld]=n===1;
}}
console.log(JSON.stringify(out));
""" % (json.dumps(ROLLEN), json.dumps(FELDER), zeile.replace("const updMonteur=", "const updMonteur=", 1))
    o = _node(js)
    falsch = [k for k, v in o.items() if v != _darf(*k.split("|"))]
    assert not falsch, falsch


# ── 5. Eigenes Profil: nur ansehen, nur mit Wert ────────────────────────────
@needs_node
def test_eigenes_profil(index_html):
    teil = _teil(index_html, '(meW&&meW.fsNr)?_pRow("FS-Nr.",meW.fsNr):null,', "/* v3.9.1181 A6 / v3.9.1182 A6b")
    js = r"""
const _pRow=(l,v)=>({l,v});const fdt=d=>"D:"+d;
function zeig(meW){return [%s].filter(Boolean);}
console.log(JSON.stringify({voll:zeig({fsNr:"F1",gebDat:"2000-01-01",reisepass:"R1",svnr:"S1"}),leer:zeig({fsNr:"",gebDat:"",reisepass:"",svnr:""}),ohne:zeig(null)}));
""" % teil
    o = _node(js)
    assert o["voll"] == [{"l": "FS-Nr.", "v": "F1"}, {"l": "Geburtsdatum", "v": "D:2000-01-01"},
                         {"l": "Reisepass-Nr.", "v": "R1"}, {"l": "SV-Nr.", "v": "S1"}]
    assert o["leer"] == [] and o["ohne"] == []


# ── 6. Bescheinigung lenkfreier Tage (VO 561): Vorbelegung je Rolle, nie ein Fehler ──
AUSWAHL = 'const v=e.target.value;const m=monteure.find(x=>x.n===v);setBeschForm(f=>({...f,fahrer:v,gebDat:m&&m.gebDat||"",fsNr:m&&m.fsNr||"",seitDat:m&&m.eintritt||""}));'
VERLAUF = 'const m=monteure.find(x=>x.n===bh.fahrer);setBeschForm({fahrer:bh.fahrer,gebDat:m&&m.gebDat||"",fsNr:m&&m.fsNr||"",seitDat:m&&m.eintritt||"",vonDat:"",vonUhr:"00:00",bisDat:"",bisUhr:"24:00",grund:bh.grund||"andere",ort:bh.ort||"Kirchberg"});'


@needs_node
@pytest.mark.parametrize("rolle", ROLLEN)
def test_bescheinigung_vorbelegung(index_html, rolle):
    assert index_html.count(AUSWAHL) == 1 and index_html.count(VERLAUF) == 1
    js = _datenweg(index_html) + r"""
(async()=>{
  ROLLE=%s;MID="w1";
  const roh=await _workersMitPersonaldaten(serverZeilen());
  const monteure=(roh||[]).map(_mapWorker);
  const out={};
  for(const name of ["A","B","Unbekannt"]){
    let st={};const setBeschForm=x=>{st=typeof x==="function"?x(st):x;};
    const e={target:{value:name}};
    {%s}
    const a={gebDat:st.gebDat,fsNr:st.fsNr};
    const bh={fahrer:name};
    {%s}
    out[name]=[a,{gebDat:st.gebDat,fsNr:st.fsNr}];
  }
  console.log(JSON.stringify(out));
})().catch(e=>{console.error(e&&e.stack||e);process.exit(1);});
""" % (json.dumps(rolle), AUSWAHL, VERLAUF)
    o = _node(js)
    eigen = {"gebDat": "2000-01-01", "fsNr": "F1"}
    fremd = {"gebDat": "1999-02-02", "fsNr": "F2"}
    leer = {"gebDat": "", "fsNr": ""}
    for weg in (0, 1):
        assert o["Unbekannt"][weg] == leer
        assert o["A"][weg] == (leer if rolle in KIOSK else eigen), (rolle, o)
        assert o["B"][weg] == (fremd if rolle in ALLE_SEHEN else leer), (rolle, o)
