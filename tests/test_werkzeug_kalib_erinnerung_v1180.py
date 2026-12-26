# -*- coding: utf-8 -*-
"""v3.9.1180 Punkt 2 (Entscheid GF 26.12.2026): Erinnerung vor der Kalibrierung.

- erster Hinweis 30 Tage vor naechste_kalib, zweiter am Faelligkeitstag
- Empfaenger Admin, Projektleiter, Buero (WZ_KALIB_CFG - eine Stelle)
- Frist je Geraet (werkzeuge.kalib_frist_monate), Vorgabe 12 Monate; "Als kalibriert markieren"
  nimmt sie statt fest 6 Monate
- der alte Tagescheck lief beim Anmelden, solange werkzeuge noch [] war, und merkte sich den Tag
  trotzdem als erledigt -> still kein Hinweis. Jetzt: Pruefung, wenn die Liste da ist.
- Selbstausleihe eines faelligen Geraets: Rueckfrage an den Monteur.

Abschlussbedingung: ein Geraet im Vorlauf loest genau EINEN Hinweis aus (je Stufe, gemerkt je
Geraet+Datum+Stufe), eines ausserhalb keinen; leeres Datum und 0000-00-00 nichts.
"""
import pytest

from _hilfen import nur_code
from _wz1180 import grund, helfer_block, node_json, schnitt, zeile

HEUTE = "2026-12-26"


def _effekt(ix):
    a = "    /* v3.9.1180 Punkt 2: Kalibrier-Erinnerung (WZ_KALIB_CFG)."
    return schnitt(ix, a, "  },[curUser,werkzeuge]);")[:-len("  },[curUser,werkzeuge]);")]


def _sbstubs():
    return ("async function _sbGet(){return [];}async function _sbGetOrder(){return [];}"
            "async function _sbInsertIfAbsent(){return {ok:1};}async function _sbUpsert(){return {ok:1};}\n")


def _prog(ix, rumpf, heute=HEUTE, effekt=None, helfer=None):
    return (grund(ix, heute).replace("const td2=()=>", "var HEUTE=%r;const td2=()=>HEUTE;//" % heute, 1)
            + _sbstubs() + (helfer if helfer is not None else helfer_block(ix)) + "\n"
            + "var LS={};var localStorage={getItem:function(k){return LS.hasOwnProperty(k)?LS[k]:null;},setItem:function(k,v){LS[k]=String(v);}};\n"
            + "var N=[];function pushNotif(t,ti,b,ziel,key){N.push({t:t,ti:ti,b:b,ziel:ziel,key:key});}\n"
            + "var curUser=null,werkzeuge=[];\nfunction lauf(){(function(){\n" + (effekt if effekt is not None else _effekt(ix)) + "\n})();}\n"
            + rumpf)


GERAETE = r"""
var G=[
 {id:"A",name:"Fluke 1664",status:"verfuegbar",naechsteKalib:"2027-01-25"},   // 30 Tage -> Vorlauf
 {id:"B",name:"Laser",status:"ausgegeben",naechsteKalib:"2027-01-26"},        // 31 Tage -> nichts
 {id:"C",name:"Isomessung",status:"verfuegbar",naechsteKalib:"2026-12-26"},   // heute -> faellig
 {id:"D",name:"Zange",status:"verfuegbar",naechsteKalib:""},
 {id:"E",name:"Alt",status:"verfuegbar",naechsteKalib:"0000-00-00"},
 {id:"F",name:"Weg",status:"stillgelegt",naechsteKalib:"2026-12-01"},
 {id:"H",name:"Drehfeld",status:"reparatur",naechsteKalib:"2026-11-30"}       // ueberfaellig -> faellig
];
"""


