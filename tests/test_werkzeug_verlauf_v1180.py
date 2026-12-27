# -*- coding: utf-8 -*-
"""v3.9.1180 Punkt 1 (GF 26.12.2026, Werkzeug wie Hilti ON!Track): Verlauf je Geraet.

Jede Ausgabe und Rueckgabe - Buero (Ein/Aus + QR-Scan), Sammelausgabe, Monteur-Selbstausleihe
online und offline - haengt genau EINE Zeile an wz_verlauf an. Die id entsteht am Geraet, die
Zeile geht ueber die Warteschlange und wird mit ON CONFLICT DO NOTHING eingefuegt: eine nach
verlorener Antwort wiederholte Sendung erzeugt kein Doppel.

Abschlussbedingung (Auftrag): nach drei Ausgaben/Rueckgaben stehen alle in richtiger Reihenfolge
da, auch offline, Sammelausgabe und Selbstausleihe, nichts doppelt; Eintraege sind nicht
bearbeitbar. Dazu: solange die Tabelle fehlt (Satz W1 nicht eingespielt), verstopft nichts die
Warteschlange und die Werkzeug-PUTs bleiben unveraendert.

Gemessen wird der ECHTE Code (Zeilen der WerkzeugView + Helferblock), nur die DB ist eine
Attrappe mit PostgREST-Antworten (tests/_wz1180.py).
"""
import pytest

from _hilfen import funktion, nur_code
from _wz1180 import DB_ATTRAPPE, grund, helfer_block, node_json, schnitt, zeile

CHECKOUT_VL = '_wzVlBuchen(w||{id:id},"ausgabe","buero",{person:monteurId,projekt:projektId||"",standort:"Baustelle"});'
INSERT_ECHT = 'await _sbInsertIfAbsent("wz_verlauf",z);'


def _ansicht(ix):
    sammel_a = "            const sel=document.getElementById('_bulkMonteurSel');"
    sammel = schnitt(ix, sammel_a, "_clearSelection();")
    return "\n".join([
        zeile(ix, "  const _wzVlBuchen=(w,art,quelle,ziel)=>"),
        zeile(ix, "  const checkout=(id,monteurId,projektId)=>"),
        zeile(ix, "  const checkin=id=>"),
        schnitt(ix, "  const _wzAusleiheLaeuft=", zeile(ix, "  const wzSelfIn=(id)=>")),
        zeile(ix, "  const scanCheckout=(wzId,monteurId)=>"),
        zeile(ix, "  const scanCheckin=(wzId)=>"),
        "async function sammel(wahl){var document={getElementById:function(){return {value:wahl};}};\n"
        + sammel + "}catch(e){throw e;}}",
    ])


