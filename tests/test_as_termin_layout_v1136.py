# -*- coding: utf-8 -*-
"""v3.9.1136 - Arbeitsschein-Termin: Datumsfeld am Handy breiter (A55 M5, GF 28./29.11.2026 Punkt 3).

NUR LAYOUT. Auflage Sebastian: "Test belegt, dass die an OFFA gesendeten Daten vorher/nachher zeichengleich
sind. OFFA-Code nicht anfassen."

1) test_sendedaten_zeichengleich: der ECHTE Sendeweg (_juprowaPush -> _mapArbeitsschein -> _juprowaReversMap ->
   fetch rpc/juprowa_push_worksheet) laeuft in node mit Attrappen-Netz (_sbGet liefert die DB-Zeile, fetch
   zeichnet auf). Fuer dieselben Scheine muss der gesendete Koerper ZEICHENGLEICH dem Stand vor 1136 sein.
   SOLL unten = am Stand 97fd51c (3.9.1135, vor der Aenderung) mit genau diesem Lauf gemessen, nicht ausgedacht.
2) test_nur_stil_geaendert: die beiden Termin-Zeilen des Formulars sind - nach Entfernen der style-Objekte und
   Kommentare - identisch mit 97fd51c (gleiche value/onChange/disabled/Attribute).
3) test_handy_breiten: Uhrzeit am Handy fest 110 px + flexShrink 0, Datum minWidth 0.

Gegenproben (28.11.2026 ausgefuehrt):
  a) EPK_GEGENPROBE_INDEX = Kopie mit EINEM geaenderten Sendefeld (AK_TERMIN mit ':01' statt ':00')
     -> test_sendedaten_zeichengleich ROT.
  b) EPK_GEGENPROBE_INDEX = 97fd51c -> test_handy_breiten ROT (Uhrzeit 100 %), die beiden anderen gruen.
  c) Kopie mit veraendertem onChange der Vorschlag-Uhrzeit -> test_nur_stil_geaendert ROT.
Grenze: der Weg Formular -> PUT arbeitsscheine ist nicht im node-Lauf; dass er unveraendert ist, belegt Test 2
(value/onChange/disabled der Termin-Zeilen zeichengleich, geaendert nur style).
"""
import io
import json
import os
import re
import subprocess

import pytest

from conftest import _extract_fn

_REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


@pytest.fixture(scope="module")
def src():
    p = os.environ.get("EPK_GEGENPROBE_INDEX") or os.path.join(_REPO, "index.html")
    return io.open(p, encoding="utf-8").read()


def _const(src, kopf, ende="};"):
    a = src.index(kopf)
    return src[a:src.index(ende, a) + len(ende)]


ZEILEN = [
    {"id": "as1", "nummer": "S900001", "juprowa_id": 5000001, "termin_bestaetigt": "2026-12-03", "termin_zeit": "07:30",
     "termin_vorschlag": "2026-12-02", "termin_vorschlag_zeit": "13:15", "monteur": "w1", "dauer": "2",
     "prioritaet": "hoch", "scheinstatus": "freigegeben", "durchgefuehrte": "Leitung getauscht – geprüft …",
     "notizen": "Kunde „nicht da“", "arbeitsanweisungen": "FI prüfen", "kund_name": "Muster GmbH",
     "kund_str": "Hauptstraße 1", "kund_plz": "1010", "kund_ort": "Wien",
     "juprowa_raw": {"AK_PRIOR": "5", "AK_AUFSTATUS": "4", "RE_ADR_STR": "Ring 2", "RE_ADR_PLZ": "1010",
                     "RE_ADR_ORT": "Wien", "RE_ADR_LKZ": "A", "RE_ADR_NAM1": "Muster GmbH", "AK_BAUADR_NUMMER": "K123"}},
    {"id": "as2", "nummer": "S900002", "juprowa_id": 5000002, "termin_bestaetigt": "2026-12-04", "termin_zeit": "",
     "monteur": "w99", "scheinstatus": "erledigt", "prioritaet": "normal", "durchgefuehrte": "", "notizen": None},
    {"id": "as3", "nummer": "S900003", "juprowa_id": 5000003, "termin_bestaetigt": "", "termin_vorschlag": "2026-12-09",
     "termin_vorschlag_zeit": "09:00", "scheinstatus": "aufgenommen"},
]


