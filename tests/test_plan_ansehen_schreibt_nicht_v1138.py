# -*- coding: utf-8 -*-
"""v3.9.1138 - Plan-Betrachter: Ansehen schreibt nichts mehr (A55 Z2, GF 28./29.11.2026 Punkt 5).

Bis 3.9.1137 schickte PlanViewerCanvas beim blossen Ansehen eines PDF-Plans mit intrinsic_w=null fuer JEDE Rolle
`PUT /api/plans/{id}` {page_count,intrinsic_w,intrinsic_h} - bei jedem neuen Rendern erneut, bei mehrseitigen PDFs
mit den Massen der gerade gezeigten Seite. Den Wert liest sonst niemand. Jetzt: der Rueckschrieb ist entfernt.
Bestehende Werte bleiben unveraendert (kein Schreibweg, keine Migration). Messung vorher: 1 Plan, 0 falsche Masse.

test_ansehen_sendet_kein_put: JEDER useEffect-Rumpf aus PlanViewerCanvas laeuft in node mit Attrappen (PDF-Plan,
intrinsic_w=null, page_count=null, Laden fertig, pageDims gesetzt) - dreimal (Seite 1 -> 2 -> 1). Gezaehlt werden
SQ.push-Aufrufe auf /api/plans/. Erwartet 0.

Gegenprobe (28.11.2026 ausgefuehrt): EPK_GEGENPROBE_INDEX=<Stand 3.9.1137> -> 3 PUTs, Test ROT.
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
    return io.open(p, encoding="utf-8", newline="").read()


def _effekte(fn):
    """Alle Rumpf-Funktionen von _react.useEffect.call(void 0, <fn>, [deps]) im Komponententext."""
    out = []
    for m in re.finditer(r"_react\.useEffect\.call\(void 0, ", fn):
        i = m.end()
        # Pfeilfunktion bis zur passenden schliessenden Klammer des Rumpfs
        j = fn.index("{", i)
        tiefe = 0
        k = j
        while k < len(fn):
            c = fn[k]
            if c == "{":
                tiefe += 1
            elif c == "}":
                tiefe -= 1
                if tiefe == 0:
                    break
            k += 1
        out.append(fn[i:k + 1])
    return out


def test_ansehen_sendet_kein_put(node_exe, src):
    comp = _extract_fn(src, "PlanViewerCanvas")
    assert comp and len(comp) > 5000
    eff = _effekte(comp)
    assert len(eff) >= 3, len(eff)
    js = r"""
var PUTS=[];var SQ={push:function(x){if(String(x.url||"").indexOf("/api/plans/")===0)PUTS.push(x);}};
var window={};var document={};
var plan={id:"pl1",is_pdf:true,isPdf:true,intrinsic_w:null,intrinsic_h:null,page_count:null,width:1200,height:850};
var _isPdf=true, loading=false, pageCount=2, scale=1, _pdfReady=true;
var pageDims={baseWidth:1684,baseHeight:1191,width:1684,height:1191};
var EFF=[""" + ",\n".join(eff) + r"""];
[1,2,1].forEach(function(pageNum){EFF.forEach(function(f){try{var r=f();if(typeof r==="function"){try{r();}catch(_e){}}}catch(_e){}});});
process.stdout.write(JSON.stringify(PUTS));
"""
    r = subprocess.run([node_exe, "-e", js], capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout) == [], r.stdout


def test_kein_schreibweg_fuer_masse(src):
    comp = _extract_fn(src, "PlanViewerCanvas")
    assert "SQ.push" not in comp
    # im ganzen Code: intrinsic_* wird nur noch im Ladeabbild durchgereicht, nirgends geschrieben
    lade = src.index("intrinsic_w:p.intrinsic_w!=null?p.intrinsic_w:null,")
    zeile = (src.rfind("\n", 0, lade), src.find("\n", lade))
    stellen = [m.start() for m in re.finditer(r"intrinsic_w\s*:", src)]
    ausserhalb = [i for i in stellen if not (zeile[0] < i < zeile[1])]
    assert stellen and not ausserhalb, src[ausserhalb[0] - 200:ausserhalb[0] + 80] if ausserhalb else "keine Stelle"
