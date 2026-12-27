# -*- coding: utf-8 -*-
"""v3.9.1180 Punkt 3 (GF 26.12.2026): Uebernahme bestaetigen.

Buero weist zu -> werkzeuge.uebernahme_offen=true (nur wenn die Spalte existiert). Die Person
bestaetigt oder lehnt am Telefon ab, beides als Verlaufszeile mit Zeit, offline-fest. Ablehnen
laesst status/zugewiesen stehen (das Buero entscheidet) und zeigt dem Buero "abgelehnt".
Selbstausleihe braucht keine zweite Bestaetigung. Ohne Spalte: kein einziger PUT traegt das Feld
(sonst scheitert die ganze Ausgabe mit PGRST204).
"""
from _hilfen import nur_code
from _wz1180 import DB_ATTRAPPE, grund, helfer_block, node_json, schnitt, zeile
from test_werkzeug_verlauf_v1180 import STUBS, _ansicht

FELD_ECHT = '_wzHatSpalte(liste,"uebernahme_offen")?{uebernahme_offen:!!offen}:{}'


def _extra(ix):
    return "\n".join([
        zeile(ix, "  const _wzMeineOffen="),
        zeile(ix, "  const _wzUebernahme=(w,ja)=>"),
        schnitt(ix, '  const save=()=>{\n    if(!canDo("wz_edit",curUser))return;', 'setSub("liste");setEditId(null);\n  };'),
    ])


SAVE_STUBS = r"""
var form={},editId=null;function setSub(){}function setEditId(){}
"""

ABLAUF = r"""
(async function(){
var out={};var MIT=%(mit)s;
function neuU(id,extra){neu(id,Object.assign(MIT?{uebernahme_offen:false}:{},extra||{}));}
neuU("W1");neuU("W2");neuU("W3");neuU("W4");
function meineOffen(){rendern();var _myMid=curUser.monteurId;return werkzeuge.filter(function(w){return w&&w.uebernahme_offen===true&&w.zugewiesen===_myMid;}).map(function(w){return w.id;});}
als("buero");checkout("W1","M2","P1");scanCheckout("W2","M2");selectedIds=["W3"];await sammel("M1");
out.lokalNachAusgabe=(rendern(),werkzeuge.map(function(w){return w.uebernahme_offen;}));
await drain();
// Eva am Telefon - OFFLINE: bestaetigt W1, lehnt W2 ab
als("monteur","M2");out.evaOffen=meineOffen();
online=false;
rendern();_wzUebernahme(werkzeuge[0],true);rendern();_wzUebernahme(werkzeuge[1],false);
out.evaQueue=SQ.l.map(function(x){return x.url+" "+JSON.stringify(x.body.uebernahme_offen!==undefined?{uebernahme_offen:x.body.uebernahme_offen}:{art:x.body.art});});
out.evaOffenDanach=meineOffen();
online=true;await drain();
// Max darf Evas Geraet nicht bestaetigen
als("monteur","M1");rendern();var vor=SQ.l.length;_wzUebernahme(werkzeuge[1],true);out.fremd=SQ.l.length-vor;out.maxOffen=meineOffen();
// Eva leiht W4 selbst aus (keine Bestaetigung noetig), gibt W1 zurueck
als("monteur","M2");wzSelfOut("W4");await warte();await drain();
als("buero");checkin("W1");await drain();
out.db={};["W1","W2","W3","W4"].forEach(function(id){var w=DB.werkzeuge[id];out.db[id]=[w.status,w.zugewiesen,w.uebernahme_offen===undefined?"-":w.uebernahme_offen];});
out.stand={};rendern();werkzeuge.forEach(function(w){out.stand[w.id]=_wzUebernahmeStand(Object.assign({},w,DB.werkzeuge[w.id]),DB.wz_verlauf);});
out.verlaufW1=zeilen("W1");out.verlaufW2=zeilen("W2");
// Formular: Zuweisung geaendert -> neu offen; nur Name geaendert -> Feld NICHT aus dem Schnappschuss zuruecksenden
SQ.l=[];rendern();editId="W3";form=Object.assign({},werkzeuge[2],{zugewiesen:"M2"});save();out.saveNeu=SQ.l.filter(function(x){return x.url==="/api/werkzeuge/W3";}).map(function(x){return x.body.uebernahme_offen===undefined?"-":x.body.uebernahme_offen;});
await drain();SQ.l=[];rendern();form=Object.assign({},werkzeuge[2],{name:"Neu",uebernahme_offen:false});save();
out.saveName=SQ.l.filter(function(x){return x.url==="/api/werkzeuge/W3";}).map(function(x){return x.body.uebernahme_offen===undefined?"-":x.body.uebernahme_offen;});
rendern();out.saveLokal=werkzeuge[2].uebernahme_offen;
out.putMitFeld=GESENDET.filter(function(x){return x.url.indexOf("/api/werkzeuge/")===0&&x.body&&Object.prototype.hasOwnProperty.call(x.body,"uebernahme_offen");}).length;
console.log(JSON.stringify(out));
})().catch(function(e){console.error(e&&e.stack||e);process.exit(1);});
"""


