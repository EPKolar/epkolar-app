# -*- coding: utf-8 -*-
"""3.9.1146 Versionsmessung: App meldet beim Start Version und Geraeteart.

GF 29.11. "2 ja" = Vorschlag A aus epk-entwurf-versionsmessung-2026-11-29.md:
activity_log-Zeile action=app_start, hoechstens EINE je Benutzer + Sitzung + Version + UTC-Tag,
geschrieben beim Start (App-useEffect) und beim Zurueckholen (visibilitychange).
details = {ver, geraet, pwa, sid} - sid = erste 8 Zeichen der vorhandenen session_id aus dem Token.
KEIN User-Agent, KEINE IP, keine volle Sitzungs-ID, keine neue Geraete-ID. Prefer return=minimal.
Schreibfehler werden geschluckt. "3 ja": app_start zaehlt in "In der App aktiv" und "Aktionen (7T)".

Der ECHTE _epkVersionMelden aus index.html laeuft in node mit Attrappen (fetch, localStorage,
navigator, steuerbare Uhr). Positivkontrollen: Sperrzeile entfernt -> Einmal-je-Tag rot;
User-Agent in details -> Nutzdaten-Pruefung rot.
"""
import base64
import json
import os
import shutil
import subprocess
import tempfile

import pytest

NODE = shutil.which("node")
needs_node = pytest.mark.skipif(not NODE, reason="node fehlt")

SID_VOLL = "1a2b3c4d-5e6f-7a8b-9c0d-112233445566"
UA = "Mozilla/5.0 (Linux; Android 14; SM-A556B) AppleWebKit/537.36 Chrome/131 Mobile Safari/537.36"
SPERRE = "    if(alt===key||window.__EPK_VERLOG===key)return;\n"
DETAILS = "details:JSON.stringify({ver:APP_VERSION,geraet:geraet,pwa:pwa,sid:sid})"


def _b64(o):
    return base64.urlsafe_b64encode(json.dumps(o).encode()).decode().rstrip("=")


TOKEN = _b64({"alg": "HS256"}) + "." + _b64({"sub": "x", "session_id": SID_VOLL, "role": "authenticated"}) + ".sig"


def _cut(src, kopf, ende):
    assert src.count(kopf) == 1, "Anker nicht eindeutig: " + kopf[:80]
    i = src.index(kopf)
    return src[i:src.index(ende, i + len(kopf)) + len(ende)]


def _node(js):
    fd, pfad = tempfile.mkstemp(suffix=".js", prefix="appstart1146_")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(js)
        r = subprocess.run([NODE, pfad], capture_output=True, text=True, encoding="utf-8", timeout=120)
    finally:
        os.remove(pfad)
    assert r.returncode == 0, r.stderr[-2000:]
    return json.loads(r.stdout.strip().splitlines()[-1])


