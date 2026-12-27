# -*- coding: utf-8 -*-
"""Gemeinsamer Pruefstand fuer die Werkzeug-Punkte v3.9.1180 (Verlauf, Kalibrier-Erinnerung,
Uebernahme, Bestandspruefung).

Alles laeuft gegen den ECHTEN Code aus index.html: der Helferblock (var _WZ_DB ... @WZ1180-ENDE)
und einzelne Zeilen der WerkzeugView werden woertlich geschnitten und in Node ausgefuehrt.
Nur die Datenbank (_sbGet/_sbInsertIfAbsent/_sbUpsert/_sbGetOrder) ist eine Attrappe - mit
denselben Antworten wie PostgREST: 404 + PGRST205 fuer eine fehlende Tabelle, ON CONFLICT DO
NOTHING fuer _sbInsertIfAbsent, merge-duplicates fuer _sbUpsert, Zeilenschutz (abgeschlossen)
als HTTP403/42501.
"""
import json
import subprocess

from _hilfen import funktion


def helfer_block(index_html):
    a = index_html.index("var _WZ_DB={verlauf:null,bp:null};")
    b = index_html.index("/* @WZ1180-ENDE", a)
    return index_html[a:b]


def zeile(index_html, anfang):
    """Die ganze Zeile, die mit `anfang` beginnt (genau eine)."""
    zeilen = [z.rstrip("\r") for z in index_html.split("\n") if z.startswith(anfang)]
    assert len(zeilen) == 1, (anfang, len(zeilen))
    return zeilen[0]


def schnitt(index_html, start, ende):
    a = index_html.index(start)
    b = index_html.index(ende, a) + len(ende)
    return index_html[a:b]


def grund(index_html, heute="2026-12-26"):
    """Werkzeug-Grundlagen aus dem echten Code + feste Uhr fuer td2()."""
    return "\n".join([
        "var window={__t:[]};window.__toast=function(m,k){window.__t.push(String(m));};",
        "var TIME_DAY=24*60*60*1000;",
        zeile(index_html, "const _ymd=d=>"),
        "const td2=()=>%s;" % json.dumps(heute),
        funktion(index_html, "_isValidKalibDate"),
        funktion(index_html, "_wzKalibFaellig"),
        funktion(index_html, "_optionalChain"),
        funktion(index_html, "_rlsLeer"),
        "window.EV=[];window.dispatchEvent=function(e){window.EV.push(e);};function CustomEvent(n,o){this.type=n;this.detail=o&&o.detail;}",
    ]) + "\n"


DB_ATTRAPPE = r"""
var DB={wz_verlauf:[],werkzeuge:{},wz_bestandspruefung:{}};var FEHLT={};var NETZ=null;var CALLS=[];
function _fehltErr(t){return new Error('HTTP404 {"code":"PGRST205","details":null,"hint":null,"message":"Could not find the table \'public.'+t+'\' in the schema cache"}');}
async function _sbInsertIfAbsent(t,row){CALLS.push(["ins",t,row.id]);if(NETZ)throw new Error(NETZ);if(FEHLT[t])throw _fehltErr(t);
  if(!DB[t].some(function(r){return r.id===row.id;}))DB[t].push(JSON.parse(JSON.stringify(row)));return {ok:1};}
async function _sbUpsert(t,rows,minimal){CALLS.push(["ups",t,rows.map(function(r){return r.id;})]);if(NETZ)throw new Error(NETZ);if(FEHLT[t])throw _fehltErr(t);
  rows.forEach(function(r){var alt=DB[t][r.id];if(alt&&alt.abgeschlossen_am){throw new Error('HTTP403 {"code":"42501","message":"new row violates row-level security policy (USING expression) for table \"'+t+'\""}');}DB[t][r.id]=JSON.parse(JSON.stringify(Object.assign({},alt||{},r)));});return {ok:1};}
async function _sbGet(t,f){CALLS.push(["get",t,f]);if(NETZ)throw new Error(NETZ);if(FEHLT[t])throw _fehltErr(t);
  var m=/id=eq\.([^&]+)/.exec(f||"");var id=m?decodeURIComponent(m[1]):null;
  if(t==="werkzeuge"){var r=DB.werkzeuge[id];return r?[JSON.parse(JSON.stringify(r))]:[];}
  if(t==="wz_bestandspruefung"){if(id){var b=DB.wz_bestandspruefung[id];return b?[b]:[];}return Object.keys(DB.wz_bestandspruefung).map(function(k){return DB.wz_bestandspruefung[k];});}
  return [];}
async function _sbGetOrder(t,o,f){CALLS.push(["getord",t,f]);if(NETZ)throw new Error(NETZ);if(FEHLT[t])throw _fehltErr(t);
  var rows=(DB[t]||[]).slice();var m=/werkzeug_id=eq\.([^&]+)/.exec(f||"");if(m){var id=decodeURIComponent(m[1]);rows=rows.filter(function(r){return r.werkzeug_id===id;});}
  return rows.sort(function(a,b){return Date.parse(a.zeitpunkt)-Date.parse(b.zeitpunkt);});}
"""


def node_json(node_exe, tmp_path, code, name):
    p = tmp_path / name
    p.write_text(code, encoding="utf-8")
    r = subprocess.run([node_exe, str(p)], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, (r.stdout or "") + (r.stderr or "")
    letzte = [z for z in r.stdout.splitlines() if z.strip()][-1]
    return json.loads(letzte)
