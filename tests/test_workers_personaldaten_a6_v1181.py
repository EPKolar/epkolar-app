# -*- coding: utf-8 -*-
"""v3.9.1181 A6 SV-Nr./Adresse in workers (Entscheid GF 26.12.2026, praezisiert 27.12.) - App-Seite.

Entscheid:
  * NUR Adresse (adresse) und SV-Nummer (svnr) ALLER Mitarbeiter sehen und aendern:
    admin, buero, projektleiter, lagerleitung.
  * Alle anderen angemeldeten Konten: nur die EIGENE SV-Nr./Adresse (nur Ansicht), alle anderen Felder wie bisher.
  * Kiosk-Rollen (lager_display, stempel_terminal): nie SV-Nr./Adresse, Anzeige sonst unveraendert.
  * Alle anderen Felder (Telefon, Geburtsdatum, Fuehrerschein, FS-Nr., Reisepass, Stundensatz, ...) bleiben
    fuer jede Rolle wie in bce7b9b (geladen und angezeigt).
Die Datenbank bekommt spaeter Spaltenrechte (Entwurf SATZ-A6-workers-personaldaten.sql, nicht im Repo).
Dann bricht jedes select=* auf workers und jede Schreibantwort (return=representation) ohne
Spaltenliste mit 42501. Diese Version muss deshalb gegen die heutige DB UND nach dem Satz laufen.
"""
import json
import os
import re
import shutil
import subprocess
import tempfile

import pytest

NODE = shutil.which("node")
needs_node = pytest.mark.skipif(not NODE, reason="node fehlt")

GEMEINSAM = ["id", "name", "vorname", "role", "phone", "email", "fs", "geb_dat", "fs_nr", "reisepass", "stundensatz",
             "eintritt", "austritt", "nfc_uid", "notfallkontakt", "notizen", "active", "created_at", "updated_at"]
PERS_APP = ["svnr", "adresse"]
PERS_DB = PERS_APP
# _mapWorker liest diese Felder - alle (ausser svnr) muessen weiter fuer jede Rolle geladen werden
MAPPER_DB = ["id", "name", "vorname", "role", "phone", "email", "fs", "geb_dat", "fs_nr", "reisepass", "eintritt",
             "austritt", "stundensatz"]
BERECHTIGT = ["admin", "buero", "projektleiter", "lagerleitung"]
EIGENE = ["monteur", "helfer", "techniker", "obermonteur", ""]
KIOSKROLLEN = ["lager_display", "stempel_terminal"]


def _block(src, kopf, ende="\n}"):
    assert src.count(kopf) == 1, "Anker nicht eindeutig: " + kopf[:80]
    i = src.index(kopf)
    return src[i:src.index(ende, i + len(kopf)) + len(ende)]


def _zeile(src, kopf):
    assert src.count(kopf) == 1, "Anker nicht eindeutig: " + kopf[:80]
    i = src.index(kopf)
    return src[i:src.index("\n", i)]


def _node(js):
    fd, pfad = tempfile.mkstemp(suffix=".js", prefix="pd_a6_")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(js)
        r = subprocess.run([NODE, pfad], capture_output=True, text=True, encoding="utf-8", timeout=120)
    finally:
        os.remove(pfad)
    assert r.returncode == 0, r.stderr[-2000:]
    return json.loads(r.stdout.strip().splitlines()[-1])


def _spalten(src, name):
    m = re.search(r'const ' + name + r'="([^"]*)";', src)
    assert m, name
    return m.group(1).split(",")


def _selfuer_code(src):
    return "\n".join([
        _zeile(src, 'const _USER_SAFE_COLS="'),
        _zeile(src, 'const _WORKER_SAFE_COLS="'),
        _zeile(src, 'const _WORKER_PERS_COLS="'),
        _zeile(src, "function _kontoJetzt(){"),
        _zeile(src, "function _istKioskRolle(r){"),
        _zeile(src, "function _sbSelFuer(table){"),
        _zeile(src, "function _sbSpaltenTab(table){"),
    ])


# ── 1. Spaltenlisten ─────────────────────────────────────────────────────────
def test_spaltenlisten_genau(index_html):
    assert _spalten(index_html, "_WORKER_SAFE_COLS") == GEMEINSAM
    assert _spalten(index_html, "_WORKER_PERS_COLS") == PERS_APP
    for c in PERS_DB:
        assert c not in GEMEINSAM
    for c in MAPPER_DB:
        if c != "svnr":
            assert c in GEMEINSAM, c  # bisher per select=* geladen -> weiter geladen