HARNESS = r"""
var SUPABASE_URL="https://x.invalid";var SB_REST=SUPABASE_URL+"/rest/v1";var APP_VERSION="3.9.1146-supabase";
var _authToken=%(token)s;
var __now=Date.parse("2026-11-29T08:00:00Z");const _RD=Date;
class FD extends _RD{constructor(...a){if(a.length)super(...a);else super(__now);} static now(){return __now;}}
globalThis.Date=FD;
var __store={};var __lsKaputt=false;
var localStorage={getItem:function(k){if(__lsKaputt)throw new Error("ls");return k in __store?__store[k]:null;},
                  setItem:function(k,v){if(__lsKaputt)throw new Error("ls");__store[k]=String(v);}};
var navigator={onLine:true,userAgent:%(ua)s};
var window={matchMedia:function(q){return {matches:q==="(display-mode: standalone)"};}};
var __user={id:"u-monteur",role:"monteur"};window._curUser=function(){return __user;};
function _sbH(extra){const h={"apikey":"k","Authorization":"Bearer "+_authToken};if(extra)Object.assign(h,extra);return h;}
var __calls=[];var __antwort="ok";
function fetch(url,o){
  __calls.push({url:url,prefer:o&&o.headers&&o.headers.Prefer,body:o.body});
  if(__antwort==="wirft")throw new Error("sync");
  if(__antwort==="netz")return Promise.reject(new TypeError("Failed to fetch"));
  if(__antwort==="403")return Promise.resolve({ok:false,status:403});
  return Promise.resolve({ok:true,status:201});
}
%(sbwh)s
%(ft)s
%(jwt)s
%(fn)s
const tick=()=>new Promise(r=>setTimeout(r,0));
function reset(){__calls=[];__store={};window.__EPK_VERLOG="";__antwort="ok";__lsKaputt=false;navigator.onLine=true;
  __now=_RD.parse("2026-11-29T08:00:00Z");APP_VERSION="3.9.1146-supabase";}
(async()=>{
  const R={};let fehler=null;
  // 1) Start + mehrfaches Zurueckholen am selben Tag -> genau 1 Zeile
  reset();_epkVersionMelden("start",__user);await tick();
  for(let i=0;i<5;i++){__now+=60*60*1000;_epkVersionMelden("resume");await tick();}
  _epkVersionMelden("start",__user);await tick();
  R.einTag=__calls.length;R.erste=__calls[0]||null;
  // 2) in-flight: start und resume unmittelbar hintereinander
  reset();_epkVersionMelden("start",__user);_epkVersionMelden("resume");await tick();R.inflight=__calls.length;
  // 3) neuer UTC-Tag -> 2.
  reset();_epkVersionMelden("start",__user);await tick();__now=_RD.parse("2026-11-30T00:00:01Z");_epkVersionMelden("resume");await tick();
  R.neuerTag=__calls.length;R.resumeId=__calls[1]?JSON.parse(__calls[1].body).entity_id:null;
  // 4) neue Version -> 2.
  reset();_epkVersionMelden("start",__user);await tick();APP_VERSION="3.9.1147-supabase";_epkVersionMelden("start",__user);await tick();R.neueVersion=__calls.length;
  // 5) offline -> 0, danach online -> 1
  reset();navigator.onLine=false;_epkVersionMelden("start",__user);await tick();R.offline=__calls.length;
  navigator.onLine=true;_epkVersionMelden("resume");await tick();R.nachOffline=__calls.length;
  // 6) 403 -> Schluessel nicht gesetzt, naechster Aufruf versucht erneut
  reset();__antwort="403";_epkVersionMelden("start",__user);await tick();R.ls403=__store["epk_verlog"]||null;
  __antwort="ok";_epkVersionMelden("resume");await tick();R.nach403=__calls.length;
  // 7) Netzfehler und synchron werfendes fetch -> kein Wurf, erneuter Versuch moeglich
  try{reset();__antwort="netz";_epkVersionMelden("start",__user);await tick();await tick();__antwort="wirft";_epkVersionMelden("resume");await tick();
      __antwort="ok";_epkVersionMelden("resume");await tick();R.nachFehler=__calls.length;}catch(e){fehler=String(e);}
  // 8) localStorage wirft -> keine Ausnahme, Sperre im Speicher haelt im Seitenleben
  try{reset();__lsKaputt=true;_epkVersionMelden("start",__user);await tick();_epkVersionMelden("resume");await tick();R.lsKaputt=__calls.length;}catch(e){fehler=String(e);}
  // 9) zweites Geraet (andere Sitzung) desselben Benutzers am selben Tag -> eigene Zeile
  reset();_epkVersionMelden("start",__user);await tick();
  const _alt=_authToken;const p=JSON.parse(Buffer.from(_alt.split(".")[1],"base64").toString());p.session_id="ffffffff-0000";
  _authToken=_alt.split(".")[0]+"."+Buffer.from(JSON.stringify(p)).toString("base64url")+".sig";
  _epkVersionMelden("resume");await tick();R.zweiteSitzung=__calls.length;_authToken=_alt;
  // 10) ohne Benutzer / ohne Token -> nichts
  reset();const _u=__user;__user=null;_epkVersionMelden("resume");await tick();__user=_u;
  const _t=_authToken;_authToken=null;_epkVersionMelden("start");await tick();_authToken=_t;R.ohne=__calls.length;
  R.fehler=fehler;
  console.log(JSON.stringify(R));
})().catch(e=>{console.error(e&&e.stack||e);process.exit(1);});
"""


def _lauf(src):
    teile = {
        "token": json.dumps(TOKEN), "ua": json.dumps(UA),
        "sbwh": _cut(src, "function _sbWH(prefer){", "\n"),
        "ft": _cut(src, "function _fT(init,ms){", "\n}"),
        "jwt": _cut(src, "function _isJwtShape(t){", "\n"),
        "fn": _cut(src, "function _epkVersionMelden(art,user){", "\n}"),
    }
    return _node(HARNESS % teile)


def _pruefe_haeufigkeit(r):
    rot = []
    erw = {"einTag": 1, "inflight": 1, "neuerTag": 2, "neueVersion": 2, "offline": 0, "nachOffline": 1,
           "nach403": 2, "nachFehler": 3, "lsKaputt": 1, "zweiteSitzung": 2, "ohne": 0}
    for k, v in erw.items():
        if r.get(k) != v:
            rot.append((k, r.get(k), v))
    if r.get("ls403") is not None:
        rot.append(("ls403", r.get("ls403"), None))
    if r.get("fehler"):
        rot.append(("fehler", r.get("fehler"), None))
    return rot


