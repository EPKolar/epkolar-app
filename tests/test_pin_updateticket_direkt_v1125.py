# -*- coding: utf-8 -*-
"""Pin-Sperre direkt in updateTicket (v3.9.1125) - die ECHTE Funktion aus index.html per node ausgefuehrt.

Regel Sebastian 26.11.2026: ein GESETZTER Pin wird nur von Admin und Projektleiter verschoben. Der
Browser-Test (test_pin_verschieben_rollen_v1125) misst die Ziehgeste; dieser Test misst die letzte
Stelle davor - den Schreibweg updateTicket. Kommt von irgendwoher (Schnellblatt, alter Zustand, kuenftige
Maske) ein Ticket mit neuer Lage, muss updateTicket fuer Monteur und Buero die ALTE Lage behalten:
im Ticket-PUT, im defects-PUT (Typ mangel) und in setPlanData - und genau einmal den Hinweis zeigen.

Faelle:
  monteur / buero aendern x/y, plan_id, page  -> alte Lage ueberall, Hinweis genau einmal (Wortlaut GF 27.11.)
  monteur aendert nur Status / Text           -> kein Hinweis, kein Lagefeld im Body
  admin / projektleiter aendern x/y, plan_id  -> neue Lage geht raus, kein Hinweis

Gegenprobe (Auftrag Sebastian 27.11.): jede ungewollte Aenderung an der Sperre muss diesen Test rot machen.
Gebaut wird nur in einer KOPIE im Speicher, index.html auf der Platte bleibt unberuehrt:
  (a) Sperre ganz entfernt, (b) `&&_pinPosGeaendert(_old,_u)` entfernt (Hinweis schon bei Statuswechsel),
  (c) Rollenpruefung laesst Buero durch.
"""
import io
import json
import re
import sys
from pathlib import Path

import pytest

WURZEL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WURZEL / "tests"))
from conftest import _extract_fn, run_node_snippet  # noqa: E402

HINWEIS = "\U0001f512 Pin verschieben nur Admin/Projektleitung. Bitte dort melden."  # Wortlaut GF 27.11.
LAGE = ("x", "y", "plan_id", "planId", "page")

SPERRE = ('if(_old&&!_pinVerschiebenErlaubt(curUser)&&_pinPosGeaendert(_old,_u)){const _fx={..._u};'
          '["x","y","page","planId","plan_id"].forEach(k=>{if(k in _old)_fx[k]=_old[k];else delete _fx[k];});'
          '_u=_fx;if(window.__toast)window.__toast("\U0001f512 "+_PIN_VERSCHIEBEN_HINWEIS,"warn",3000);}')
ROLLE = 'return r==="admin"||r==="projektleiter";'


@pytest.fixture(scope="module")
def src():
    return io.open(str(WURZEL / "index.html"), encoding="utf-8", newline="").read()


def _stueck(src, a, b):
    i = src.index("const " + a + "=")
    return src[i:src.index("const " + b + "=", i)]


def _teile(src):
    helfer = [_extract_fn(src, n) for n in ("_optionalChain", "_tkFlag", "_tkNurGeaendert", "_tkFotoUrl",
                                            "_tkFotoSrc", "_tkFotoEintrag", "_tkFotosAuslagern",
                                            "_pinVerschiebenErlaubt", "_pinPosGeaendert")]
    assert all(helfer), "Helfer fehlt"
    m = re.search(r"const _tkAusgelagert=[^\n]*", src)
    assert m, "_tkAusgelagert fehlt"
    h = re.search(r"const _PIN_VERSCHIEBEN_HINWEIS=[^;]*;", src)
    assert h, "_PIN_VERSCHIEBEN_HINWEIS fehlt"
    return {"helfer": "\n".join(helfer) + "\n" + m.group(0) + "\n" + h.group(0) + "\n",
            "upd": _stueck(src, "updateTicket", "deleteTicket")}


