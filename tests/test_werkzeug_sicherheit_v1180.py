# -*- coding: utf-8 -*-
"""v3.9.1180 Nachbesserung nach der Sicherheitspruefung (27.12.2026).

1. Verlauf bei Offline-Selbstausleihe (_nurWennBei): ein Lesefehler beim Abgleich darf die
   Verlaufszeile nicht still verwerfen (fail-open). Verworfen wird nur, wenn die Zeile gelesen
   wurde und jemand anderen zeigt.
2. "Als kalibriert markieren" nur mit wz_edit (Knopf und Handler).
3. Uebernahme bestaetigen/ablehnen offline: bedingt (zugewiesen + uebernahme_offen=true). Hat das
   Buero inzwischen umgebucht, gilt die alte Antwort nicht und schreibt keinen Verlauf.
4. Ablehnung erreicht die Buero-Rollen (auf deren Geraeten erzeugt).
"""
from _hilfen import nur_code
from _wz1180 import DB_ATTRAPPE, grund, helfer_block, node_json, zeile
from test_werkzeug_verlauf_v1180 import STUBS, _ansicht
from test_werkzeug_uebernahme_v1180 import _extra, SAVE_STUBS

ALT_FAIL_OPEN = ('if(bei){var ist=await _sbGet("werkzeuge","id=eq."+encodeURIComponent(z.werkzeug_id)+"&select=id,status,zugewiesen");'
                 'var r=(Array.isArray(ist)&&ist[0])?ist[0]:null;if(!r||r.status!=="ausgegeben"||String(r.zugewiesen||"")!==String(bei))return {ok:1,skipped:"wz_verlauf_nicht_bei"};}')

LESEN = r"""
(async function(){
var out={};DB.werkzeuge.W1={id:"W1",status:"ausgegeben",zugewiesen:"M2"};
function body(id){return {id:id,werkzeug_id:"W1",art:"ausgabe",person:"M2",zeitpunkt:"2026-12-26T08:00:00Z",quelle:"selbst",_nurWennBei:"M2"};}
var echt=_sbGet;
async function probe(name,fake){_sbGet=fake;try{var r=await _wzVerlaufSenden(body("v_"+name));out[name]="ok:"+(r.skipped||"geschrieben");}catch(e){out[name]="wirft:"+String(e.message).slice(0,12);}_sbGet=echt;}
function marke(st){var l=[];l.__rlsFehler=st;return l;}
await probe("rls403",async function(){return marke(403);});
await probe("rls401",async function(){return marke(401);});
await probe("unbekannt",async function(){return marke(-1);});
await probe("keineListe",async function(){return null;});
await probe("netz",async function(){throw new Error("Failed to fetch");});
await probe("gleich",echt);
DB.werkzeuge.W1.zugewiesen="M1";await probe("anderer",echt);
out.zeilen=DB.wz_verlauf.map(function(r){return r.id;});
console.log(JSON.stringify(out));
})().catch(function(e){console.error(e&&e.stack||e);process.exit(1);});
"""


def _lesen(ix, helfer=None):
    return grund(ix) + DB_ATTRAPPE + (helfer if helfer is not None else helfer_block(ix)) + "\n" + LESEN


def test_1_lesefehler_verwirft_den_verlauf_nicht(index_html, node_exe, tmp_path):
    r = node_json(node_exe, tmp_path, _lesen(index_html), "s1.js")
    assert r["rls403"] == "wirft:HTTP403 wz_v", r
    assert r["rls401"] == "wirft:Auth:401", r
    assert r["unbekannt"].startswith("wirft:") and r["keineListe"].startswith("wirft:") and r["netz"].startswith("wirft:"), r
    assert r["gleich"] == "ok:geschrieben"
    assert r["anderer"] == "ok:wz_verlauf_nicht_bei", "gelesen + anderer Traeger = verwerfen"
    assert r["zeilen"] == ["v_gleich"]