@needs_node
def test_spaltenliste_je_rolle(index_html):
    js = r"""
var ROLLE="";var localStorage={getItem:function(k){return k==="epkolar_user"?JSON.stringify({id:"u1",role:ROLLE,monteur_id:"w1"}):null;}};
%s
const out={};
for(const r of %s){ROLLE=r;out[r]=_sbSelFuer("workers");}
ROLLE="admin";out.__users=_sbSelFuer("users");out.__projects=_sbSelFuer("projects");
out.__tab=[_sbSpaltenTab("workers"),_sbSpaltenTab("users"),_sbSpaltenTab("projects")];
localStorage.getItem=function(){return "{kaputt";};out.__kaputt=_sbSelFuer("workers");
console.log(JSON.stringify(out));
""" % (_selfuer_code(index_html), json.dumps(BERECHTIGT + EIGENE + KIOSKROLLEN))
    o = _node(js)
    for r in BERECHTIGT + EIGENE + KIOSKROLLEN:
        assert o[r] == "select=" + ",".join(GEMEINSAM), r  # Kiosk: Anzeige unveraendert, nur ohne svnr/adresse
    assert o["__kaputt"] == "select=" + ",".join(GEMEINSAM)  # kaputter Speicher: nie select=*
    assert o["__users"].startswith("select=id,") and o["__projects"] == "select=*"
    assert o["__tab"] == [True, True, False]


# ── 2. Kein select=* und keine Personalspalte auf workers ausserhalb des Helfers ──
def test_kein_workers_read_mit_stern_oder_personalspalte(index_html):
    helfer = _block(index_html, "async function _workersPersonaldatenLesen(){")
    rest = index_html.replace(helfer, "")
    treffer = []
    for m in re.finditer(r"""(?:_sbGet(?:Order|Anon)?|_api\.get)\(\s*["']workers["']\s*(?:,\s*([^)]*))?\)""", rest):
        arg = m.group(1) or ""
        if "select=*" in arg:
            treffer.append(m.group(0))
        sel = re.search(r"select=([^&'\"]*)", arg)
        if sel:
            for c in sel.group(1).split(","):
                if c.strip() in PERS_DB:
                    treffer.append(m.group(0))
        for c in PERS_DB:
            if re.search(r"(^|[&'\"])" + c + r"=", arg):
                treffer.append(m.group(0))  # Filter auf Personalspalte braucht Leserecht
    for m in re.finditer(r"""SB_REST\+["']/workers\?[^;]*""", rest):
        if "select=*" in m.group(0):
            treffer.append(m.group(0)[:120])
    assert not treffer, treffer
    # rohe REST-Adressen auf workers ohne Spaltenliste: nur select=id-Proben
    for m in re.finditer(r"""/rest/v1/workers\?select=([a-z_,]+)""", rest):
        assert m.group(1) == "id", m.group(0)
    for m in re.finditer(r"""SB_REST\+"/workers\?select=([a-z_,]+)""", rest):
        assert m.group(1) == "id", m.group(0)


def test_rpc_und_direktlesen_nur_im_helfer(index_html):
    helfer = _block(index_html, "async function _workersPersonaldatenLesen(){")
    assert '"select=id,"+_WORKER_PERS_COLS' in helfer
    assert '_sbRpcLesen("workers_personaldaten")' in helfer
    assert index_html.count('"workers_personaldaten"') == 1