def _prog(ix, mit, helfer=None):
    return (grund(ix) + DB_ATTRAPPE + (helfer if helfer is not None else helfer_block(ix)) + "\n" + STUBS + SAVE_STUBS
            + _ansicht(ix) + "\n" + _extra(ix) + "\n" + ABLAUF % {"mit": "true" if mit else "false"})


def test_mit_spalte_bestaetigen_und_ablehnen(index_html, node_exe, tmp_path):
    r = node_json(node_exe, tmp_path, _prog(index_html, True), "ue_mit.js")
    assert r["lokalNachAusgabe"] == [True, True, True, False], r["lokalNachAusgabe"]
    assert r["evaOffen"] == ["W1", "W2"], r["evaOffen"]
    # Sicherheitspruefung 27.12.: EIN bedingter Eintrag je Antwort, die Verlaufszeile reist darin mit (_vl) und wird nur geschrieben, wenn er gilt
    assert r["evaQueue"] == ['/api/werkzeuge/W1 {"uebernahme_offen":false}', '/api/werkzeuge/W2 {"uebernahme_offen":false}'], r["evaQueue"]
    assert r["evaOffenDanach"] == []
    assert r["fremd"] == 0, "fremdes Geraet darf nicht bestaetigt werden"
    # Ablehnen: status/zugewiesen bleiben, nur das Feld ist zu; Buero sieht "abgelehnt"
    assert r["db"]["W2"] == ["ausgegeben", "M2", False], r["db"]
    assert r["stand"]["W2"] == "abgelehnt" and r["stand"]["W1"] == "" and r["stand"]["W3"] == "offen", r["stand"]
    assert r["db"]["W3"] == ["ausgegeben", "M1", True]
    assert r["db"]["W4"] == ["ausgegeben", "M2", False], "Selbstausleihe ohne zweite Bestaetigung"
    assert r["db"]["W1"] == ["verfuegbar", "", False], "Rueckgabe schliesst die Uebernahme"
    assert r["verlaufW1"] == [["ausgabe", "M2", "buero"], ["uebernahme_bestaetigt", "M2", ""], ["rueckgabe", "M2", "buero"]], r["verlaufW1"]
    assert r["verlaufW2"] == [["ausgabe", "M2", "buero"], ["uebernahme_abgelehnt", "M2", ""]], r["verlaufW2"]
    assert r["saveNeu"] == [True], r["saveNeu"]
    assert r["saveName"] == ["-"], "alter Formularstand darf uebernahme_offen nicht zurueckschreiben: %r" % r["saveName"]
    assert r["saveLokal"] is True


def test_ohne_spalte_nie_im_put(index_html, node_exe, tmp_path):
    r = node_json(node_exe, tmp_path, _prog(index_html, False), "ue_ohne.js")
    assert r["putMitFeld"] == 0, "ohne Spalte darf kein werkzeuge-PUT uebernahme_offen tragen"
    assert r["evaOffen"] == [] and r["lokalNachAusgabe"] == [None, None, None, None], r
    assert r["db"]["W2"] == ["ausgegeben", "M2", "-"]
    assert r["saveNeu"] == ["-"] and r["saveName"] == ["-"]


def test_umkehrprobe_ohne_spaltenpruefung_waere_das_feld_drin(index_html, node_exe, tmp_path):
    h = helfer_block(index_html)
    assert h.count(FELD_ECHT) == 1
    r = node_json(node_exe, tmp_path, _prog(index_html, False, helfer=h.replace(FELD_ECHT, "{uebernahme_offen:!!offen}", 1)), "ue_koeder.js")
    assert r["putMitFeld"] > 0, "Koeder blieb unbemerkt"


def test_anzeige_buero_und_telefon(index_html):
    code = nur_code(index_html)
    assert code.count("_wzUeBadge(") >= 5  # Karte, Tabelle (2x), Ruecknahme-Liste, Scan-Karte
    assert ", _wzUebernahmeKarte()" in code
    karte = schnitt(index_html, "  const _wzUebernahmeKarte=()=>", "  );};")
    assert '"Bestätigen"' in karte and '"Ablehnen"' in karte and "minHeight:48" in karte
    assert '"noch nicht bestätigt"' in zeile(index_html, "  const _wzUeBadge=(w)=>")
