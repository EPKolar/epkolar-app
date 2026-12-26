# -*- coding: utf-8 -*-
"""v3.9.1180 Punkt 4 (GF 26.12.2026): Bestandspruefung mit Scan.

Ort waehlen (Lager / Baustelle / Person), scannen oder Nummer tippen, Ergebnis gefunden /
unerwartet / fehlt, unterbrechen und fortsetzen, Ergebnis mit Datum gespeichert. Die Pruefung
aendert NIE status oder zugewiesen. Fehlt die Tabelle wz_bestandspruefung, verwirft die
Warteschlange den Eintrag (kein Festfahren), die Pruefung laeuft auf dem Geraet weiter.

Ausgefuehrt wird der echte Helferblock und der echte Handlerblock der WerkzeugView
(@WZBP-HANDLER-START ... ENDE); nur React-State und Datenbank sind Attrappen.
"""
from _hilfen import nur_code
from _wz1180 import DB_ATTRAPPE, grund, helfer_block, node_json, schnitt

HANDLER_A = "  /* @WZBP-HANDLER-START */"
HANDLER_E = "  /* @WZBP-HANDLER-ENDE */"

STUBS = r"""
var curUser={id:"u_buero",role:"buero",monteurId:"",name:"Buero"};
var werkzeuge=[
 {id:"W1",name:"Bohrhammer",inventarnr:"EK-E001",status:"verfuegbar",zugewiesen:"",projekt:"",standort:"Lager"},
 {id:"W2",name:"Akkuschrauber",inventarnr:"EK-E002",status:"verfuegbar",zugewiesen:"",projekt:"",standort:"Lager"},
 {id:"W3",name:"Laser",inventarnr:"EK-E003",barcode:"QR-W3",status:"ausgegeben",zugewiesen:"M1",projekt:"P1",standort:"Baustelle"},
 {id:"W4",name:"Messgeraet",inventarnr:"EK-E004",seriennr:"SN-44",status:"ausgegeben",zugewiesen:"M2",projekt:"P1",standort:"Baustelle"},
 {id:"W5",name:"Alt",inventarnr:"EK-E005",status:"stillgelegt",zugewiesen:"",projekt:"",standort:"Lager"},
 {id:"W6",name:"Weg",inventarnr:"EK-E006",status:"verloren",zugewiesen:"M1",projekt:"P1",standort:""}];
var VORHER=JSON.stringify(werkzeuge);
var SQ={l:[],push:function(x){this.l.push(JSON.parse(JSON.stringify(x)));}};
var bp=null,bpListe={},bpFertig=[],bpMsg="",bpZeige="",bpArt="lager",bpOrt="";
function setBp(v){bp=v;}function setBpMsg(v){bpMsg=v;}function setBpZeige(v){bpZeige=v;}
function setBpListe(f){bpListe=typeof f==="function"?f(bpListe):f;}function setBpFertig(f){bpFertig=typeof f==="function"?f(bpFertig):f;}
var _bpRef={current:null},_bpLetzt={current:{code:"",t:0}},_bpTimer={current:null},_bpScanRef={current:null};
var STOPS=0;function stopScan(){STOPS++;}
var TIMER=[];var setTimeout=function(f){TIMER.push(f);return TIMER.length;};var clearTimeout=function(i){TIMER[i-1]=null;};
function zeitAblauf(){var t=TIMER;TIMER=[];t.forEach(function(f){if(f)f();});}
var GESENDET=[];
async function drain(){var it=SQ.l;SQ.l=[];for(var i=0;i<it.length;i++){var x=it[i];GESENDET.push(x);
  var m=/^\/api\/wz-bestandspruefung\/(.+)$/.exec(x.url);if(!m||x.method!=="PUT")throw new Error("unerwartet "+x.method+" "+x.url);
  x.r=await _wzBpSenden(decodeURIComponent(m[1]),x.body);}}
"""

