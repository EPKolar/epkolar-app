# -*- coding: utf-8 -*-
"""3.9.1158 N12 (A55-Massivtest 29.11.2026, bestaetigt in epk-a55-massiv-befunde-geprueft-2026-11-29.md):
1) "Letzter Sync" stand beim ersten Zeichnen schon auf "jetzt" - auch offline, bevor irgendetwas geladen war.
2) Glocke (orange) und Sync-Knopf (blau) waren nicht CI.
Gegenprobe: dieselben Pruefungen gegen den Stand vor 1158 (git 7fbd863) muessen rot sein.
"""
import os
import re
import subprocess

import pytest

HIER = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HIER)


def _app():
    with open(os.path.join(REPO, "index.html"), encoding="utf-8") as f:
        return f.read()


def _alt():
    try:
        return subprocess.run(["git", "-C", REPO, "show", "7fbd863:index.html"], capture_output=True,
                              encoding="utf-8", errors="replace", check=True).stdout
    except Exception:
        pytest.skip("Altstand 7fbd863 nicht im Repo")


def _startzustand(t):
    m = re.search(r"const \[syncStatus,setSyncStatus\]=_react\.useState\.call\(void 0, \{([^}]*)\}", t)
    assert m, "Startzustand syncStatus nicht gefunden"
    return m.group(1)


def _knopf(t, anker):
    i = t.index(anker)
    return t[i:i + 700]


def pruefe(t):
    fehler = []
    st = _startzustand(t)
    if 'lastSync:""' not in st:
        fehler.append("Startwert lastSync ist nicht leer: " + st[:120])
    if "td2()" in st or "toTimeString" in st:
        fehler.append("Startwert behauptet einen Abgleich (td2/toTimeString)")
    for anker in ("onClick: ()=>{refreshPendingDetail();setShowSyncPanel(!showSyncPanel);}",
                  "onClick: ()=>setShowNotifPanel(!showNotifPanel)"):
        k = _knopf(t, anker)
        if "rgba(249,115,22" in k or "rgba(14,165,233" in k:
            fehler.append("Knopf nicht CI: " + anker[:40])
    if '"Letzter Sync: "+_datumDE(syncStatus.lastSync)+(navigator.onLine' in t:
        fehler.append("Kopf-Titel ohne Fall 'noch nicht abgeglichen'")
    if t.count('"Noch nicht abgeglichen"') < 2:
        fehler.append("Text 'Noch nicht abgeglichen' fehlt in Kopf oder Sync-Knopf")
    return fehler


def test_sync_anzeige_ehrlich_und_ci():
    assert pruefe(_app()) == []


def test_gegenprobe_altstand_rot():
    assert len(pruefe(_alt())) >= 3


def test_anzeige_haengt_weiter_am_wert():
    t = _app()
    # Die Zeilen "Letzter Sync" im Fenster erscheinen nur mit Wert (unveraendert seit vor 1158)
    assert t.count('syncStatus.lastSync&&React.createElement(') >= 2
    # Gesetzt wird weiter nach Erstladen und doSync
    assert t.count("setSyncStatus(p=>({...p,") >= 2 and t.count("lastSync:(()=>{const d=new Date();") >= 2