def test_stufen_und_datumsregeln(index_html, node_exe, tmp_path):
    prog = _prog(index_html, GERAETE + r"""
var out={};G.forEach(function(w){out[w.id]=_wzKalibStufe(w,HEUTE);});
out.cfg=WZ_KALIB_CFG;out.rollen=["admin","projektleiter","buero","monteur","obermonteur","lager_display"].map(_wzKalibEmpfaenger);
console.log(JSON.stringify(out));""")
    r = node_json(node_exe, tmp_path, prog, "k_stufe.js")
    assert r["A"] == "vorlauf" and r["B"] == "" and r["C"] == "faellig" and r["H"] == "faellig", r
    assert r["D"] == r["E"] == r["F"] == "", r
    assert r["cfg"] == {"vorlaufTage": 30, "rollen": ["admin", "projektleiter", "buero"], "fristMonateVorgabe": 12}
    assert r["rollen"] == [True, True, True, False, False, False]


ABLAUF = GERAETE + r"""
var out={};
curUser={id:"u1",role:"buero"};
werkzeuge=[];lauf();out.leer=N.length;            // Anmeldung: Liste noch nicht geladen
werkzeuge=G;lauf();out.nachLaden=N.map(function(n){return [n.ti,n.ziel,n.b];});
lauf();lauf();out.wiederholt=N.length;            // jede Aenderung der Liste: kein zweiter Hinweis
HEUTE="2027-01-25";werkzeuge=G.slice();lauf();out.tagA=N.slice(2).map(function(n){return [n.ti,n.b];});
lauf();out.tagA2=N.length;
// neu kalibriert: A bekommt ein neues Datum -> neuer Zyklus, alter Merkzettel-Eintrag faellt weg
var A2=Object.assign({},G[0],{naechsteKalib:"2027-02-20"});werkzeuge=[A2].concat(G.slice(1));lauf();
out.neuerZyklus=N.slice(4).map(function(n){return n.ti;});
out.merk=Object.keys(JSON.parse(LS["epk_wz_kalib_hinweis_u1"]||"{}")).sort();
// Monteur bekommt nichts
N=[];curUser={id:"m1",role:"monteur"};HEUTE="2026-12-26";werkzeuge=G;lauf();out.monteur=N.length;
// zweiter Empfaenger (Admin) bekommt seinen eigenen Hinweis
curUser={id:"a1",role:"admin"};lauf();out.admin=N.map(function(n){return n.ziel;});
console.log(JSON.stringify(out));
"""


def test_genau_ein_hinweis_je_stufe(index_html, node_exe, tmp_path):
    r = node_json(node_exe, tmp_path, _prog(index_html, ABLAUF), "k_ablauf.js")
    assert r["leer"] == 0
    hinweise = r["nachLaden"]
    assert [h[0] for h in hinweise] == ["Kalibrierung bald fällig", "Kalibrierung fällig"], hinweise
    assert all(h[1] == ["u1"] for h in hinweise)
    assert "Fluke 1664 (25.01.2027)" in hinweise[0][2] and "Laser" not in hinweise[0][2], hinweise[0]
    assert "Isomessung (26.12.2026)" in hinweise[1][2] and "Drehfeld (30.11.2026)" in hinweise[1][2], hinweise[1]
    for nie in ("Zange", "Alt", "Weg"):
        assert all(nie not in h[2] for h in hinweise), nie
    assert r["wiederholt"] == 2, "die Pruefung laeuft bei jeder Listenaenderung - gemeldet wird trotzdem nur einmal"
    # am Faelligkeitstag von A kommt Stufe 2 fuer A (B ist jetzt im Vorlauf)
    assert r["tagA"] == [["Kalibrierung bald fällig", "1 Gerät in den nächsten 30 Tagen: Laser (26.01.2027)"],
                         ["Kalibrierung fällig", "1 Gerät heute fällig oder überfällig: Fluke 1664 (25.01.2027)"]], r["tagA"]
    assert r["tagA2"] == 4
    assert r["neuerZyklus"] == ["Kalibrierung bald fällig"], r["neuerZyklus"]
    assert not any(k.startswith("A|2027-01-25|") for k in r["merk"]), r["merk"]
    assert r["monteur"] == 0
    assert r["admin"] == [["a1"], ["a1"]]