ABLAUF = r"""
(async function(){
var out={};
out.soll={lager:_wzBpSoll(werkzeuge,"lager",""),bau:_wzBpSoll(werkzeuge,"baustelle","P1"),person:_wzBpSoll(werkzeuge,"person","M1"),leer:_wzBpSoll(werkzeuge,"person","")};
out.code=["EK-E001","ek-e001"," QR-W3 ","SN-44","W2","E001","E00","xyz","https://x/?wz=EK-E004"].map(function(c){var w=_wzCodeZuWerkzeug(werkzeuge,c);return w?w.id:null;});
// Lager pruefen
_bpStarten();var id=bp.id;out.start=SQ.l.length;
_bpScan("EK-E001");_bpScan("EK-E001");_bpScan("QR-W3");_bpScan("E00");out.msgMehrdeutig=bpMsg;_bpScan("xyz");
out.nachScans=bp.gescannt.slice();out.timer=TIMER.filter(Boolean).length;
zeitAblauf();out.nachTimer=SQ.l.length;
// unterbrechen
_bpPause();out.pauseBp=bp;out.offen=Object.keys(bpListe);out.pauseQueue=SQ.l.length;
await drain();out.dbOffen=DB.wz_bestandspruefung[id]&&[DB.wz_bestandspruefung[id].abgeschlossen_am,DB.wz_bestandspruefung[id].gescannt];
// fortsetzen (z.B. am naechsten Morgen), weiter scannen, ein Geraet wieder herausnehmen
_bpFortsetzen(bpListe[id]);out.fortgesetzt=bp&&bp.id===id&&bp.gescannt.slice();
_bpScan("EK-E005");_bpScan("SN-44");_bpEntfernen("W4");
_bpAbschliessen();out.ergebnis=bpFertig[0].ergebnis;out.fertigDatum=!!bpFertig[0].abgeschlossen_am;out.offenDanach=Object.keys(bpListe);out.zeige=bpZeige===id;
await drain();var z=DB.wz_bestandspruefung[id];out.db=[!!z.abgeschlossen_am,z.ort_art,z.ort_ref,z.gescannt,z.ergebnis];
// ein spaeter noch einmal gesendeter Zwischenstand der abgeschlossenen Pruefung (verlorene Antwort) darf nicht festfahren
var nach=null;try{nach=await _wzBpSenden(id,Object.assign({},GESENDET[0].body));}catch(e){nach="WURF "+e.message;}out.nachAbschluss=nach;
out.dbUnveraendert=!!DB.wz_bestandspruefung[id].abgeschlossen_am&&DB.wz_bestandspruefung[id].gescannt.length===3;
// Netzfehler -> Wiederholen (werfen), nicht verwerfen
NETZ="HTTP503 down";var w2=null;try{await _wzBpSenden("x1",{ort_art:"lager",gescannt:[]});}catch(e){w2="wirft";}out.netz=w2;NETZ=null;
// Baustelle + Person
bpArt="baustelle";bpOrt="";_bpStarten();out.ohneOrt=bp;bpOrt="P1";_bpStarten();_bpScan("EK-E004");_bpAbschliessen();out.bau=bpFertig[0].ergebnis;
bpArt="person";bpOrt="M1";_bpStarten();_bpScan("EK-E003");_bpScan("EK-E001");_bpAbschliessen();out.person=bpFertig[0].ergebnis;
await drain();
// Tabelle fehlt: verwerfen, Merker aus, danach wird nichts mehr eingereiht; Laden meldet "fehlt"
FEHLT.wz_bestandspruefung=true;_WZ_DB.bp=null;bpArt="lager";_bpStarten();var r0=SQ.l.length;await drain();out.fehltR=GESENDET[GESENDET.length-1].r;out.fehltMerker=_WZ_DB.bp;
_bpScan("EK-E002");zeitAblauf();_bpAbschliessen();out.fehltQueue=SQ.l.length;out.fehltErgebnis=bpFertig[0].ergebnis;out.r0=r0;
out.laden=(await _wzBpLaden("abgeschlossen_am=is.null")).status;
out.werkzeugeGleich=JSON.stringify(werkzeuge)===VORHER;
out.alleUrls=GESENDET.map(function(x){return x.url.split("/").slice(0,3).join("/");}).filter(function(v,i,a){return a.indexOf(v)===i;});
console.log(JSON.stringify(out));
})().catch(function(e){console.error(e&&e.stack||e);process.exit(1);});
"""


def _prog(ix, helfer=None):
    return (grund(ix) + DB_ATTRAPPE + (helfer if helfer is not None else helfer_block(ix)) + "\n" + STUBS
            + schnitt(ix, HANDLER_A, HANDLER_E) + "\n" + ABLAUF)


def test_pruefung_ablauf(index_html, node_exe, tmp_path):
    r = node_json(node_exe, tmp_path, _prog(index_html), "bp.js")
    assert r["soll"] == {"lager": ["W1", "W2"], "bau": ["W3", "W4"], "person": ["W3"], "leer": []}, r["soll"]
    assert r["code"] == ["W1", "W1", "W3", "W4", "W2", "W1", None, None, "W4"], r["code"]
    assert r["start"] == 1, "Start wird sofort gemerkt (Fortsetzen auf anderem Geraet)"
    assert r["nachScans"] == ["W1", "W3"], "doppelt gescannt, mehrdeutig oder unbekannt darf nicht zaehlen"
    assert "mehrere" in r["msgMehrdeutig"]
    assert r["timer"] == 1 and r["nachTimer"] == 2, "Zwischenstand gebuendelt nach dem letzten Scan"
    assert r["pauseBp"] is None and r["offen"] and r["pauseQueue"] == 3
    assert r["dbOffen"] == [None, ["W1", "W3"]], r["dbOffen"]
    assert r["fortgesetzt"] == ["W1", "W3"]
    assert r["ergebnis"] == {"gefunden": ["W1"], "unerwartet": ["W3", "W5"], "fehlt": ["W2"]}, r["ergebnis"]
    assert r["fertigDatum"] and r["offenDanach"] == [] and r["zeige"]
    assert r["db"] == [True, "lager", "", ["W1", "W3", "W5"], {"gefunden": ["W1"], "unerwartet": ["W3", "W5"], "fehlt": ["W2"]}], r["db"]
    assert r["nachAbschluss"] == {"ok": 1, "skipped": "wz_bestandspruefung_abgeschlossen"}, r["nachAbschluss"]
    assert r["dbUnveraendert"]
    assert r["netz"] == "wirft", "Netzfehler muss wiederholt werden"
    assert r["ohneOrt"] is None, "Baustelle/Person ohne Auswahl startet nicht"
    assert r["bau"] == {"gefunden": ["W4"], "unerwartet": [], "fehlt": ["W3"]}, r["bau"]
    assert r["person"] == {"gefunden": ["W3"], "unerwartet": ["W1"], "fehlt": []}, r["person"]