# ── 3. Schreibwege: Antwort nur mit gemeinsamen Spalten ─────────────────────
@needs_node
@pytest.mark.parametrize("rolle", ["admin", "lagerleitung", "monteur"])
def test_schreibwege_workers_mit_spaltenliste(index_html, rolle):
    code = "\n".join([
        _selfuer_code(index_html),
        _block(index_html, "async function _sbPost(table,data,minimal){"),
        _block(index_html, "async function _sbUpsert(table,data,minimal){"),
        _block(index_html, "async function _sbPatch(table,id,data){"),
        _block(index_html, "async function _sbDelete(table,id){"),
    ])
    js = r"""
var window={};var SB_REST="https://x/rest/v1";var urls=[];
var localStorage={getItem:function(k){return k==="epkolar_user"?JSON.stringify({id:"u1",role:%s}):null;}};
const _RLS_SILENT_DENIAL_LABELS={};
async function _dbOhneDateien(t,i,d){return d;}
async function _authRetry(f){return f();}
function _fT(o){return o;} function _sbWH(p){return {Prefer:p||"return=representation"};} function _sbH(h){return h||{};}
function _onAuthFail(){} function _sbLoeschZahl(){}
function fetch(url,o){urls.push([o.method+" "+url,(o.headers||{}).Prefer||""]);return Promise.resolve({ok:true,status:200,json:async()=>[{id:"w1"}],text:async()=>""});}
%s
(async()=>{
  await _sbPatch("workers","w1",{svnr:"x"});
  await _sbPost("workers",{id:"w1"});
  await _sbPost("workers",{id:"w1"},true);
  await _sbUpsert("workers",{id:"w1"});
  await _sbDelete("workers","w1");
  await _sbPatch("projects","p1",{a:1});
  console.log(JSON.stringify(urls));
})().catch(e=>{console.error(e&&e.stack||e);process.exit(1);});
""" % (json.dumps(rolle), code)
    u = _node(js)
    sel = "select=" + ",".join(GEMEINSAM)
    assert u[0][0] == "PATCH https://x/rest/v1/workers?id=eq.w1&" + sel
    assert u[1][0] == "POST https://x/rest/v1/workers?" + sel
    assert u[2] == ["POST https://x/rest/v1/workers", "return=minimal"]  # keine Antwortzeile -> keine Liste
    assert u[3][0] == "POST https://x/rest/v1/workers?" + sel
    assert u[4][0] == "DELETE https://x/rest/v1/workers?id=eq.w1&" + sel
    assert u[5][0] == "PATCH https://x/rest/v1/projects?id=eq.p1"
    for url, prefer in u[:5]:
        for c in PERS_DB:
            assert c not in (url.split("?", 1) + [""])[1].replace("id=eq.w1", ""), (c, url)


def test_mitarbeiter_loeschen_antwort_mit_spaltenliste(index_html):
    assert ('fetch(SB_REST+"/workers?id=eq."+encodeURIComponent(id)+"&"+_sbSelFuer("workers"),'
            '_fT({method:"DELETE",headers:_sbWH("return=representation")}))') in index_html


def test_jede_direkte_workers_schreibantwort_hat_liste(index_html):
    """Jeder fetch auf /workers mit return=representation muss _sbSelFuer("workers") tragen."""
    for m in re.finditer(r'fetch\(SB_REST\+"/workers[^\n]*?return=representation', index_html):
        assert '_sbSelFuer("workers")' in m.group(0), m.group(0)[:160]


def test_warteschlange_schreibt_workers_ueber_die_helfer(index_html):
    # PUT /api/workers/<id> -> _sbPatch (mit Liste), POST -> _sbInsertIfAbsent (return=minimal)
    assert "const _patchRes=await _sbPatch(table,idOrSub,patchData);" in index_html
    ins = _block(index_html, "async function _sbInsertIfAbsent(table,data){")
    assert 'return=minimal,resolution=ignore-duplicates' in ins