def test_1_umkehrprobe_alter_abgleich_war_fail_open(index_html, node_exe, tmp_path):
    h = helfer_block(index_html)
    neu = [z for z in h.split("\n") if z.startswith('  if(bei){var ist=await _sbGet("werkzeuge"')]
    assert len(neu) == 1
    kaputt = h.replace(neu[0].rstrip("\r"), "  " + ALT_FAIL_OPEN, 1)
    r = node_json(node_exe, tmp_path, _lesen(index_html, kaputt), "s1k.js")
    assert r["rls403"] == "ok:wz_verlauf_nicht_bei", "die alte Fassung verwarf still - der Test muss das sehen"


def test_2_kalibriert_markieren_nur_mit_wz_edit(index_html):
    code = nur_code(index_html)
    knopf = "canDo(\"wz_edit\",curUser)&&React.createElement('button', { onClick: ()=>{if(!canDo(\"wz_edit\",curUser))return;const _patch={letzteKalib:td2(),"
    assert code.count(knopf) == 1, "Knopf und Handler muessen beide wz_edit pruefen"
    assert code.count("const _patch={letzteKalib:td2(),") == 1, "kein zweiter, ungeschuetzter Weg"


TOCTOU = r"""
(async function(){
var out={};
neu("W1",{uebernahme_offen:false});neu("W2",{uebernahme_offen:false});
als("buero");checkout("W1","M2","P1");checkout("W2","M2","P1");await drain();
// Eva bestaetigt beide OFFLINE; ihre Eintraege liegen in ihrer Warteschlange
als("monteur","M2");rendern();_wzUebernahme(werkzeuge[0],true);rendern();_wzUebernahme(werkzeuge[1],false);var evas=SQ.l;SQ.l=[];
out.evaBodies=evas.map(function(x){var k=Object.keys(x.body).sort();return k.join(",");});
// waehrenddessen bucht das Buero W1 an Max um
als("buero");rendern();checkin("W1");await drain();rendern();checkout("W1","M1","P1");await drain();
var vor=DB.wz_verlauf.length;
// Eva kommt wieder ins Netz
SQ.l=evas;await drain();
out.w1=[DB.werkzeuge.W1.zugewiesen,DB.werkzeuge.W1.uebernahme_offen];
out.w2=[DB.werkzeuge.W2.zugewiesen,DB.werkzeuge.W2.uebernahme_offen];
out.r=GESENDET.slice(-2).map(function(x){return x.r&&(x.r.skipped||"ok");});
out.neueZeilen=DB.wz_verlauf.slice(vor).map(function(z){return [z.werkzeug_id,z.art,z.person];});
out.konflikt=window.EV.map(function(e){return [e.type,e.detail.id,e.detail.zeile.zugewiesen,e.detail.zeile.uebernahme_offen];});
// verlorene Antwort: dieselbe Sendung fuer W2 noch einmal -> kein Doppel, kein Konflikt
var n0=DB.wz_verlauf.length,e0=window.EV.length;var w2=GESENDET[GESENDET.length-1];var rr=await _wzUebernahmeBedingt("W2",w2.body);
out.wiederholt=[rr.skipped||"ok",DB.wz_verlauf.length-n0,window.EV.length-e0];
console.log(JSON.stringify(out));
})().catch(function(e){console.error(e&&e.stack||e);process.exit(1);});
"""


def _toctou(ix, helfer=None):
    return (grund(ix) + DB_ATTRAPPE + (helfer if helfer is not None else helfer_block(ix)) + "\n" + STUBS + SAVE_STUBS
            + _ansicht(ix) + "\n" + _extra(ix) + "\n" + TOCTOU)


def test_3_offline_antwort_nach_umbuchung_gilt_nicht(index_html, node_exe, tmp_path):
    r = node_json(node_exe, tmp_path, _toctou(index_html), "s3.js")
    assert r["evaBodies"] == ["_nurWennZugewiesen,_vl,uebernahme_offen"] * 2, r["evaBodies"]
    assert r["w1"] == ["M1", True], "Max' offene Uebernahme darf Evas alte Antwort nicht schliessen: %r" % r["w1"]
    assert r["w2"] == ["M2", False]
    assert r["r"] == ["wz_uebernahme_ueberholt", "ok"], r["r"]
    assert r["neueZeilen"] == [["W2", "uebernahme_abgelehnt", "M2"]], "keine Verlaufszeile fuer die ueberholte Antwort: %r" % r["neueZeilen"]
    assert r["konflikt"] == [["epk-wz-konflikt", "W1", "M1", True]], r["konflikt"]
    assert r["wiederholt"] == ["ok", 0, 0], r["wiederholt"]