STUBS = r"""
var _react={useRef:{call:function(t,v){return {current:v};}}};
var curUser={id:"u_buero",role:"buero",monteurId:"",name:"Buero"};var _myMid="";
var monteure=[{id:"M1",n:"Max"},{id:"M2",n:"Eva"}];
var werkzeuge=[];var _wzRef={current:werkzeuge};
// wie React: setWerkzeuge wirkt erst beim naechsten Rendern - im laufenden Handler bleibt werkzeuge der alte Stand
var NEXT=null;function setWerkzeuge(fn){NEXT=fn(NEXT||werkzeuge);}
function rendern(){if(NEXT){werkzeuge=NEXT;_wzRef.current=werkzeuge;NEXT=null;}}
var VL=[];function setWzVl(fn){VL=fn(VL);}
var SQ={l:[],push:function(x){this.l.push(JSON.parse(JSON.stringify(x)));}};
var CANDO=true;function canDo(){return CANDO;}var isAdmin=true;
var pushNotif=function(){};function setScannedWz(){}function setScanMsg(){}
var selectedIds=[];function _clearSelection(){selectedIds=[];}
var online=true;function _netzOnline(){return online;}function _netzFehlerTransient(){return false;}
async function _wzAusleiheBedingt(id,patch,wer){var r=DB.werkzeuge[id];if(r.status!=="verfuegbar")return r.zugewiesen===wer?{ergebnis:"meins",zeile:r}:{ergebnis:"vergeben",zeile:r};Object.assign(r,patch);return {ergebnis:"ok",zeile:r};}
function _wzAusleiheText(){return "Konflikt";}
function warte(){return new Promise(function(r){setTimeout(function(){rendern();r();},5);});}
var GESENDET=[];
// PostgREST-PATCH mit Filter (fuer _wzUebernahmeBedingt): nur Zeilen, auf die ALLE eq-Filter passen; Spalte fehlt = 400/42703
_wzPatchWo=async function(filter,data){CALLS.push(["patch","werkzeuge",filter]);if(NETZ)throw new Error(NETZ);var f={};String(filter).split("&").forEach(function(p){var m=/^([a-z_]+)=eq\.(.*)$/.exec(p);if(m)f[m[1]]=decodeURIComponent(m[2]);});
  var r=DB.werkzeuge[f.id];if(r&&!("uebernahme_offen" in r))throw new Error('HTTP400 {"code":"42703","message":"column werkzeuge.uebernahme_offen does not exist"}');
  if(!r||Object.keys(f).some(function(k){return String(r[k])!==f[k];}))return [];Object.assign(r,data);return [JSON.parse(JSON.stringify(r))];};
async function drain(){rendern();var items=SQ.l;SQ.l=[];for(var i=0;i<items.length;i++){var it=items[i];GESENDET.push(it);
  if(it.url==="/api/wz-verlauf"&&it.method==="POST"){await _wzVerlaufSenden(it.body);continue;}
  var m=/^\/api\/werkzeuge\/(.+)$/.exec(it.url);
  if(m&&it.method==="PUT"){var b=Object.assign({},it.body);if(b._nurWennZugewiesen){it.r=await _wzUebernahmeBedingt(m[1],it.body);continue;}if(b._nurWennVerfuegbar){var wer=b._nurWennVerfuegbar;delete b._nurWennVerfuegbar;await _wzAusleiheBedingt(m[1],b,wer);}else Object.assign(DB.werkzeuge[m[1]],b);continue;}
  throw new Error("unerwartet "+it.method+" "+it.url);}}
async function nochmal(){var alle=GESENDET.slice();for(var i=0;i<alle.length;i++){var it=alle[i];if(it.url==="/api/wz-verlauf")await _wzVerlaufSenden(it.body);}}
function neu(id,extra){rendern();var w=Object.assign({id:id,name:"Geraet "+id,status:"verfuegbar",zugewiesen:"",projekt:"",standort:"Lager"},extra||{});DB.werkzeuge[id]=JSON.parse(JSON.stringify(w));werkzeuge=werkzeuge.concat([w]);_wzRef.current=werkzeuge;}
function als(rolle,mid){curUser={id:"u_"+(mid||rolle),role:rolle,monteurId:mid||"",name:rolle};_myMid=mid||"";CANDO=(rolle!=="monteur");}
function zeilen(wid){return _wzVerlaufFuer(DB.wz_verlauf,wid).map(function(r){return [r.art,r.person,r.quelle];});}
"""

ABLAUF = r"""
(async function(){
var out={};
neu("W1");neu("W2");neu("W3");neu("W4",{});neu("W5");
DB.werkzeuge.W4.status="ausgegeben";DB.werkzeuge.W4.zugewiesen="M1";
// 1) Buero gibt aus (Ein/Aus), 2) nimmt zurueck
als("buero");checkout("W1","M1","P1");await drain();
checkin("W1");await drain();
// 3) Monteur Eva leiht OFFLINE selbst aus, 4) gibt selbst zurueck
als("monteur","M2");online=false;wzSelfOut("W1");await warte();
out.offlineQueue=SQ.l.map(function(x){return x.url+(x.body&&x.body._nurWennBei?"|bei:"+x.body._nurWennBei:"");});
online=true;await drain();
wzSelfIn("W1");await drain();
// 5) Selbstausleihe ONLINE (W5) und QR-Scan im Buero (W2)
wzSelfOut("W5");await warte();await drain();
als("buero");scanCheckout("W2","M1");await drain();scanCheckin("W2");await drain();
// 6) Sammelausgabe W2+W3 an Eva, dann Sammel-Ruecknahme ins Lager
selectedIds=["W2","W3"];await sammel("M2");await drain();
selectedIds=["W2","W3"];await sammel("");await drain();
// 7) Konflikt: W4 ist am Server laengst bei Max, Eva sieht es offline noch als verfuegbar
als("monteur","M2");online=false;wzSelfOut("W4");await warte();online=true;await drain();
// 8) verlorene Antworten: alles noch einmal senden
var vorher=DB.wz_verlauf.length;await nochmal();
out.W1=zeilen("W1");out.W2=zeilen("W2");out.W3=zeilen("W3");out.W4=zeilen("W4");out.W5=zeilen("W5");
out.anzahlVorher=vorher;out.anzahlNachher=DB.wz_verlauf.length;
out.ids=DB.wz_verlauf.map(function(r){return r.id;});
out.lokalW1=_wzVerlaufFuer(VL,"W1").map(function(r){return r.art;});
out.felder=Object.keys(DB.wz_verlauf[0]).sort();
out.nullFelder=DB.wz_verlauf.filter(function(r){return Object.keys(r).some(function(k){return r[k]===null||r[k]===undefined;});}).length;
out.w4db=DB.werkzeuge.W4.zugewiesen;
out.putBodies=GESENDET.filter(function(x){return x.url.indexOf("/api/werkzeuge/")===0;}).map(function(x){return Object.keys(x.body).sort().join(",");});
console.log(JSON.stringify(out));
})().catch(function(e){console.error(e&&e.stack||e);process.exit(1);});
"""