# ── 4. Wer bekommt welche Personaldaten ─────────────────────────────────────
def _pd_harness(index_html, szenario):
    code = "\n".join([
        _zeile(index_html, 'const _WORKER_PERS_COLS="'),
        _zeile(index_html, "function _kontoJetzt(){"),
        _zeile(index_html, "function _istKioskRolle(r){"),
        _block(index_html, "function _maSvAdrRolle(u){"),
        _block(index_html, "async function _sbRpcLesen(fn){"),
        _block(index_html, "async function _workersPersonaldatenLesen(){"),
        _block(index_html, "async function _workersMitPersonaldaten(rows){"),
    ])
    js = r"""
var SB_REST="https://x/rest/v1";var anfragen=[];var methoden=[];var S=%s;
var localStorage={getItem:function(k){return k==="epkolar_user"?JSON.stringify({id:"u1",role:S.rolle,monteurId:S.mid||""}):null;}};
async function _authRetry(f){return f();}
function _fT(o){return o;} function _sbH(h){return h||{};}
function _rlsLeer(l){return !!(l&&l.__rlsFehler);}
function _antwort(st,body){return {ok:st>=200&&st<300,status:st,json:async()=>JSON.parse(body),text:async()=>body};}
var ALLE=[{id:"w1",svnr:"S1",adresse:"A1",reisepass:"X"},{id:"w2",svnr:"S2",adresse:"A2"}];
async function fetch(url,o){
  anfragen.push(url);methoden.push((o&&o.method)||"GET");
  if(url.indexOf("/rpc/workers_personaldaten")>=0){if(S.pd==="netz")throw new Error("Failed to fetch");if(S.pd==="fehlt")return _antwort(404,'{"code":"PGRST202"}');if(S.pd==="verboten")return _antwort(403,'{"code":"42501"}');return _antwort(200,JSON.stringify(ALLE));}
  return _antwort(500,"unerwartet");
}
async function _sbGet(t,f){anfragen.push("GET "+t+"?"+f);methoden.push("GET");if(f.indexOf("id=eq.")===0){const id=decodeURIComponent(f.split("&")[0].slice(6));return ALLE.filter(x=>x.id===id).map(x=>({...x,svnr:"D"+x.id}));}return ALLE.map(x=>({...x,svnr:"D"+x.id}));}
%s
(async()=>{
  const rows=[{id:"w1",name:"Anna"},{id:"w2",name:"Bert"}];
  let res=null,fehler=null;
  try{res=S.direkt?await _workersPersonaldatenLesen():await _workersMitPersonaldaten(rows);}catch(e){fehler=String(e&&e.message||e);}
  console.log(JSON.stringify({res:res,fehler:fehler,anfragen:anfragen,methoden:methoden}));
})().catch(e=>{console.error(e&&e.stack||e);process.exit(1);});
""" % (json.dumps(szenario), code)
    return _node(js)


@needs_node
@pytest.mark.parametrize("rolle", BERECHTIGT)
def test_berechtigte_bekommen_alle_ueber_funktion_per_get(index_html, rolle):
    o = _pd_harness(index_html, {"rolle": rolle, "pd": "ok", "mid": "w9"})
    assert o["anfragen"] == ["https://x/rest/v1/rpc/workers_personaldaten"]
    assert o["methoden"] == ["GET"]
    assert o["res"][0]["svnr"] == "S1" and o["res"][0]["adresse"] == "A1"
    assert o["res"][1]["svnr"] == "S2" and o["res"][1]["adresse"] == "A2"
    assert "reisepass" not in o["res"][0]  # aus der Funktion werden nur svnr/adresse uebernommen


@needs_node
@pytest.mark.parametrize("rolle", ["monteur", "helfer", "techniker", "obermonteur"])
def test_andere_bekommen_nur_die_eigene_zeile(index_html, rolle):
    # Auch wenn der Server (fehlerhaft) alle Zeilen liefert: in die App kommt nur die eigene.
    o = _pd_harness(index_html, {"rolle": rolle, "pd": "ok", "mid": "w1"})
    assert o["methoden"] == ["GET"]
    assert o["res"][0]["svnr"] == "S1" and o["res"][0]["adresse"] == "A1"
    assert o["res"][1] == {"id": "w2", "name": "Bert"}


@needs_node
@pytest.mark.parametrize("rolle", ["monteur", ""])
def test_ohne_eigene_zuordnung_keine_anfrage(index_html, rolle):
    o = _pd_harness(index_html, {"rolle": rolle, "pd": "ok", "mid": ""})
    assert o["anfragen"] == []
    assert o["res"] == [{"id": "w1", "name": "Anna"}, {"id": "w2", "name": "Bert"}]


@needs_node
@pytest.mark.parametrize("rolle", KIOSKROLLEN)
def test_kiosk_fragt_nie_nach_personaldaten(index_html, rolle):
    o = _pd_harness(index_html, {"rolle": rolle, "pd": "ok", "mid": "w1"})
    assert o["anfragen"] == []
    assert o["res"] == [{"id": "w1", "name": "Anna"}, {"id": "w2", "name": "Bert"}]
    # zweite Linie: auch der Lese-Helfer selbst fragt fuer Kiosk-Rollen nie
    o2 = _pd_harness(index_html, {"rolle": rolle, "pd": "ok", "mid": "w1", "direkt": True})
    assert o2["anfragen"] == [] and o2["res"]["verboten"] is True and o2["res"]["rows"] == []