PRELUDE = r"""
var store={};var localStorage={getItem:k=>(k in store?store[k]:null),setItem:(k,v)=>{store[k]=String(v);}};
var toasts=[];var window={__toast:(m,t,d)=>{toasts.push(m);}};var navigator={onLine:false};
var SB_STORAGE="https://x.supabase.co/storage/v1",SB_BUCKET="epkolar-files";
var PhotoQ={add:a=>Promise.resolve(true),flush:()=>Promise.resolve({ok:0})};
var sq=[];var SQ={push:a=>{sq.push(JSON.parse(JSON.stringify(a)));}};
function _tkThumb(){return Promise.resolve("data:image/jpeg;base64,THUMB");}
function td2(){return "2026-11-27";}function uid(){return "NEU1";}
var _TICKET2MANGEL_ST={offen:"offen",erledigt:"erledigt"},forms={maengel:[]},layers=[],_vpMid="m1",_vpIsField=false,isAdmin=false;
var curUser={role:"monteur"};
var formsOut=null;function setForms(f){formsOut=f(forms);}function _mgVerlaufFeld(){return {};}function _mgVerlaufPut(){}
var sel=null;function setSelTicket(t){sel=t;}
var p={id:"P1",name:"Projekt"};
var BASIS={id:"T1",pid:"P1",planId:"PL1",plan_id:"PL1",page:1,title:"Steckdose",description:"alt",status:"offen",priority:"mittel",
  assignee:"",layer:"l1",gewerk:"l1",x:10,y:20,type:"info",dueDate:"",progress:0,updatedAt:"2026-11-20",status_history:[],
  comments:[],photos:[]};
var planData;function setPlanData(f){planData=f(planData);}
"""

LAUF = r"""
function fall(rolle,typ,aend){
  curUser={role:rolle};var T={...BASIS,type:typ};
  planData={tickets:[T]};forms={maengel:typ==="mangel"?[{id:"T1",x:10,y:20,planId:"PL1",page:1}]:[]};
  sq=[];toasts=[];sel=null;
  updateTicket({...T,...aend});
  var t=planData.tickets[0];
  var put=sq.filter(x=>x.url==="/api/tickets/T1"&&x.method==="PUT").map(x=>x.body);
  var dput=sq.filter(x=>x.url==="/api/defects/T1"&&x.method==="PUT").map(x=>x.body);
  return {rolle,typ,aend,toasts,put,dput,plan:{x:t.x,y:t.y,planId:t.planId,plan_id:t.plan_id,page:t.page},
    sel:sel&&{x:sel.x,y:sel.y,planId:sel.planId,page:sel.page}};
}
var R=[];
var LAGEN={xy:{x:55,y:66},plan:{planId:"PL2",plan_id:"PL2"},page:{page:2}};
["monteur","buero"].forEach(r=>["info","mangel"].forEach(ty=>Object.keys(LAGEN).forEach(k=>R.push({art:"gesperrt",k,...fall(r,ty,{...LAGEN[k],status:"erledigt"})}))));
["info","mangel"].forEach(ty=>{R.push({art:"nurStatus",k:"status",...fall("monteur",ty,{status:"erledigt"})});
                               R.push({art:"nurText",k:"text",...fall("monteur",ty,{description:"neuer Text",title:"Steckdose 2"})});});
["admin","projektleiter"].forEach(r=>["info","mangel"].forEach(ty=>["xy","plan"].forEach(k=>R.push({art:"frei",k,...fall(r,ty,LAGEN[k])}))));
process.stdout.write(JSON.stringify(R));
"""


def _probe(teile, node_exe):
    js = PRELUDE + teile["helfer"] + teile["upd"] + "\n" + LAUF
    return json.loads(run_node_snippet(node_exe, js))


ALT = {"x": 10, "y": 20, "planId": "PL1", "plan_id": "PL1", "page": 1}


