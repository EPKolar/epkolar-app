# -*- coding: utf-8 -*-
"""3.9.1145 Vorschlag F: Fehlermeldungen kommen wieder an (auch von Monteur, Techniker, Lagertafel).

Befund (epk-entwurf-versionsmessung-2026-11-29.md, Abschnitt 1 und 7): die drei Fehlerwege
  - window.onerror / window.onunhandledrejection ueber _epkLogErrorThrottled  (js_error, promise_rejection)
  - _ViewBoundary.componentDidCatch                                             (view_boundary)
  - EpkErrorBoundary.componentDidCatch                                          (react_error)
schrieben activity_log mit _sbWH() = "Prefer: return=representation". PostgREST braucht dafuer die
SELECT-Policy (nur admin/projektleiter/buero) -> fuer monteur/techniker/lager_display 42501 / 403,
still vom .catch geschluckt. Fix: _sbWH("return=minimal") an genau diesen drei Stellen
(wie der Login-Weg seit v3.9.355). Keine DB- und keine Policy-Aenderung.

T1 fuehrt die ECHTEN Handler aus index.html in node aus (Attrappe fetch faengt die Kopfzeilen;
die Attrappe "Server" lehnt representation fuer Nicht-Staff mit 403 ab wie die RLS), je Rolle
monteur und admin. Zusaetzlich: die gesendeten Nutzdaten (action, entity_type, entity_id,
Schluessel von details) sind gegenueber 4d5c113 unveraendert - nur die Kopfzeile ist neu.
Positivkontrollen: (a) 4d5c113 muss rot sein (alle 4 Aktionen ohne minimal),
(b) Mutation "Kopfzeile an EINER Stelle entfernt" muss genau diese Stelle rot machen.

Die juprowa_*-Protokolle (_sbPost ohne minimal) sind OFFA-Code und bewusst NICHT angefasst.
"""
import json
import os
import shutil
import subprocess
import tempfile

import pytest

NODE = shutil.which("node")
needs_node = pytest.mark.skipif(not NODE, reason="node fehlt")
BASIS = "4d5c113"
AKTIONEN = ["js_error", "promise_rejection", "view_boundary", "react_error"]
STAFF = {"admin", "projektleiter", "buero"}

VB_ALT = "fetch(SUPABASE_URL+\"/rest/v1/activity_log\",_fT({method:'POST',headers:_sbWH(),body:JSON.stringify({user_id:(window._curUser()&&window._curUser().id)||'unknown',action:'view_boundary'"
VB_NEU = VB_ALT.replace("headers:_sbWH()", "headers:_sbWH(\"return=minimal\")")


def _cut(src, kopf, ende):
    assert src.count(kopf) == 1, "Anker nicht eindeutig: " + kopf[:80]
    i = src.index(kopf)
    return src[i:src.index(ende, i + len(kopf)) + len(ende)]


def _methode(src, klasse):
    k = _cut(src, "class " + klasse + " extends React.Component{", "\n  render(){")
    return _cut(k, "  componentDidCatch(err,info){", "\n  }\n")


def _node(js):
    fd, pfad = tempfile.mkstemp(suffix=".js", prefix="fehler1145_")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(js)
        r = subprocess.run([NODE, pfad], capture_output=True, text=True, encoding="utf-8", timeout=120)
    finally:
        os.remove(pfad)
    assert r.returncode == 0, r.stderr[-2000:]
    return json.loads(r.stdout.strip().splitlines()[-1])


HARNESS = r"""
var SUPABASE_URL="https://x.invalid";var APP_VERSION="9.9.9";var _authToken="tok";
var __store={};var localStorage={getItem:function(k){return k in __store?__store[k]:null;},setItem:function(k,v){__store[k]=String(v);}};
var navigator={onLine:true};var document={getElementById:function(){return null;}};
var window={_showToast:function(){}};
function _verAnzeige(v){return v;}
function _optionalChain(ops){let l;let v=ops[0];let i=1;while(i<ops.length){const op=ops[i];const fn=ops[i+1];i+=2;
  if((op==='optionalAccess'||op==='optionalCall')&&v==null)return undefined;
  if(op==='access'||op==='optionalAccess'){l=v;v=fn(v);}else if(op==='call'||op==='optionalCall'){v=fn((...a)=>v.call(l,...a));l=undefined;}}return v;}
function _sbH(extra){const h={"apikey":"k","Authorization":"Bearer tok"};if(extra)Object.assign(h,extra);return h;}
var __rolle="monteur";var __calls=[];
function fetch(url,o){
  const prefer=(o&&o.headers&&o.headers.Prefer)||null;
  const staff=%(staff)s.indexOf(__rolle)>=0;
  const status=(prefer==="return=minimal"||staff)?201:403;/* wie RLS: RETURNING braucht SELECT */
  __calls.push({url:url,prefer:prefer,status:status,body:JSON.parse(o.body)});
  return Promise.resolve({ok:status<300,status:status});
}
var React={Component:function(p){this.props=p;}};
React.Component.prototype.setState=function(){};
%(sbwh)s
%(ft)s
%(throttle)s
%(onerror)s
%(onrej)s
class VB extends React.Component{
%(vb)s
}
class EB extends React.Component{
%(eb)s
}
(async()=>{
  const out=[];
  for(const rolle of ["monteur","admin"]){
    __rolle=rolle;const user={id:"u-"+rolle,role:rolle};
    __store["epkolar_user"]=JSON.stringify(user);window._curUser=function(){return user;};
    const lauf=async function(pfad,f){__calls=[];window.__EP_LASTERR_TS=0;window.__EP_ERR_COUNT=0;window.__EP_ERRORS=[];
      f();await new Promise(r=>setTimeout(r,0));
      out.push({rolle:rolle,pfad:pfad,calls:__calls.map(c=>({url:c.url,prefer:c.prefer,status:c.status,action:c.body.action,
        entity_type:c.body.entity_type,entity_id:c.body.entity_id,user_id:c.body.user_id,
        body_keys:Object.keys(c.body).sort(),detail_keys:Object.keys(JSON.parse(c.body.details)).sort()}))});};
    await lauf("onerror",()=>window.onerror("Boom","a.js",1,2,new Error("Boom")));
    await lauf("onunhandledrejection",()=>window.onunhandledrejection({reason:new Error("Nope")}));
    await lauf("_ViewBoundary",()=>new VB({name:"Dispo"}).componentDidCatch(new Error("v"),{componentStack:"x"}));
    await lauf("EpkErrorBoundary",()=>new EB({}).componentDidCatch(new Error("r"),{componentStack:"y"}));
  }
  console.log(JSON.stringify(out));
})().catch(e=>{console.error(e&&e.stack||e);process.exit(1);});
"""


