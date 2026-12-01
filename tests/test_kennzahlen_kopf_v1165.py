# -*- coding: utf-8 -*-
"""3.9.1165 N7 (A55-Massivtest 29.11.2026, bestaetigt in epk-a55-massiv-befunde-geprueft-2026-11-29.md):
Kopfzeile der Abwesenheiten zeigte dauerhaft "Kennzahlen · mind. 0 ausstehend", solange der Reiter
"Antraege" nie geoeffnet war (antragOffen bleibt null). Jetzt: ungezaehlt und 0 = Teil weglassen,
"mind. N" nur bei N>0. Der Kopftext wird in node mit den echten Ausdruecken der App gebildet.
Gegenprobe: derselbe Test gegen den Stand vor 1165 (git 39a9b17) muss "mind. 0" liefern.
"""
import json
import os
import shutil
import subprocess

import pytest

HIER = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HIER)
ANFANG = '"Kennzahlen · ", '
ENDE = 'Rest ",'


def _app():
    with open(os.path.join(REPO, "index.html"), encoding="utf-8") as f:
        return f.read()


def _alt():
    try:
        return subprocess.run(["git", "-C", REPO, "show", "39a9b17:index.html"], capture_output=True,
                              encoding="utf-8", errors="replace", check=True).stdout
    except Exception:
        pytest.skip("Altstand 39a9b17 nicht im Repo")


def _ausdruck(t):
    assert t.count(ANFANG) == 1, "Kopfzeile Kennzahlen nicht eindeutig"
    i = t.index(ANFANG) + len(ANFANG)
    j = t.index(ENDE, i) + len(ENDE)
    return t[i:j]


def _kopf(t, unklar, gesamt):
    node = shutil.which("node")
    if not node:
        pytest.skip("node fehlt")
    js = ("const pendingUnklar=%s, pendingGesamt=%d;\nprocess.stdout.write(JSON.stringify([%s %s].join('')));"
          % ("true" if unklar else "false", gesamt, json.dumps("Kennzahlen · ") + ",", _ausdruck(t)[:-1]))
    r = subprocess.run([node, "-e", js], capture_output=True, encoding="utf-8", check=True)
    return json.loads(r.stdout)


def test_ungezaehlt_null_ohne_mind_null():
    t = _app()
    assert _kopf(t, True, 0) == "Kennzahlen · Rest "


def test_ungezaehlt_mehr_als_null_mit_mind():
    assert _kopf(_app(), True, 2) == "Kennzahlen · mind. 2 ausstehend · Rest "


def test_gezaehlt_unveraendert():
    t = _app()
    assert _kopf(t, False, 0) == "Kennzahlen · 0 ausstehend · Rest "
    assert _kopf(t, False, 3) == "Kennzahlen · 3 ausstehend · Rest "


def test_gegenprobe_altstand_zeigt_mind_null():
    assert "mind. 0" in _kopf(_alt(), True, 0)
