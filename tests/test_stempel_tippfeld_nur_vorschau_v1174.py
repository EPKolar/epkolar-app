"""v3.9.1174 Version T (GF 02.12.): Das Tippfeld "UID (Test ohne Reader)" mit "Buchen" erscheint nur in der
Admin-Vorschau, nicht im Terminal-Betrieb (props.terminal). Vorher konnte am Terminal jeder eine bekannte
Chip-Nummer eintippen und fuer diese Person stempeln.

Der Test rendert StempelTafel nicht, er prueft die Bedingung am einzigen Tippfeld und hat eine Gegenprobe gegen
3.9.1172 (deb8a83), wo das Feld ohne Bedingung steht.
"""
import os
import re
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASIS = "deb8a83"


def _tafel(s):
    a = s.index("function StempelTafel(props){")
    e = s.index("\nfunction ", a + 10)
    return s[a:e]


def _lesen():
    with open(os.path.join(ROOT, "index.html"), encoding="utf-8") as f:
        return f.read()


def test_tippfeld_nur_ohne_terminal():
    s = _lesen()
    t = _tafel(s)
    assert ",!props.terminal&&h('div',{'data-st-tippfeld':\"1\"" in t
    # das Feld und der Buchen-Knopf haengen am bedingten Block
    blk = t[t.index("'data-st-tippfeld'"):]
    blk = blk[:blk.index('"Buchen")') + 9]
    assert 'placeholder:"UID (Test ohne Reader)"' in blk
    assert "_process(String(manual).trim())" in blk


def test_terminal_flag_kommt_an():
    s = _lesen()
    assert "React.createElement(StempelTafel,{monteure:monteure,onLogout:logout,terminal:_isStempelTerminal})" in s


def test_gegenprobe_1172_ohne_bedingung():
    alt = subprocess.run(["git", "-C", ROOT, "show", BASIS + ":index.html"], capture_output=True, check=True).stdout.decode("utf-8")
    t = _tafel(alt)
    assert "data-st-tippfeld" not in t
    i = t.index('placeholder:"UID (Test ohne Reader)"')
    assert "!props.terminal&&h('div'" not in t[max(0, i - 300):i]


def test_scan_weg_unveraendert():
    """Der Leser (Tastatur-Eingabe bis Enter) bleibt im Terminal-Betrieb der Hauptweg."""
    s = _lesen()
    alt = subprocess.run(["git", "-C", ROOT, "show", BASIS + ":index.html"], capture_output=True, check=True).stdout.decode("utf-8")
    neu_t, alt_t = _tafel(s), _tafel(alt)
    def ohne_block(t):
        return re.sub(r"\s*/\* v3\.9\.1174.*?\*/", "", t, flags=re.S).replace("!props.terminal&&h('div',{'data-st-tippfeld':\"1\",", "h('div',{")
    assert ohne_block(neu_t) == alt_t