def _programm(src):
    teile = [
        "var window={};var console={warn:function(){},error:function(){},log:function(){}};",
        "var localStorage={getItem:function(){return null;}};",
        "var SB_REST='https://x.invalid/rest/v1';function _sbWH(){return {'Content-Type':'application/json'};}",
        "async function _authRetry(fn){return fn();}",
        "function _optionalChain(ops){var v=ops[0];for(var i=1;i<ops.length;i+=2){var op=ops[i],f=ops[i+1];"
        "if((op==='optionalAccess'||op==='optionalCall')&&v==null)return undefined;"
        "if(op==='access'||op==='optionalAccess'){v=f(v);}else{v=f.apply(void 0,arguments);}}return v;}",
        "var _ZEILEN=" + json.dumps(ZEILEN) + ";var _GESENDET=[];",
        "async function _sbGet(t,q){var id=q.replace('id=eq.','');return _ZEILEN.filter(function(z){return z.id===id;}).map(function(z){return JSON.parse(JSON.stringify(z));});}",
        "async function _sbPatch(){return [{}];}async function _sbPost(){return {};}",
        "async function fetch(url,opt){_GESENDET.push({url:url,method:opt.method,headers:opt.headers,body:opt.body});"
        "return {ok:true,status:200,text:async function(){return JSON.stringify({sd_d:{ResponseParams:{data:{ID:1}}}});}};}",
        _const(src, "const _jp=s=>{", "\n"),
        _const(src, "const JUPROWA_WORKER_MAP={", "\n"),
        "let _juprowaDynMap={};",
        _const(src, "const JUPROWA_STATUS_MAP={", "\n"),
        _const(src, "const JUPROWA_PRIO_MAP={", "\n"),
        _const(src, "const JUPROWA_PUSH_FIELDS={", "\n};"),
        _const(src, "const JUPROWA_PRIO_REV={", "\n"),
        _const(src, "const JUPROWA_STATUS_REV={", "\n"),
    ]
    for fn in ("_mapArbeitsschein", "_juprowaSanitize", "_juprowaWorkerToCode", "_juprowaReversMap", "_juprowaPush"):
        f = _extract_fn(src, fn)
        assert f, fn
        teile.append(("async " if fn == "_juprowaPush" else "") + f)
    teile.append("(async function(){for(var i=0;i<_ZEILEN.length;i++){await _juprowaPush(_ZEILEN[i].id);}"
                 "process.stdout.write(JSON.stringify(_GESENDET));})();")
    return "\n".join(teile)