def _programm(ix, ansicht=None, helfer=None):
    return (grund(ix) + DB_ATTRAPPE + (helfer if helfer is not None else helfer_block(ix)) + "\n" + STUBS
            + (ansicht if ansicht is not None else _ansicht(ix)) + "\n" + ABLAUF)


def test_verlauf_reihenfolge_ohne_doppel_alle_wege(index_html, node_exe, tmp_path):
    r = node_json(node_exe, tmp_path, _programm(index_html), "vl.js")
    assert r["W1"] == [["ausgabe", "M1", "buero"], ["rueckgabe", "M1", "buero"],
                       ["ausgabe", "M2", "selbst"], ["rueckgabe", "M2", "selbst"]], r["W1"]
    assert r["W5"] == [["ausgabe", "M2", "selbst"]], r["W5"]
    assert r["W2"] == [["ausgabe", "M1", "buero"], ["rueckgabe", "M1", "buero"],
                       ["ausgabe", "M2", "sammel"], ["rueckgabe", "M2", "sammel"]], r["W2"]
    assert r["W3"] == [["ausgabe", "M2", "sammel"], ["rueckgabe", "M2", "sammel"]], r["W3"]
    # offline: der Verlauf steht HINTER dem werkzeuge-PUT und traegt die Marke
    assert r["offlineQueue"] == ["/api/werkzeuge/W1", "/api/wz-verlauf|bei:M2"], r["offlineQueue"]
    # Konflikt: Server-Stand bleibt, kein falscher Ausgabe-Eintrag fuer Eva
    assert r["W4"] == [] and r["w4db"] == "M1", (r["W4"], r["w4db"])
    # nochmal gesendet = keine Doppel
    assert r["anzahlVorher"] == r["anzahlNachher"] == 11, r  # W1 4 + W5 1 + W2 4 + W3 2
    assert len(set(r["ids"])) == len(r["ids"])
    # lokal sofort sichtbar, in derselben Reihenfolge
    assert r["lokalW1"] == ["ausgabe", "rueckgabe", "ausgabe", "rueckgabe"], r["lokalW1"]
    # Zeilenform = Tabelle aus Satz W1, keine null in not-null-Spalten
    assert r["felder"] == sorted(["id", "werkzeug_id", "art", "person", "projekt", "standort",
                                  "zeitpunkt", "gebucht_von", "quelle"]), r["felder"]
    assert r["nullFelder"] == 0
    # die Werkzeug-PUTs tragen keine neuen Felder (Punkt 1 aendert werkzeuge nicht)
    erlaubt = {"status", "zugewiesen", "projekt", "standort", "updated_at", "_nurWennVerfuegbar"}
    for k in r["putBodies"]:
        assert set(k.split(",")) <= erlaubt, k


def test_umkehrprobe_ohne_buchung_fehlt_die_ausgabe(index_html, node_exe, tmp_path):
    ansicht = _ansicht(index_html)
    assert CHECKOUT_VL in ansicht
    r = node_json(node_exe, tmp_path, _programm(index_html, ansicht=ansicht.replace(CHECKOUT_VL, "", 1)), "vl_koeder.js")
    assert r["W1"][0] != ["ausgabe", "M1", "buero"], "Koeder blieb unbemerkt"


def test_umkehrprobe_ohne_idempotenz_doppelt(index_html, node_exe, tmp_path):
    h = helfer_block(index_html)
    assert h.count(INSERT_ECHT) == 1
    r = node_json(node_exe, tmp_path, _programm(index_html, helfer=h.replace(INSERT_ECHT, "DB.wz_verlauf.push(z);", 1)), "vl_doppel.js")
    assert r["anzahlNachher"] > r["anzahlVorher"], "ohne ON CONFLICT DO NOTHING muesste die Wiederholung doppeln"


FEHLT_ABLAUF = r"""
(async function(){
var out={};FEHLT.wz_verlauf=true;neu("W1");
als("buero");checkout("W1","M1","");out.q1=SQ.l.map(function(x){return x.url;});
var fehler=null;try{await drain();}catch(e){fehler=String(e&&e.message||e);}
out.fehler=fehler;out.db=_WZ_DB.verlauf;out.w1=DB.werkzeuge.W1.zugewiesen;
checkin("W1");out.q2=SQ.l.map(function(x){return x.url;});await drain();
out.gelesen=await _wzVerlaufLaden("werkzeug_id=eq.W1");
var r1=await _wzVerlaufSenden({id:"x1",werkzeug_id:"W1",art:"ausgabe"});out.direkt=r1;
console.log(JSON.stringify(out));
})().catch(function(e){console.error(e&&e.stack||e);process.exit(1);});
"""