def _pruefe_nutzdaten(c):
    rot = []
    if not c:
        return ["kein Aufruf"]
    if not c["url"].endswith("/rest/v1/activity_log"):
        rot.append("url")
    if c["prefer"] != "return=minimal":
        rot.append("prefer=%r" % c["prefer"])
    b = json.loads(c["body"])
    if sorted(b) != ["action", "details", "entity_id", "entity_type", "user_id"]:
        rot.append("body-Schluessel %r" % sorted(b))
    if (b.get("action"), b.get("entity_type"), b.get("entity_id"), b.get("user_id")) != ("app_start", "system", "start", "u-monteur"):
        rot.append("Kopf %r" % b)
    d = json.loads(b.get("details", "{}"))
    if sorted(d) != ["geraet", "pwa", "sid", "ver"]:
        rot.append("details-Schluessel %r" % sorted(d))
    if d.get("ver") != "3.9.1146-supabase" or d.get("geraet") != "Android" or d.get("pwa") is not True:
        rot.append("details-Werte %r" % d)
    if d.get("sid") != SID_VOLL[:8]:
        rot.append("sid %r" % d.get("sid"))
    roh = c["body"]
    for verboten in ("Mozilla", "SM-A556B", "AppleWebKit", SID_VOLL, "user_agent", "\"ip\""):
        if verboten in roh:
            rot.append("verboten " + verboten)
    return rot


@needs_node
def test_einmal_je_tag_und_fehler_geschluckt(index_html):
    r = _lauf(index_html)
    assert _pruefe_haeufigkeit(r) == [], r
    assert r["resumeId"] == "resume", r


@needs_node
def test_nutzdaten_genau_wie_vereinbart(index_html):
    r = _lauf(index_html)
    assert _pruefe_nutzdaten(r["erste"]) == [], r["erste"]


@needs_node
def test_positivkontrolle_ohne_sperre_rot(index_html):
    assert index_html.count(SPERRE) == 1
    r = _lauf(index_html.replace(SPERRE, ""))
    rot = [k for k, _, _ in _pruefe_haeufigkeit(r)]
    assert "einTag" in rot and "inflight" in rot, (rot, r)


@needs_node
def test_positivkontrolle_user_agent_rot(index_html):
    assert index_html.count(DETAILS) == 1
    r = _lauf(index_html.replace(DETAILS, DETAILS.replace("sid:sid})", "sid:sid,ua:ua})")))
    rot = _pruefe_nutzdaten(r["erste"])
    assert any(x.startswith("details-Schluessel") for x in rot) and "verboten Mozilla" in rot, rot


def test_verdrahtung_start_und_resume(index_html):
    i = index_html.index("\n function App(){")
    app = index_html[i:index_html.index("\n} exports.default = App;", i)]
    assert app.count('_epkVersionMelden("start",curUser)') == 1
    assert '[curUser&&curUser.id]' in app
    assert index_html.count('document.addEventListener("visibilitychange",()=>{try{if(document.visibilityState==="visible")_epkVersionMelden("resume");}catch(_v){}});') == 1
    # genau ein Schreibweg fuer app_start, und der traegt minimal
    assert index_html.count('action:"app_start"') == 1
    fn = _cut(index_html, "function _epkVersionMelden(art,user){", "\n}")
    assert fn.count('headers:_sbWH("return=minimal")') == 1
    assert "navigator.userAgent" in fn and fn.count("ua") >= 1
    assert "user_agent" not in fn and "ip:" not in fn


def test_app_start_zaehlt_in_kachel_und_statistik(index_html):
    """GF "3 ja": "In der App aktiv" und "Aktionen (7T)" zaehlen jede activity_log-Zeile, ohne Aktionsfilter."""
    kachel = '_sbGet("activity_log","select=user_id&created_at=gte."+new Date(td2()+"T00:00:00").toISOString()),'
    assert index_html.count(kachel) == 1
    assert "const activeWorkers=new Set((actLog||[]).map(a=>a.user_id).filter(Boolean)).size;" in index_html
    stat = 'actRows.forEach(r=>{if(!r.user_id)return;const _t=Date.parse(r.created_at||"");if(_t>=_ab7)_a7[String(r.user_id)]=(_a7[String(r.user_id)]||0)+1;});'
    assert index_html.count(stat) == 1
    abfrage = '_sbGetOrder("activity_log","created_at.desc","created_at=gte."+encodeURIComponent(_iso30))'
    assert index_html.count(abfrage) == 1
    assert "app_start" not in stat and "action" not in stat and "action" not in kachel