def _gesendet(node_exe, src):
    r = subprocess.run([node_exe, "-e", _programm(src)], capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    return r.stdout


# gemessen am Stand 97fd51c (3.9.1135) mit _gesendet(), Zeichen fuer Zeichen
SOLL = '[{"url":"https://x.invalid/rest/v1/rpc/juprowa_push_worksheet","method":"POST","headers":{"Content-Type":"application/json"},"body":"{\\"worksheet_json\\":\\"{\\\\\\"ID\\\\\\":5000001,\\\\\\"AK_SCHEINNR\\\\\\":\\\\\\"S900001\\\\\\",\\\\\\"AK_ARBEITEN\\\\\\":\\\\\\"Leitung getauscht - gepr\xfcft ...\\\\\\",\\\\\\"AK_NOTIZ\\\\\\":\\\\\\"Kunde \u201enicht da\\\\\\\\\\\\\\"\\\\\\",\\\\\\"AK_DURCHZUFUEHREN\\\\\\":\\\\\\"FI pr\xfcfen\\\\\\",\\\\\\"AK_MONTEUR\\\\\\":\\\\\\"P011\\\\\\",\\\\\\"AK_TERMIN\\\\\\":\\\\\\"2026-12-03 07:30:00\\\\\\",\\\\\\"AK_DAUER\\\\\\":\\\\\\"2\\\\\\",\\\\\\"AK_PRIOR\\\\\\":\\\\\\"5\\\\\\",\\\\\\"AK_AUFSTATUS\\\\\\":\\\\\\"4\\\\\\",\\\\\\"AK_BAUADR_STR\\\\\\":\\\\\\"Hauptstra\xdfe 1\\\\\\",\\\\\\"AK_BAUADR_PLZ\\\\\\":\\\\\\"1010\\\\\\",\\\\\\"AK_BAUADR_ORT\\\\\\":\\\\\\"Wien\\\\\\",\\\\\\"AK_BAUADR_LKZ\\\\\\":\\\\\\"A\\\\\\",\\\\\\"AK_BAUADR_NAM1\\\\\\":\\\\\\"Muster GmbH\\\\\\",\\\\\\"RE_ADR_STR\\\\\\":\\\\\\"Ring 2\\\\\\",\\\\\\"RE_ADR_PLZ\\\\\\":\\\\\\"1010\\\\\\",\\\\\\"RE_ADR_ORT\\\\\\":\\\\\\"Wien\\\\\\",\\\\\\"RE_ADR_LKZ\\\\\\":\\\\\\"A\\\\\\",\\\\\\"RE_ADR_NAM1\\\\\\":\\\\\\"Muster GmbH\\\\\\",\\\\\\"AK_BAUADR_NUMMER\\\\\\":\\\\\\"K123\\\\\\"}\\"}"},{"url":"https://x.invalid/rest/v1/rpc/juprowa_push_worksheet","method":"POST","headers":{"Content-Type":"application/json"},"body":"{\\"worksheet_json\\":\\"{\\\\\\"ID\\\\\\":5000002,\\\\\\"AK_SCHEINNR\\\\\\":\\\\\\"S900002\\\\\\",\\\\\\"AK_ARBEITEN\\\\\\":\\\\\\"\\\\\\",\\\\\\"AK_NOTIZ\\\\\\":\\\\\\"\\\\\\",\\\\\\"AK_TERMIN\\\\\\":\\\\\\"2026-12-04 00:00:00\\\\\\",\\\\\\"AK_PRIOR\\\\\\":\\\\\\"4\\\\\\",\\\\\\"AK_AUFSTATUS\\\\\\":\\\\\\"5\\\\\\",\\\\\\"AK_BAUADR_STR\\\\\\":\\\\\\"\\\\\\",\\\\\\"AK_BAUADR_PLZ\\\\\\":\\\\\\"\\\\\\",\\\\\\"AK_BAUADR_ORT\\\\\\":\\\\\\"\\\\\\",\\\\\\"AK_BAUADR_LKZ\\\\\\":\\\\\\"A\\\\\\",\\\\\\"AK_BAUADR_NAM1\\\\\\":\\\\\\"\\\\\\"}\\"}"},{"url":"https://x.invalid/rest/v1/rpc/juprowa_push_worksheet","method":"POST","headers":{"Content-Type":"application/json"},"body":"{\\"worksheet_json\\":\\"{\\\\\\"ID\\\\\\":5000003,\\\\\\"AK_SCHEINNR\\\\\\":\\\\\\"S900003\\\\\\",\\\\\\"AK_ARBEITEN\\\\\\":\\\\\\"\\\\\\",\\\\\\"AK_NOTIZ\\\\\\":\\\\\\"\\\\\\",\\\\\\"AK_PRIOR\\\\\\":\\\\\\"1\\\\\\",\\\\\\"AK_AUFSTATUS\\\\\\":\\\\\\"0\\\\\\",\\\\\\"AK_BAUADR_STR\\\\\\":\\\\\\"\\\\\\",\\\\\\"AK_BAUADR_PLZ\\\\\\":\\\\\\"\\\\\\",\\\\\\"AK_BAUADR_ORT\\\\\\":\\\\\\"\\\\\\",\\\\\\"AK_BAUADR_LKZ\\\\\\":\\\\\\"A\\\\\\",\\\\\\"AK_BAUADR_NAM1\\\\\\":\\\\\\"\\\\\\"}\\"}"}]'


def test_sendedaten_zeichengleich(node_exe, src):
    ist = _gesendet(node_exe, src)
    assert len(json.loads(ist)) == 3
    assert ist == SOLL, ist


def _ohne_stil(zeile):
    z = re.sub(r"/\*.*?\*/", "", zeile)
    z = re.sub(r"style: \{\.\.\.II\(\)[^}]*\}", "style:<STIL>", z)
    return z


def _terminzeilen(src):
    a = src.index('htmlFor:"lbl_asForm_terminBest"')
    a = src.rfind("\n", 0, a) + 1
    b = src.index("\n", src.index('"Vorschlag"), React.createElement(\'div\'', a))
    return src[a:b].split("\n")


SOLL_OHNE_STIL = [
    '                , React.createElement(\'div\', {}, React.createElement(\'label\', { htmlFor:"lbl_asForm_terminBest", style: LL()}, "Best\xe4tigt"), React.createElement(\'div\', { style: {display:"flex",gap:4}}, React.createElement(\'input\', { id:"lbl_asForm_terminBest", type: "date", value: _hasTermin(form.terminBestaetigt)?form.terminBestaetigt:"", onChange: e=>setForm(p=>({...p,terminBestaetigt:e.target.value})), disabled:_asMtLocked||!isAdmin, style:<STIL>} ), React.createElement(\'input\', { type: "time", value: _asZeitAnz(form.terminZeit), onChange: e=>{if(!isAdmin)return;setForm(p=>({...p,terminZeit:e.target.value}));}, disabled:_asMtLocked||!isAdmin, title: !isAdmin?"Uhrzeit \xe4ndern nur durch B\xfcro, Projektleitung oder Admin":undefined, \'data-as-uhrzeit\':"1", style:<STIL>, placeholder: "Uhrzeit"} )))',
    '                , React.createElement(\'div\', {}, React.createElement(\'label\', { style: LL()}, "Vorschlag"), React.createElement(\'div\', { style: {display:"flex",gap:4}}, React.createElement(\'input\', { type: "date", value: _hasTermin(form.terminVorschlag)?form.terminVorschlag:"", onChange: e=>setForm(p=>({...p,terminVorschlag:e.target.value})), disabled:_asMtLocked, style:<STIL>} ), React.createElement(\'input\', { type: "time", value: _asZeitAnz(form.terminVorschlagZeit), onChange: e=>setForm(p=>({...p,terminVorschlagZeit:e.target.value})), disabled:_asMtLocked, style:<STIL>} )))',
]


def test_nur_stil_geaendert(src):
    ist = [_ohne_stil(z.rstrip("\r")) for z in _terminzeilen(src)]
    assert ist == SOLL_OHNE_STIL


def test_handy_breiten(src):
    z = _terminzeilen(src)
    assert z[0].count("width:isMob?110:90,flexShrink:0") == 1 and z[1].count("width:isMob?110:90,flexShrink:0") == 1
    assert 'width:isMob?"100%":90' not in z[0] + z[1]
    assert z[0].count("flex:1,minWidth:0") == 1 and z[1].count("flex:1,minWidth:0") == 1