def test_tabelle_fehlt_nichts_verstopft(index_html, node_exe, tmp_path):
    prog = grund(index_html) + DB_ATTRAPPE + helfer_block(index_html) + "\n" + STUBS + _ansicht(index_html) + "\n" + FEHLT_ABLAUF
    r = node_json(node_exe, tmp_path, prog, "vl_fehlt.js")
    assert r["q1"] == ["/api/werkzeuge/W1", "/api/wz-verlauf"], r["q1"]
    assert r["fehler"] is None, "fehlende Tabelle darf den Abgleich nicht abbrechen: %s" % r["fehler"]
    assert r["db"] is False and r["w1"] == "M1", r
    assert r["q2"] == ["/api/werkzeuge/W1"], "nach erkannter Luecke keine Verlaufs-Eintraege mehr einreihen: %r" % r["q2"]
    assert r["gelesen"] == {"status": "fehlt", "rows": []}
    assert r["direkt"]["skipped"] == "wz_verlauf_fehlt"


VORUEBERGEHEND = r"""
(async function(){
var out={};NETZ="HTTP503 Service Unavailable";
try{await _wzVerlaufSenden({id:"a",werkzeug_id:"W1",art:"ausgabe"});out.r="kein Fehler";}catch(e){out.r=String(e.message);}
NETZ='HTTP400 {"code":"23514","message":"new row violates check constraint"}';
try{await _wzVerlaufSenden({id:"b",werkzeug_id:"W1",art:"ausgabe"});out.r2="kein Fehler";}catch(e){out.r2=String(e.message);}
NETZ=null;out.db=_WZ_DB.verlauf;
out.ungueltig=await _wzVerlaufSenden({id:"c",werkzeug_id:"W1",art:"umbau"});
console.log(JSON.stringify(out));
})();
"""


def test_voruebergehend_bleibt_in_der_warteschlange(index_html, node_exe, tmp_path):
    prog = grund(index_html) + DB_ATTRAPPE + helfer_block(index_html) + "\n" + VORUEBERGEHEND
    r = node_json(node_exe, tmp_path, prog, "vl_netz.js")
    assert r["r"].startswith("HTTP503"), r  # wird weitergereicht -> doSync behaelt den Eintrag
    assert r["r2"].startswith("HTTP400"), r  # dauerhafter Fehler: normaler 5er-Zaehler, KEIN stilles Verwerfen
    assert r["db"] is None, "ein Netzfehler ist kein Beleg fuer eine fehlende Tabelle"
    assert r["ungueltig"]["skipped"] == "wz_verlauf_ungueltig"


def test_uebersetzer_kennt_den_weg(index_html):
    t = funktion(index_html, "_translateAndExec")
    assert 'if(resource==="wz-verlauf"&&method==="POST")return _wzVerlaufSenden(body);' in t


def test_kein_bearbeiten_kein_loeschen(index_html):
    code = nur_code(index_html)
    for verboten in ('"/api/wz-verlauf/"', '_sbPatch("wz_verlauf"', '_sbDelete("wz_verlauf"', '_sbUpsert("wz_verlauf"'):
        assert verboten not in code, verboten
    box = zeile(index_html, "  const _wzVerlaufBox=(wzId)=>")
    box = schnitt(index_html, box, "  );};")
    for ui in ("onClick", "'input'", "'button'", "onChange", "contentEditable"):
        assert ui not in box, "Verlauf ist reine Anzeige, gefunden: " + ui
    # Anzeige ueberall dort, wo ein Geraet im Detail steht: Scan-Karte, Serviceheft, Formular
    assert index_html.count("_wzVerlaufBox(") == 3  # Scan-Karte, Serviceheft, Formular


@pytest.mark.parametrize("rolle", ["lager_display", "stempel_terminal"])
def test_kiosk_bucht_nicht(index_html, node_exe, tmp_path, rolle):
    prog = (grund(index_html) + DB_ATTRAPPE + helfer_block(index_html) + "\n" + STUBS + _ansicht(index_html)
            + '\nneu("W1");curUser={id:"k",role:"%s"};var z=_wzVlBuchen(werkzeuge[0],"ausgabe","buero",{person:"M1"});'
              'console.log(JSON.stringify({z:z,n:SQ.l.length}));' % rolle)
    r = node_json(node_exe, tmp_path, prog, "vl_kiosk.js")
    assert r == {"z": None, "n": 0}