def _lauf(src):
    teile = {
        "staff": json.dumps(sorted(STAFF)),
        "sbwh": _cut(src, "function _sbWH(prefer){", "\n"),
        "ft": _cut(src, "function _fT(init,ms){", "\n}"),
        "throttle": _cut(src, "function _epkLogErrorThrottled(body){", "\n}"),
        "onerror": _cut(src, "window.onerror=function(msg,src,line,col,err){", "\n};"),
        "onrej": _cut(src, "window.onunhandledrejection=function(e){", "\n};"),
        "vb": _methode(src, "_ViewBoundary"),
        "eb": _methode(src, "EpkErrorBoundary"),
    }
    return _node(HARNESS % teile)


def _alt():
    try:
        r = subprocess.run(["git", "show", BASIS + ":index.html"], capture_output=True,
                           cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))), timeout=120)
    except Exception as e:  # pragma: no cover
        pytest.skip("git nicht verfuegbar: %s" % e)
    if r.returncode != 0:
        pytest.skip("Basis %s nicht im Repo" % BASIS)
    return r.stdout.decode("utf-8").replace("\r\n", "\n")


def _fehler(out):
    """Liste der Stellen (rolle, pfad), die NICHT mit genau einem minimal-POST ankommen."""
    rot = []
    for e in out:
        ok = (len(e["calls"]) == 1 and e["calls"][0]["prefer"] == "return=minimal"
              and e["calls"][0]["status"] == 201
              and e["calls"][0]["url"].endswith("/rest/v1/activity_log"))
        if not ok:
            rot.append((e["rolle"], e["pfad"]))
    return rot


@needs_node
def test_t1_drei_fehlerwege_senden_return_minimal(index_html):
    out = _lauf(index_html)
    assert len(out) == 8, out
    assert _fehler(out) == [], out
    # Monteur kommt jetzt durch (vorher 403), Aktionen je Pfad stimmen
    erwartet = dict(zip(["onerror", "onunhandledrejection", "_ViewBoundary", "EpkErrorBoundary"], AKTIONEN))
    for e in out:
        assert e["calls"][0]["action"] == erwartet[e["pfad"]], e
        assert e["calls"][0]["user_id"] == "u-" + e["rolle"], e


def test_t1_statisch_genau_drei_stellen(index_html):
    """Jeder activity_log-fetch der Fehlerwege traegt minimal; Anzahl wird gezaehlt (genau 3)."""
    zeilen = [z for z in index_html.split("\n") if 'fetch(SUPABASE_URL+"/rest/v1/activity_log"' in z]
    print("activity_log-fetch-Stellen:", len(zeilen))
    assert len(zeilen) == 3, len(zeilen)
    for z in zeilen:
        assert 'headers:_sbWH("return=minimal")' in z, z[:200]
        assert "headers:_sbWH()" not in z, z[:200]


@needs_node
def test_t1_nutzdaten_unveraendert_gegen_basis(index_html):
    neu = _lauf(index_html)
    alt = _lauf(_alt())
    schl = ["rolle", "pfad"]
    feld = ["url", "action", "entity_type", "entity_id", "user_id", "body_keys", "detail_keys"]
    for a, n in zip(alt, neu):
        assert [a[k] for k in schl] == [n[k] for k in schl]
        assert len(a["calls"]) == len(n["calls"]) == 1, (a, n)
        assert {k: a["calls"][0][k] for k in feld} == {k: n["calls"][0][k] for k in feld}, (a, n)


@needs_node
def test_positivkontrolle_basis_ist_rot():
    """4d5c113: alle vier Aktionen ohne minimal; monteur bekommt 403, admin kommt durch."""
    out = _lauf(_alt())
    for e in out:
        assert e["calls"][0]["prefer"] == "return=representation", e
        assert e["calls"][0]["status"] == (201 if e["rolle"] == "admin" else 403), e
    assert sorted(_fehler(out)) == sorted((r, p) for r in ("monteur", "admin")
                                          for p in ("onerror", "onunhandledrejection", "_ViewBoundary", "EpkErrorBoundary"))


@needs_node
def test_positivkontrolle_eine_stelle_ohne_kopfzeile_wird_rot(index_html):
    assert index_html.count(VB_NEU) == 1
    mutiert = index_html.replace(VB_NEU, VB_ALT)
    rot = _fehler(_lauf(mutiert))
    assert sorted(rot) == [("admin", "_ViewBoundary"), ("monteur", "_ViewBoundary")], rot