def test_tabelle_fehlt_faehrt_nicht_fest(index_html, node_exe, tmp_path):
    r = node_json(node_exe, tmp_path, _prog(index_html), "bp_fehlt.js")
    assert r["fehltR"] == {"ok": 1, "skipped": "wz_bestandspruefung_fehlt"}, r["fehltR"]
    assert r["fehltMerker"] is False
    assert r["fehltQueue"] == 0, "nach erkannter fehlender Tabelle wird nichts mehr eingereiht"
    assert r["fehltErgebnis"] == {"gefunden": ["W2"], "unerwartet": [], "fehlt": ["W1"]}, "Pruefung laeuft lokal weiter"
    assert r["laden"] == "fehlt"


def test_pruefung_aendert_nie_status_oder_zuweisung(index_html, node_exe, tmp_path):
    r = node_json(node_exe, tmp_path, _prog(index_html), "bp_rein.js")
    assert r["werkzeugeGleich"]
    assert r["alleUrls"] == ["/api/wz-bestandspruefung"], r["alleUrls"]
    h = schnitt(index_html, HANDLER_A, HANDLER_E)
    assert "setWerkzeuge" not in h and "/api/werkzeuge" not in h
    assert "werkzeuge" not in helfer_block(index_html).split("function _wzBpSenden")[1].split("async function _wzBpLaden")[0]


def test_koeder_abgeschlossen_ohne_nachlesen_wuerde_wiederholen(index_html, node_exe, tmp_path):
    h = helfer_block(index_html)
    alt = 'if(Array.isArray(ist)&&ist[0]&&ist[0].abgeschlossen_am)return {ok:1,skipped:"wz_bestandspruefung_abgeschlossen"};'
    assert h.count(alt) == 1
    r = node_json(node_exe, tmp_path, _prog(index_html, h.replace(alt, "", 1)), "bp_koeder1.js")
    assert str(r["nachAbschluss"]).startswith("WURF"), "Koeder blieb unbemerkt"


def test_koeder_mehrdeutiger_code_wuerde_raten(index_html, node_exe, tmp_path):
    h = helfer_block(index_html)
    alt = "return t.length===1?t[0]:null;"
    assert h.count(alt) == 1
    p = _prog(index_html, h.replace(alt, "return t.length>=1?t[0]:null;", 1))
    try:
        r = node_json(node_exe, tmp_path, p, "bp_koeder2.js")
    except AssertionError:
        return
    assert r["code"][6] is not None or r["nachScans"] != ["W1", "W3"], "Koeder blieb unbemerkt"


def test_verdrahtung(index_html):
    code = nur_code(index_html)
    assert 'if(resource==="wz-bestandspruefung"&&idOrSub&&method==="PUT")return _wzBpSenden(idOrSub,body);' in code
    assert 'if(_bpAktiv.current){if(_bpScanRef.current)_bpScanRef.current(code);return;}' in code
    assert '{id:"bestand",ik:"checkliste",l:"Bestandsprüfung",k:"Prüfen"}' in code
    assert code.count('sub==="bestand"&&_wzBestandAnsicht()') == 1
    # Kamera: Stream wird angehaengt, sobald der Video-Knoten gerendert ist (vorher war videoRef beim Start leer)
    assert "if(scanning&&v&&streamRef.current&&v.srcObject!==streamRef.current){v.srcObject=streamRef.current;" in code
    ansicht = schnitt(index_html, "  const _wzBestandAnsicht=()=>", "    );};")
    for s in ('"Prüfung starten"', '"Prüfung abschließen"', '"Später fortsetzen"', '"Fortsetzen"', '"Inventar-Nummer eintippen"', '"Erfassen"'):
        assert s in ansicht, s
    assert "fontSize:11" not in ansicht and "fontSize:10" not in ansicht