def test_3_umkehrprobe_ohne_filter_wuerde_ueberschreiben(index_html, node_exe, tmp_path):
    h = helfer_block(index_html)
    f = '"&zugewiesen=eq."+encodeURIComponent(wer)+"&uebernahme_offen=eq.true"'
    assert h.count(f) == 1
    r = node_json(node_exe, tmp_path, _toctou(index_html, h.replace(f, '""', 1)), "s3k.js")
    assert r["w1"] != ["M1", True] or len(r["neueZeilen"]) != 1, "Koeder blieb unbemerkt"


def test_3_ohne_spalte_kein_eintrag_und_spaltenfehler_verwirft(index_html, node_exe, tmp_path):
    prog = (grund(index_html) + DB_ATTRAPPE + helfer_block(index_html) + "\n" + STUBS + r"""
(async function(){DB.werkzeuge.W9={id:"W9",status:"ausgegeben",zugewiesen:"M2"};
var r=await _wzUebernahmeBedingt("W9",{uebernahme_offen:false,_nurWennZugewiesen:"M2"});console.log(JSON.stringify({r:r,db:DB.werkzeuge.W9}));})();
""")
    r = node_json(node_exe, tmp_path, prog, "s3s.js")
    assert r["r"] == {"ok": 1, "skipped": "wz_uebernahme_spalte_fehlt"} and "uebernahme_offen" not in r["db"]
    ue = zeile(index_html, "  const _wzUebernahme=(w,ja)=>")
    assert "w.uebernahme_offen!==true)return;" in ue, "ohne Spalte (Feld fehlt) entsteht gar kein Eintrag"


def test_4_ablehnung_geht_an_die_buero_rollen(index_html, node_exe, tmp_path):
    ue = zeile(index_html, "  const _wzUebernahme=(w,ja)=>")
    assert "pushNotif" not in ue, "kein Hinweis ohne Empfaenger vom Monteur-Telefon"
    eff = zeile(index_html, "  _react.useEffect.call(void 0, ()=>{if(!curUser||WZ_UE_ROLLEN.indexOf(curUser.role)<0")
    assert '[curUser.id],"wzue|"+x.row.id' in eff
    prog = grund(index_html) + helfer_block(index_html) + r"""
var rows=[{id:"a",werkzeug_id:"W1",art:"ausgabe",person:"M2",zeitpunkt:"2026-12-26T08:00:00Z",quelle:"buero"},
          {id:"b",werkzeug_id:"W1",art:"uebernahme_abgelehnt",person:"M2",zeitpunkt:"2026-12-26T09:00:00Z",quelle:""}];
var l=[{id:"W1",status:"ausgegeben",zugewiesen:"M2",uebernahme_offen:false},{id:"W2",status:"ausgegeben",zugewiesen:"M1",uebernahme_offen:true}];
console.log(JSON.stringify({ab:_wzUeAbgelehnt(l,rows).map(function(x){return [x.w.id,x.row.id];}),rollen:WZ_UE_ROLLEN,kiosk:[WZ_UE_ROLLEN.indexOf("lager_display"),WZ_KALIB_CFG.rollen.indexOf("lager_display"),_wzVlErlaubt({role:"lager_display"})]}));
"""
    r = node_json(node_exe, tmp_path, prog, "s4.js")
    assert r["ab"] == [["W1", "b"]]
    assert r["rollen"] == ["admin", "projektleiter", "buero"]
    assert r["kiosk"] == [-1, -1, False], "Lager-Display bekommt weder Hinweise noch Verlauf"
