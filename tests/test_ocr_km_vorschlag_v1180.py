# -*- coding: utf-8 -*-
"""v3.9.1180 Kilometerstand beim Tanken besser erkennen (Auftrag Kilometer).

Neue Lesefaelle (Zahl ueber der Bezeichnung, 123,456, 1 2 3 4 5 6, O statt 0, K1LOMETERSTAND,
Zaehlerstand, Tacho mit Zehntel, Zahl auf zwei Zeilen) und keine 1 mehr als km-Stand ohne
Vorstand. Geprueft wird logic.ts (Edge Function) UND die App-Abschrift (@OCR-KM) auf
denselben 26 erfundenen Proben plus Gegenproben: beide muessen gleich ausgehen.
"""
import json
import os
import subprocess

import pytest

from conftest import EPK_TEST_TIMEOUT

WURZEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOGIC = os.path.join(WURZEL, "supabase", "functions", "ocr_tankbeleg", "logic.ts")
INDEX_HTML = os.path.join(WURZEL, "index.html")

F = "DIESEL 45,32 L\nPREIS/L 1,789 EUR\nSUMME 81,08 EUR\n14.11.2026 10:37\nBELEG-NR 004711"
PROBEN = [
    ("B1", "123456\nKILOMETERSTAND\n" + F, 123000, "beleg", "123456"),
    ("B2", "KM-STAND: 123,456\n" + F, 123000, "beleg", "123456"),
    ("B3", "KM-STAND: 12O456\n" + F, 120000, "beleg", "120456"),
    ("B4", "KM-STAND: 1 2 3 4 5 6\n" + F, 123000, "beleg", "123456"),
    ("B5", "KM-ST. 123456\n" + F, 123000, "beleg", "123456"),
    ("B6", "Km Stand 123456\n" + F, 123000, "beleg", "123456"),
    ("B7", "KMSTAND 123456\n" + F, 123000, "beleg", "123456"),
    ("B8", "KM.: 123456\n" + F, 123000, "beleg", "123456"),
    ("B9", "KM-EINGABE 123456\n" + F, 123000, "beleg", "123456"),
    ("B10", "ZAEHLERSTAND 123456\n" + F, 123000, "beleg", "123456"),
    ("B12", "KILOMETERSTANO 123456\n" + F, 123000, "beleg", "123456"),
    ("B13", "K1LOMETERSTAND 123456\n" + F, 123000, "beleg", "123456"),
    ("B14", "KM-STAND 123456\n" + F, 132456, "beleg", ""),
    ("B15", "KM-STAND 123456 FAHRER 0001\n" + F, 123000, "beleg", "123456"),
    ("B16", "KM 1 123456\n" + F, 0, "beleg", "123456"),
    ("B17", "123456\n" + F, 123000, "beleg", ""),
    ("T1", "123456,7", 123000, "tacho", "123456"),
    ("T2", "1 2 3 4 5 6", 123000, "tacho", "123456"),
    ("T3", "123\n456 km", 123000, "tacho", "123456"),
    ("T4", "123456 km\nTRIP 512\n12:34", 123000, "tacho", "123456"),
    ("T5", "98765\n", 0, "tacho", "98765"),
    ("T6", "123456km", 123000, "tacho", "123456"),
    ("T7", "12O456 km", 120000, "tacho", "120456"),
    ("T8", "145000 km", 120000, "tacho", ""),
    ("T9", "ODO 123456 km\nTRIP A 345.6", 123000, "tacho", "123456"),
    ("G1", "MENGE 45,320 L\nBELEG 123456\n", 123000, "beleg", ""),
    ("G2", "KARTE 1 2 3 4 5 6\nSTAN 123456", 123000, "beleg", ""),
    ("G3", "KM-STAND\nBETRAG 81,08", 80, "beleg", ""),
    ("G4", "123456 BELEG\nKM-STAND", 123000, "beleg", ""),
    ("G5", "1234,5\n345.6 km", 0, "tacho", ""),
]


def _lies(p):
    with open(p, encoding="utf-8") as fh:
        return fh.read().replace("\r\n", "\n")


def _app_block(html):
    a = html.index("/*@OCR-KM-START")
    b = html.index("/*@OCR-KM-END*/")
    return html[a:b]


def _laeufe(node_exe, tmp_path):
    proben = json.dumps([[n, t, vk, a] for (n, t, vk, a, _e) in PROBEN])
    logic_js = tmp_path / "edge.mjs"
    logic_js.write_text(
        "import {kmAusText} from " + json.dumps("file:///" + LOGIC.replace("\\", "/")) + ";\n"
        "const P=" + proben + ";\n"
        "console.log(JSON.stringify(P.map(([n,t,vk,a])=>[n,kmAusText(t,vk,a)])));\n",
        encoding="utf-8")
    app_js = tmp_path / "app.js"
    app_js.write_text(
        "(function(){\n" + _app_block(_lies(INDEX_HTML)).split("*/", 1)[1] + "\n"
        "const P=" + proben + ";\n"
        "console.log(JSON.stringify(P.map(([n,t,vk,a])=>[n,_kmAusText(t,vk,a)])));\n})();\n",
        encoding="utf-8")
    e = subprocess.run([node_exe, "--experimental-strip-types", str(logic_js)], capture_output=True,
                       text=True, encoding="utf-8", timeout=EPK_TEST_TIMEOUT)
    assert e.returncode == 0, e.stderr
    a = subprocess.run([node_exe, str(app_js)], capture_output=True, text=True, encoding="utf-8",
                       timeout=EPK_TEST_TIMEOUT)
    assert a.returncode == 0, a.stderr
    return dict(json.loads(e.stdout.strip().splitlines()[-1])), dict(json.loads(a.stdout.strip().splitlines()[-1]))


def test_edge_und_app_treffen_die_proben(node_exe, tmp_path):
    edge, app = _laeufe(node_exe, tmp_path)
    fehl = []
    for (n, _t, _vk, _a, soll) in PROBEN:
        for wer, erg in (("edge", edge), ("app", app)):
            if erg[n]["km"] != soll:
                fehl.append((wer, n, soll, erg[n]["km"]))
    assert not fehl, fehl


def test_edge_und_app_gleich(node_exe, tmp_path):
    edge, app = _laeufe(node_exe, tmp_path)
    for (n, *_r) in PROBEN:
        assert edge[n] == app[n], (n, edge[n], app[n])


def test_unplausibel_wird_gezeigt(node_exe, tmp_path):
    # B14 (Vorstand hoeher) und T8 (Sprung > 20000): Zahl nicht uebernehmen, aber anzeigen
    edge, app = _laeufe(node_exe, tmp_path)
    for n, z in (("B14", "123456"), ("T8", "145000")):
        assert edge[n]["unplausibel"] == z and app[n]["unplausibel"] == z
