# -*- coding: utf-8 -*-
"""v3.9.1178 Haendler-Kennwoerter aus dem Geraetespeicher (GF 02.12.2026, Stufe 0 Punkt 3).

syncQueueFailed-Eintraege werden nie mehr gesendet. Ein Eintrag fuer /api/supplier-configs mit username/password
liess das Haendler-Kennwort dauerhaft im Geraetespeicher (IndexedDB) des Admin-Geraets liegen.
Node fuehrt die ECHTE Funktion _sqLieferKennwortFailedPurge aus index.html gegen einen falschen Speicher aus:
  * password/username aus supplier-configs-Eintraegen in syncQueueFailed entfernt (Objekt- und Text-Koerper),
  * der Eintrag selbst und alle anderen Felder bleiben,
  * syncQueue bleibt unberuehrt (dort wird der Eintrag noch gesendet, Review 19.11.),
  * Benutzer-Eintraege bleiben Sache von _sqKennwortPurge (hier unveraendert),
  * kein Wert im Protokoll, nur die Zahl.
Jede Zusicherung hat eine Umkehrprobe.
"""
import json
import os
import re
import subprocess

import pytest

from _hilfen import funktion
from conftest import EPK_TEST_TIMEOUT

GEHEIM = "Haendler-PW-0815"


def _fn(src, name):
    f = funktion(src, name)
    i = src.find(f)
    return ("async " + f) if src[max(0, i - 6):i] == "async " else f


KOERPER = r"""
var logs=[];var console={log:function(){logs.push([].slice.call(arguments).join(" "));}};console.warn=console.log;console.error=console.log;
var STORE={
 syncQueue:[{id:"q1",url:"/api/supplier-configs/holter",method:"PUT",body:{username:"kunde",password:"__G__"}}],
 syncQueueFailed:[
  {id:"f1",url:"/api/supplier-configs/holter",method:"PUT",body:{username:"kunde",password:"__G__",skonto_prozent:2},failedAt:"t",_bodyKeys:["username","password","skonto_prozent"]},
  {id:"f2",url:"/api/supplier-configs",method:"POST",body:JSON.stringify({id:"S1",name:"Neu",password:"__G__"}),failedAt:"t"},
  {id:"f3",url:"/api/projects/P1",method:"PUT",body:{name:"Bau",password:"bleibt"},failedAt:"t"},
  {id:"f4",url:"/api/supplier-configs/x",method:"DELETE",body:{},failedAt:"t"}]};
var ODB={load:async function(s){return STORE[s];},set:async function(s,k,v){if(k!=="data")throw new Error("k");STORE[s]=v;}};
var SQ={_serial:function(fn){return fn();}};
(async()=>{const n=await _sqLieferKennwortFailedPurge();const n2=await _sqLieferKennwortFailedPurge();
 process.stdout.write(JSON.stringify({n:n,n2:n2,store:STORE,logs:logs}));})().catch(e=>{process.stderr.write(String(e&&e.stack||e));process.exit(1);});
"""


def _lauf(node_exe, tmp_path, src):
    code = _fn(src, "_sqLieferKennwortFailedPurge") + "\n" + KOERPER.replace("__G__", GEHEIM)
    p = tmp_path / "liefer.js"
    p.write_text(code, encoding="utf-8")
    r = subprocess.run([node_exe, str(p)], capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=EPK_TEST_TIMEOUT)
    assert r.returncode == 0, r.stderr[-3000:]
    return json.loads(r.stdout)


def _mangel(R):
    m = []
    f = {x["id"]: x for x in R["store"]["syncQueueFailed"]}
    if GEHEIM in json.dumps(R["store"]["syncQueueFailed"]):
        m.append("Haendler-Kennwort steht noch in syncQueueFailed")
    if sorted(f) != ["f1", "f2", "f3", "f4"]:
        m.append("Eintraege verloren: %r" % sorted(f))
    if f.get("f1", {}).get("body") != {"skonto_prozent": 2}:
        m.append("f1 falsch bereinigt: %r" % f.get("f1", {}).get("body"))
    b2 = f.get("f2", {}).get("body")
    if not isinstance(b2, str) or json.loads(b2) != {"id": "S1", "name": "Neu"}:
        m.append("Text-Koerper falsch bereinigt: %r" % b2)
    if f.get("f3", {}).get("body") != {"name": "Bau", "password": "bleibt"}:
        m.append("fremder Eintrag veraendert")
    if R["store"]["syncQueue"][0]["body"].get("password") != GEHEIM:
        m.append("syncQueue angefasst (Eintrag wird dort noch gesendet)")
    if R["n"] != 2 or R["n2"] != 0:
        m.append("Zaehlung falsch: %r/%r" % (R["n"], R["n2"]))
    if GEHEIM in "\n".join(R["logs"]) or "kunde" in "\n".join(R["logs"]):
        m.append("Wert im Protokoll")
    return m


def test_haendler_kennwort_aus_fehlerliste_entfernt(node_exe, tmp_path, index_html):
    assert _mangel(_lauf(node_exe, tmp_path, index_html)) == []


@pytest.mark.parametrize("alt,neu", [
    ("const nb={...b};delete nb.password;delete nb.username;n++;", "const nb={...b};n++;"),
    ('String(it&&it.url||"").indexOf("/api/supplier-configs")===0&&b&&', "b&&"),
    ('if(geaendert)await ODB.set("syncQueueFailed","data",neu);', ""),
])
def test_umkehrprobe(node_exe, tmp_path, index_html, alt, neu):
    kaputt = index_html.replace(alt, neu, 1)
    assert kaputt != index_html
    assert _mangel(_lauf(node_exe, tmp_path, kaputt))


def test_aufruf_beim_start(index_html):
    assert index_html.count("try{_sqLieferKennwortFailedPurge();}catch(_){}") == 1
    i = index_html.index("try{_sqKennwortPurge();}catch(_){}")
    assert index_html.index("try{_sqLieferKennwortFailedPurge();}catch(_){}") > i
    assert re.search(r"ODB\.(load|set)\(\s*\"syncQueue\"", funktion(index_html, "_sqLieferKennwortFailedPurge")) is None