@needs_node
def test_heutige_db_ohne_funktion_ausdrueckliche_liste(index_html):
    o = _pd_harness(index_html, {"rolle": "buero", "pd": "fehlt"})
    assert o["anfragen"][1] == "GET workers?select=id," + ",".join(PERS_APP)
    assert o["res"][0]["svnr"] == "Dw1" and o["res"][1]["svnr"] == "Dw2"
    o2 = _pd_harness(index_html, {"rolle": "monteur", "pd": "fehlt", "mid": "w2"})
    assert o2["anfragen"][1] == "GET workers?id=eq.w2&select=id," + ",".join(PERS_APP)
    assert o2["res"][0] == {"id": "w1", "name": "Anna"} and o2["res"][1]["svnr"] == "Dw2"


@needs_node
def test_netzfehler(index_html):
    o = _pd_harness(index_html, {"rolle": "admin", "pd": "netz"})
    assert o["res"] is None and o["fehler"] is None  # Geraetespeicher bleibt
    o2 = _pd_harness(index_html, {"rolle": "monteur", "pd": "netz", "mid": "w1"})
    assert o2["res"] == [{"id": "w1", "name": "Anna"}, {"id": "w2", "name": "Bert"}]  # Namensliste geht vor


@needs_node
def test_verboten_ohne_rueckfall(index_html):
    o = _pd_harness(index_html, {"rolle": "projektleiter", "pd": "verboten"})
    assert o["res"] == [{"id": "w1", "name": "Anna"}, {"id": "w2", "name": "Bert"}]
    assert len(o["anfragen"]) == 1  # kein direktes Lesen nach 42501


def test_ladeweg_mischt_personaldaten(index_html):
    assert ('getWorkers: async function() { const rows=await _sbGetOrder("workers","name.asc"); '
            'return _workersMitPersonaldaten(rows); }') in index_html


# ── 5. Rollenregel und Geraetespeicher ──────────────────────────────────────
@needs_node
def test_sv_adr_rolle_und_reisepass_regel_unveraendert(index_html):
    js = _block(index_html, "function _maSvAdrRolle(u){") + "\n" + _block(index_html, "function _maPersDatenRolle(u){") + """
const out={};for(const r of %s){out[r]=[_maSvAdrRolle({role:r}),_maPersDatenRolle({role:r})];}
console.log(JSON.stringify(out));""" % json.dumps(BERECHTIGT + EIGENE + KIOSKROLLEN)
    o = _node(js)
    assert {r for r in o if o[r][0]} == set(BERECHTIGT)
    assert {r for r in o if o[r][1]} == {"admin", "buero"}  # Reisepass wie bce7b9b


@needs_node
def test_geraetespeicher_schnitt(index_html):
    code = "\n".join([
        _zeile(index_html, "function _kontoJetzt(){"),
        _zeile(index_html, "function _istKioskRolle(r){"),
        _block(index_html, "function _maSvAdrRolle(u){"),
        _block(index_html, "function _workersPersSchnitt(liste){"),
    ])
    js = r"""
var ROLLE="",MID="";var localStorage={getItem:function(){return JSON.stringify({role:ROLLE,monteurId:MID});}};
%s
const L=[{id:"w1",n:"A",svnr:"S1",adresse:"A1",reisepass:"R1",gebDat:"2000-01-01",fsNr:"F1",stundensatz:40,fs:"B",tel:"1"},{id:"w2",n:"B",svnr:"S2",reisepass:"R2",gebDat:"1999-01-01",stundensatz:50,fs:"C"}];
const out={};
for(const [r,m] of [["admin",""],["lagerleitung",""],["projektleiter",""],["monteur","w1"],["monteur",""],["lager_display","w1"]]){ROLLE=r;MID=m;out[r+"|"+m]=_workersPersSchnitt(L);}
out.unveraendert=L;
console.log(JSON.stringify(out));
""" % code
    o = _node(js)
    assert o["admin|"][1]["svnr"] == "S2" and o["lagerleitung|"][1]["svnr"] == "S2" and o["projektleiter|"][1]["svnr"] == "S2"
    m = o["monteur|w1"]
    assert m[0]["svnr"] == "S1" and m[0]["adresse"] == "A1"       # eigene Zeile bleibt
    assert m[1]["svnr"] == ""                                     # fremde SV-Nr. weg
    # alle anderen Felder wie bisher
    assert m[1]["reisepass"] == "R2" and m[1]["gebDat"] == "1999-01-01" and m[1]["stundensatz"] == 50 and m[1]["fs"] == "C"
    assert all(w["svnr"] == "" for w in o["monteur|"])
    k = o["lager_display|w1"]
    assert all(w["svnr"] == "" for w in k) and k[0]["adresse"] == ""
    assert k[0]["reisepass"] == "R1" and k[0]["tel"] == "1" and k[0]["n"] == "A"   # Kiosk sonst unveraendert
    assert "adresse" not in k[1]                                  # fehlendes Feld wird nicht erfunden
    assert o["unveraendert"][1]["svnr"] == "S2"                   # Eingabe nicht veraendert