def test_umkehrprobe_ohne_merkzettel_kommt_es_wieder(index_html, node_exe, tmp_path):
    h = helfer_block(index_html)
    alt = "if(gemerkt[k])return;"
    assert h.count(alt) == 1
    r = node_json(node_exe, tmp_path, _prog(index_html, ABLAUF, helfer=h.replace(alt, "", 1)), "k_koeder.js")
    assert r["wiederholt"] > 2, "Koeder blieb unbemerkt"


def test_umkehrprobe_alter_check_lief_ins_leere(index_html, node_exe, tmp_path):
    """Der Stand vor v3.9.1180, als Verhalten nachgestellt: Tag beim Anmelden (werkzeuge=[]) gemerkt,
    danach nie wieder geprueft. Mit derselben Abfolge wie oben entsteht KEIN Hinweis."""
    alt = r"""
    let lastCalibCheck="";try{lastCalibCheck=localStorage.getItem("epk_calib_check")||"";}catch(e){}
    const today=td2();
    if(lastCalibCheck!==today&&(curUser.role==="admin"||curUser.role==="projektleiter"||curUser.role==="buero")){
      localStorage.setItem("epk_calib_check",today);
      const overdue=werkzeuge.filter(w=>_isValidKalibDate(w.naechsteKalib)&&w.naechsteKalib<today);
      if(overdue.length>0)pushNotif("tool_kalib","alt","x",[curUser.id]);
    }"""
    r = node_json(node_exe, tmp_path, _prog(index_html, ABLAUF, effekt=alt), "k_alt.js")
    assert r["nachLaden"] == [], "der alte Ablauf haette schon beim Laden gemeldet"
    gelesen = 'localStorage.getItem("epk_calib_check")' in nur_code(index_html)
    assert not gelesen, "der alte Tagesmerker darf nicht mehr gelesen werden (Abmelden raeumt ihn weiter weg)"


def test_frist_und_monatsrechnung(index_html, node_exe, tmp_path):
    prog = _prog(index_html, r"""
var out={plus:[_wzPlusMonate("2026-12-26",12),_wzPlusMonate("2027-01-31",1),_wzPlusMonate("2024-01-31",1),_wzPlusMonate("2026-11-30",3),_wzPlusMonate("",12)],
 frist:[_wzKalibFrist({}),_wzKalibFrist({kalib_frist_monate:null}),_wzKalibFrist({kalib_frist_monate:24}),_wzKalibFrist({kalib_frist_monate:"6"}),
        _wzKalibFrist({kalib_frist_monate:0}),_wzKalibFrist({kalib_frist_monate:121}),_wzKalibFrist({kalib_frist_monate:"abc"}),_wzKalibFrist({kalib_frist_monate:""})]};
console.log(JSON.stringify(out));""")
    r = node_json(node_exe, tmp_path, prog, "k_frist.js")
    assert r["plus"] == ["2027-12-26", "2027-02-28", "2024-02-29", "2027-02-28", ""], r["plus"]
    assert r["frist"] == [12, 12, 24, 6, 12, 12, 12, 12], r["frist"]


def test_als_kalibriert_nimmt_die_frist(index_html):
    code = nur_code(index_html)
    assert "nd.setMonth(nd.getMonth()+6)" not in code
    assert 'naechsteKalib:_wzPlusMonate(td2(),_wzKalibFrist(scannedWz))' in code


FRIST_STUBS = r"""
var curUser={id:"u",role:"buero"};var CANDO=true;function canDo(){return CANDO;}
var SQ={l:[],push:function(x){this.l.push(JSON.parse(JSON.stringify(x)));}};
function setWerkzeuge(fn){werkzeuge=fn(werkzeuge);}
"""


