# -*- coding: utf-8 -*-
"""v3.9.1135 - Projekt > Zeiten: Kacheln folgen der gewaehlten KW (A55 M4, GF 28./29.11.2026 Punkt 2).

Vorher (bis 3.9.1134) rechneten "Stunden gesamt", "Eintraege", "Arbeitstage" und "Monteure" ueber ALLE
Eintraege des Projekts, obwohl sie direkt unter den KW-Pfeilen stehen. Jetzt: _vzKwKacheln(pe, tage) mit
den ISO-Tagen der gezeigten KW; "Projekt gesamt" steht klein unter der Stunden-Kachel.

Attrappe: Eintraege in zwei KW (KW 48 und KW 49 2026), zwei Monteure.

Gegenproben (28.11.2026 ausgefuehrt):
  1) EPK_GEGENPROBE_INDEX=<git show db2dc06:index.html> -> die beiden KW-Tests rot (Helfer fehlt, Kacheln zeigen
     pe.length/totalH); der dritte Test sichert nur Unveraendertes (Monteur-Filter) und ist dort gruen.
  2) Helfer so verfaelscht, dass er die KW-Menge ignoriert (`if(!set[dt])return;` entfernt) -> test_nur_die_gezeigte_kw rot.
"""
import io
import json
import os
import re
import subprocess

import pytest

_REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


@pytest.fixture(scope="module")
def src():
    p = os.environ.get("EPK_GEGENPROBE_INDEX") or os.path.join(_REPO, "index.html")
    return io.open(p, encoding="utf-8").read()


def _helfer(src):
    a = src.index("function _vzKwKacheln(pe,tage){")
    b = src.index("function VZeit(", a)
    return src[a:b]


PE = [
    {"datum": "2026-11-23", "stunden": 8.5, "worker": "w1"},   # KW 48 Mo
    {"datum": "2026-11-24", "stunden": 4.25, "worker": "w2"},  # KW 48 Di
    {"datum": "2026-11-24", "stunden": 1.5, "worker": "w1"},   # KW 48 Di
    {"date": "2026-12-01T00:00:00", "hours": 6, "w": "w1"},   # KW 49 Di
    {"datum": "2026-12-02", "stunden": 3, "worker": "w3"},     # KW 49 Mi
    {"datum": "", "stunden": 2, "worker": "w1"},               # ohne Datum
]
KW48 = ["2026-11-%02d" % d for d in range(23, 30)]
KW49 = ["2026-11-30"] + ["2026-12-%02d" % d for d in range(1, 7)]


def _lauf(node_exe, src, tage):
    js = _helfer(src) + "\nconsole.log(JSON.stringify(_vzKwKacheln(%s,%s)));" % (json.dumps(PE), json.dumps(tage))
    r = subprocess.run([node_exe, "-e", js], capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout.strip().splitlines()[-1])


def test_nur_die_gezeigte_kw(node_exe, src):
    assert _lauf(node_exe, src, KW48) == {"stunden": 14.25, "eintraege": 3, "tage": 2, "monteure": 2}
    assert _lauf(node_exe, src, KW49) == {"stunden": 9, "eintraege": 2, "tage": 2, "monteure": 2}
    assert _lauf(node_exe, src, []) == {"stunden": 0, "eintraege": 0, "tage": 0, "monteure": 0}


def test_kacheln_lesen_den_kw_wert(src):
    a = src.index("function VZeit(")
    b = src.index("/* Worker filter */", a)
    k = src[a:b]
    assert "const _vzKw=_vzKwKacheln(pe,DAYS.map((_,i)=>isoDate(i)));" in k
    kach = k[k.index("/* KPIs */"):]
    assert 'fmtStd(_vzKw.stunden), " h"' in kach
    assert "_vzKw.eintraege" in kach and "_vzKw.tage" in kach and "_vzKw.monteure" in kach
    assert '"Stunden KW ", String(calKw).padStart(2,"0")' in kach
    # die alten Gesamtwerte stehen nicht mehr als Kachelwert da
    assert "pe.length))" not in kach and "uniqueDays))" not in kach and "Object.keys(byWorker).length))" not in kach
    assert '"Projekt gesamt: ", fmtStd(totalH), " h"' in kach


def test_monteur_filter_bleibt_auf_dem_ganzen_projekt(src):
    a = src.index("function VZeit(")
    k = src[a:src.index("/* Worker filter */", a) + 300]
    assert "const byWorker={};pe.forEach(" in k
    assert "Object.keys(byWorker).length>1&&React.createElement('div'" in k