def _befunde(faelle):
    b = []
    for f in faelle:
        name = "%s/%s/%s/%s" % (f["art"], f["rolle"], f["typ"], f["k"])
        if f["art"] == "gesperrt":
            if f["toasts"] != [HINWEIS]:
                b.append(name + ": Hinweis %r" % f["toasts"])
            if f["plan"] != ALT:
                b.append(name + ": setPlanData traegt neue Lage %r" % f["plan"])
            if not f["sel"] or f["sel"] != {"x": 10, "y": 20, "planId": "PL1", "page": 1}:
                b.append(name + ": setSelTicket traegt neue Lage %r" % f["sel"])
            if len(f["put"]) != 1:
                b.append(name + ": Ticket-PUT fehlt")
            for body in f["put"] + f["dput"]:
                for k in LAGE:
                    if k in body and body[k] != ALT[k]:
                        b.append(name + ": Body traegt neue Lage %s=%r" % (k, body[k]))
            if any(k in body for body in f["put"] for k in LAGE):
                b.append(name + ": Ticket-PUT traegt Lagefelder")
            if f["put"] and f["put"][0].get("status") != "erledigt":
                b.append(name + ": Status ging verloren")
            if f["typ"] == "mangel" and (len(f["dput"]) != 1 or any(k in f["dput"][0] for k in LAGE)):
                b.append(name + ": defects-PUT %r" % f["dput"])
        elif f["art"] in ("nurStatus", "nurText"):
            if f["toasts"]:
                b.append(name + ": Hinweis ohne Lageaenderung %r" % f["toasts"])
            if len(f["put"]) != 1:
                b.append(name + ": Ticket-PUT fehlt")
            for body in f["put"] + f["dput"]:
                if any(k in body for k in LAGE):
                    b.append(name + ": Body traegt Lagefelder %r" % sorted(body))
            if f["plan"] != ALT:
                b.append(name + ": Lage veraendert %r" % f["plan"])
        else:  # frei
            if f["toasts"]:
                b.append(name + ": Hinweis fuer berechtigte Rolle %r" % f["toasts"])
            soll = dict(ALT)
            soll.update(f["aend"])
            if f["plan"] != soll:
                b.append(name + ": neue Lage nicht im Zustand %r" % f["plan"])
            if f["k"] == "xy":
                if len(f["put"]) != 1 or (f["put"][0].get("x"), f["put"][0].get("y")) != (55, 66):
                    b.append(name + ": Ticket-PUT ohne neue Lage %r" % f["put"])
            if f["typ"] == "mangel":
                d = f["dput"][0] if len(f["dput"]) == 1 else {}
                if (d.get("x"), d.get("y"), d.get("plan_id"), d.get("page")) != (soll["x"], soll["y"], soll["plan_id"], soll["page"]):
                    b.append(name + ": defects-PUT ohne neue Lage %r" % f["dput"])
    return b


def test_faelle_vollstaendig(src, node_exe):
    """Die Probe laeuft wirklich alle Faelle - eine leere Liste waere ein stilles Gruen."""
    r = _probe(_teile(src), node_exe)
    arten = [f["art"] for f in r]
    assert arten.count("gesperrt") == 12 and arten.count("nurStatus") == 2 and arten.count("nurText") == 2 \
        and arten.count("frei") == 8, arten


def test_pin_sperre_in_updateticket(src, node_exe):
    assert _befunde(_probe(_teile(src), node_exe)) == []


@pytest.mark.parametrize("name,teil,alt,neu,erwartet", [
    ("a_sperre_entfernt", "upd", SPERRE, "", "setPlanData traegt neue Lage"),
    ("b_ohne_lagepruefung", "upd", "&&_pinPosGeaendert(_old,_u)){const _fx", "){const _fx",
     "Hinweis ohne Lageaenderung"),
    ("c_buero_darf", "helfer", ROLLE, 'return r==="admin"||r==="projektleiter"||r==="buero";', "gesperrt/buero/"),
])
def test_gegenprobe(src, node_exe, name, teil, alt, neu, erwartet):
    teile = _teile(src)
    assert teile[teil].count(alt) == 1, "Anker fehlt: " + alt
    kaputt = dict(teile)
    kaputt[teil] = teile[teil].replace(alt, neu, 1)
    try:
        befunde = _befunde(_probe(kaputt, node_exe))
    except Exception as ex:  # zurueckgebaut darf die Probe auch abstuerzen - das ist ebenfalls ein Anschlag
        befunde = [str(ex)[:200]]
    assert befunde, "Riegel blind fuer " + name
    assert any(erwartet in x for x in befunde), (name, befunde[:5])