def test_cache_pfad_schneidet(index_html):
    assert "setMonteure(_workersPersSchnitt(mt.map(_mapWorker)));" in index_html


# ── 6. Mitarbeiter-Ansicht ──────────────────────────────────────────────────
def test_mitarbeiter_ansicht_rechte(index_html):
    assert ('const updMonteur=(id,f,v)=>{if(!isAdmin&&!(_maSvAdrRolle(curUser)&&(f==="svnr"||f==="adresse")))return;'
            in index_html)
    # SV-Nr. nach neuer Regel
    assert "\"SV-Nr.\"), _maSvAdrRolle(curUser)?React.createElement('input', { value: selM.svnr||\"\"" in index_html
    assert "window._maskSVNR(selM.svnr,_maSvAdrRolle(curUser))" in index_html
    assert "_maSvAdrRolle(curUser)&&React.createElement('div', {}, React.createElement('label', { htmlFor:\"lbl_monteurNew_svnr\"" in index_html
    # alles andere wie bce7b9b
    assert "if(!isAdmin || (profilMode && _canSeeProfil)){" in index_html
    assert "\"Reisepass-Nr.\"), _maPersDatenRolle(curUser)?React.createElement('input', { value: selM.reisepass||\"\"" in index_html
    assert "_maPersDatenRolle(curUser)&&React.createElement('div', {}, React.createElement('label', { htmlFor:\"lbl_monteurNew_reisepass\"" in index_html
    assert '"FS-Nr."), isAdmin?React.createElement(\'input\', { value: selM.fsNr||""' in index_html
    assert '"Geburtsdatum"), isAdmin?React.createElement(\'input\', { type: "date", value: selM.gebDat||""' in index_html
    # eigenes Profil: SV-Nr. nur Anzeige; kein neues Geburtsdatum
    assert 'meW?_pRow("FS-Nr.",meW.fsNr):null,(meW&&meW.svnr)?_pRow("SV-Nr.",meW.svnr):null' in index_html
    assert '_pRow("Geburtsdatum"' not in index_html


@needs_node
@pytest.mark.parametrize("rolle,feld,erwartet", [
    ("lagerleitung", "svnr", True), ("lagerleitung", "adresse", True),
    ("lagerleitung", "reisepass", False), ("lagerleitung", "fsNr", False), ("lagerleitung", "gebDat", False),
    ("lagerleitung", "n", False), ("lagerleitung", "tel", False),
    ("projektleiter", "n", True), ("projektleiter", "svnr", True), ("projektleiter", "fsNr", True),
    ("buero", "reisepass", True), ("admin", "gebDat", True),
    ("monteur", "svnr", False), ("monteur", "n", False), ("lager_display", "svnr", False),
])
def test_upd_monteur_gate(index_html, rolle, feld, erwartet):
    zeile = _zeile(index_html, "const updMonteur=(id,f,v)=>{")
    js = _block(index_html, "function _maSvAdrRolle(u){") + "\n" + _block(index_html, "function _maStaffRolle(u){") + r"""
const curUser={role:%s};const isAdmin=_maStaffRolle(curUser);
let gesetzt=false,gepusht=[];const setMonteure=()=>{gesetzt=true;};const _wmTimer={current:{}};
const SQ={push:x=>gepusht.push(x)};const setTimeout=f=>{f();return 1;};const clearTimeout=()=>{};
%s
updMonteur("w1",%s,"x");
console.log(JSON.stringify({gesetzt:gesetzt,n:gepusht.length}));
""" % (json.dumps(rolle), zeile, json.dumps(feld))
    o = _node(js)
    assert o == {"gesetzt": erwartet, "n": 1 if erwartet else 0}
