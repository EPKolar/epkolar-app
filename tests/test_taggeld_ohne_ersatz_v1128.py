# -*- coding: utf-8 -*-
"""v3.9.1128 - Taggeld (Entfernungszulage klein) ohne Ersatzwert.

Sebastian 27.11.2026: "Ist kein Satz hinterlegt, zeigt die App eine klare Meldung ('Kein Zulagensatz
hinterlegt – bitte Büro verständigen') und rechnet NICHT mit einem Ersatzwert."

Vorher (bis d4ec61e) lieferte _kvTaggeldTag(7,{}) den festen Alt-Satz 11,71 (Satz 2025, falsch).
Jetzt: null = Satz fehlt; _kvZulagenMonat gibt taggeldSum null + satzFehlt true zurueck.

Mit hinterlegtem Satz muss alles BYTE-GLEICH bleiben. Die SOLL-Werte unten sind am Stand d4ec61e
(vor der Aenderung) mit node gemessen, nicht ausgedacht.

Gegenprobe (27.11. ausgefuehrt): Rueckfall 11.71 in _kvTaggeldTag wieder eingesetzt -> dieser Test ROT;
Datei md5-gleich zurueckgesetzt -> GRUEN.
"""
import json
import shutil
import subprocess

import pytest

NODE = shutil.which("node")
needs_node = pytest.mark.skipif(not NODE, reason="node fehlt")

MELDUNG = "Kein Zulagensatz hinterlegt \u2013 bitte B\u00fcro verst\u00e4ndigen"


def _kern(src):
    a = src.index("const KV_RULES_FALLBACK={")
    b = src.index("\n};", a) + 3
    k = src.index("//@KV-ZULAGEN-START")
    e = src.index("//@KV-ZULAGEN-END")
    return "var window={};\n" + src[a:b] + "\n" + src[k:e] + "\n"


def _node(js):
    r = subprocess.run([NODE, "-e", js], capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, (r.stdout or "") + (r.stderr or "")
    return json.loads(r.stdout.strip().splitlines()[-1])


# Gemessen an d4ec61e (vor v3.9.1128): 5h59, 6h, knapp ueber 6h, 7h, 10h, 11h, 11,01h, 12h, 0, negativ, null
SOLL_TAG = [0, 0, 11.94, 11.94, 11.94, 11.94, 30, 30, 0, 0, 0]
SOLL_MONAT = {
    "m1": {"tage6": 1, "tage11": 0, "taggeldSum": 11.94},
    "m16": {"tage6": 16, "tage11": 0, "taggeldSum": 191.04},
    "mMix": {"tage6": 3, "tage11": 1, "taggeldSum": 65.82},
    "mLeer": {"tage6": 0, "tage11": 0, "taggeldSum": 0},
    "mNull": {"tage6": 0, "tage11": 0, "taggeldSum": 0},
}

_FAELLE = r"""
var H=[5+59/60,6,6.0001,7,10,11,11.01,12,0,-1,null];
function lauf(R){return {tag:H.map(function(x){return _kvTaggeldTag(x,R)}),
 m1:_kvZulagenMonat([7],[],R),
 m16:_kvZulagenMonat([7.5,7.5,7.5,7.5,7.5,7.5,7.5,7.5,7.5,7.5,7.5,7.5,7.5,7.5,7.5,7.5],0,R),
 mMix:_kvZulagenMonat([5+59/60,6,7,10,11.5,0,null,8],0,R),
 mLeer:_kvZulagenMonat([],0,R), mNull:_kvZulagenMonat(null,0,R)};}
"""


@needs_node
def test_mit_satz_byte_gleich_wie_vorher(index_html):
    js = _kern(index_html) + _FAELLE + (
        "console.log(JSON.stringify({kv:lauf(KV_RULES_FALLBACK),nur:lauf({taggeldAb6h:11.94}),"
        "kvRoh:JSON.stringify(lauf(KV_RULES_FALLBACK))}));")
    r = _node(js)
    for k in ("kv", "nur"):
        assert r[k]["tag"] == SOLL_TAG, (k, r[k]["tag"])
        for name, soll in SOLL_MONAT.items():
            assert r[k][name] == soll, (k, name, r[k][name])
    # byte-gleich: keine zusaetzlichen Schluessel (satzFehlt nur, wenn der Satz fehlt), gleiche Reihenfolge
    assert '"satzFehlt"' not in r["kvRoh"], r["kvRoh"]
    assert r["kvRoh"].startswith('{"tag":[0,0,11.94,11.94,11.94,11.94,30,30,0,0,0],"m1":{"tage6":1,"tage11":0,"taggeldSum":11.94}'), r["kvRoh"]


@needs_node
def test_ohne_satz_kein_betrag(index_html):
    js = _kern(index_html) + r"""
console.log(JSON.stringify({
  t7:_kvTaggeldTag(7,{}), t7n:_kvTaggeldTag(7,null), t7u:_kvTaggeldTag(7,{taggeldAb6h:undefined}),
  t7nul:_kvTaggeldTag(7,{taggeldAb6h:null}), t559:_kvTaggeldTag(5+59/60,{}), t6:_kvTaggeldTag(6,{}),
  t12:_kvTaggeldTag(12,{}),
  m7:_kvZulagenMonat([7],[],null), mMehr:_kvZulagenMonat([5,7,10,12],0,{}),
  mKurz:_kvZulagenMonat([5,6],0,{}),
  null0:_kvTaggeldTag(7,{taggeldAb6h:0}),
  meldung:KV_SATZ_FEHLT_MELDUNG
}));"""
    r = _node(js)
    for k in ("t7", "t7n", "t7u", "t7nul"):
        assert r[k] is None, (k, r[k])            # kein 11,71, kein 11,94 - gar kein Betrag
    assert r["t559"] == 0 and r["t6"] == 0, r      # unter/gleich 6 h: wie bisher 0 (kein Satz noetig)
    assert r["t12"] == 30, r                      # >11 h-Stufe unveraendert (nicht Teil des Auftrags)
    assert r["m7"] == {"tage6": 1, "tage11": 0, "taggeldSum": None, "satzFehlt": True}, r["m7"]
    assert r["mMehr"] == {"tage6": 2, "tage11": 1, "taggeldSum": None, "satzFehlt": True}, r["mMehr"]
    assert r["mKurz"] == {"tage6": 0, "tage11": 0, "taggeldSum": 0}, r["mKurz"]  # kein Tag >6h -> nichts fehlt
    assert r["null0"] == 0, r                     # 0 ist ein hinterlegter Wert, kein fehlender Satz
    assert r["meldung"] == MELDUNG, r["meldung"]


def test_kein_fester_rueckfall_mehr_im_quelltext(index_html):
    a = index_html.index("function _kvTaggeldTag(")
    rumpf = index_html[a:index_html.index("\n}", a)]
    assert "11.71" not in rumpf and "11.94" not in rumpf, rumpf
    assert "r.taggeldAb6h:null;" in rumpf, rumpf


def test_meldung_im_zulagenbericht(index_html):
    a = index_html.index("function KVZulagenReport(")
    rumpf = index_html[a:index_html.index("\nfunction ", a + 10)]
    assert "const _ezSatzFehlt=(_kvTaggeldTag(7,kv)===null);" in rumpf
    assert "_ezSatzFehlt?h('div',{role:'alert','data-ez-satz-fehlt':'1'" in rumpf
    assert "KV_SATZ_FEHLT_MELDUNG):null" in rumpf
    assert ("var KV_SATZ_FEHLT_MELDUNG='" + MELDUNG + "';") in index_html