@pytest.mark.parametrize("spalte_da", [False, True])
def test_frist_nur_senden_wenn_spalte_da(index_html, node_exe, tmp_path, spalte_da):
    teile = zeile(index_html, "  const _wzFristDa=") + "\n" + zeile(index_html, "  const _wzFristSetzen=(wz,wert)=>")
    w = '{id:"W1",name:"Fluke",status:"verfuegbar"' + (',kalib_frist_monate:null' if spalte_da else '') + '}'
    prog = _prog(index_html, FRIST_STUBS.replace("var curUser=", "curUser=") + "werkzeuge=[%s];\n" % w + teile
                 + '\n_wzFristSetzen(werkzeuge[0],"24");CANDO=false;_wzFristSetzen(werkzeuge[0],"6");'
                   'console.log(JSON.stringify({q:SQ.l,da:_wzFristDa}));')
    r = node_json(node_exe, tmp_path, prog, "k_spalte.js")
    if spalte_da:
        assert r["q"] == [{"url": "/api/werkzeuge/W1", "method": "PUT", "body": {"kalib_frist_monate": 24}}], r
    else:
        assert r["q"] == [] and r["da"] is False, "ohne Spalte darf kalib_frist_monate nie gesendet werden: %r" % r


SELBST = r"""
var _react={useRef:{call:function(t,v){return {current:v};}}};
var curUser={id:"m",role:"monteur",monteurId:"M2",name:"Eva"};var _myMid="M2";
var werkzeuge=[];var _wzRef={current:werkzeuge};function setWerkzeuge(fn){werkzeuge=fn(werkzeuge);_wzRef.current=werkzeuge;}
var SQ={l:[],push:function(x){this.l.push(x);}};function canDo(){return false;}
var pushNotif=function(){};function setScannedWz(){}function _wzVlBuchen(){}
var online=false;function _netzOnline(){return online;}function _netzFehlerTransient(){return false;}
async function _wzAusleiheBedingt(){return {ergebnis:"ok"};}function _wzAusleiheText(){return "";}
var GEFRAGT=[];var ANTWORT=false;window._confirmModal=function(m,o){GEFRAGT.push([m,o&&o.confirmLabel]);return Promise.resolve(ANTWORT);};
function warte(){return new Promise(function(r){setTimeout(r,5);});}
"""


def test_selbstausleihe_warnt_bei_faelliger_kalibrierung(index_html, node_exe, tmp_path):
    teile = schnitt(index_html, "  const _wzAusleiheLaeuft=", zeile(index_html, "  const wzSelfOut=(id)=>"))
    prog = _prog(index_html, SELBST + teile + r"""
(async function(){var out={};
werkzeuge=[{id:"W1",name:"Fluke 1664",status:"verfuegbar",naechsteKalib:"2026-12-01"},{id:"W2",name:"Hilti",status:"verfuegbar",naechsteKalib:"2027-06-01"}];_wzRef.current=werkzeuge;
ANTWORT=false;wzSelfOut("W1");await warte();out.abbrechen={gefragt:GEFRAGT.slice(),q:SQ.l.length,zug:werkzeuge[0].zugewiesen||""};
ANTWORT=true;GEFRAGT=[];wzSelfOut("W1");await warte();out.ja={gefragt:GEFRAGT.length,q:SQ.l.length,zug:werkzeuge[0].zugewiesen};
GEFRAGT=[];wzSelfOut("W2");await warte();out.frei={gefragt:GEFRAGT.length,q:SQ.l.length};
console.log(JSON.stringify(out));})();""")
    r = node_json(node_exe, tmp_path, prog, "k_selbst.js")
    ab = r["abbrechen"]
    assert len(ab["gefragt"]) == 1 and "Fluke 1664 ist zur Kalibrierung fällig (Termin 01.12.2026)" in ab["gefragt"][0][0], ab
    assert ab["gefragt"][0][1] == "Trotzdem ausleihen"
    assert ab["q"] == 0 and ab["zug"] == "", "Abbrechen darf nichts buchen"
    assert r["ja"] == {"gefragt": 1, "q": 1, "zug": "M2"}, r["ja"]
    assert r["frei"] == {"gefragt": 0, "q": 2}, r["frei"]
