"""v3.8.85 Agent X: AS-Edit Polish (Time-Input + Signature-Grid) regressions."""
import re
from pathlib import Path

INDEX = Path(__file__).parent.parent / 'index.html'


def test_time_input_mobile_full_width():
    """X: Termin-Uhrzeit am Handy (Bestaetigt + Vorschlag).

    v3.9.1136 (A55 M5, GF 28./29.11.2026 Punkt 3, nur Layout): die Uhrzeit war am Handy 100 % breit, steht aber
    NEBEN dem Datum (display:flex) und drueckte das Datum auf seine Mindestbreite (gemessen 150 px). Jetzt feste
    110 px + flexShrink:0, das Datum bekommt den Rest. Der alte Pin (2x width:isMob?"100%":90) ist damit bewusst
    umgekehrt; Werte/Schreibweg belegt tests/test_as_termin_layout_v1136.py.
    """
    text = INDEX.read_text(encoding='utf-8')
    neu = re.findall(r'width:isMob\?110:90,flexShrink:0', text)
    assert len(neu) >= 2, f'AS-Termin-Uhrzeit: 2x width:isMob?110:90,flexShrink:0 erwartet, gefunden {len(neu)}'
    alt = re.findall(r'width\s*:\s*isMob\s*\?\s*"100%"\s*:\s*90', text)
    assert len(alt) == 0, f'alte Handy-Vollbreite der Uhrzeit noch {len(alt)}x da'


def test_signature_grid_mobile_stack():
    """X: SignaturePad-Grid muss auf Mobile single-column stacken."""
    text = INDEX.read_text(encoding='utf-8')
    pattern = r'gridTemplateColumns\s*:\s*isMob\s*\?\s*"1fr"\s*:\s*"1fr 1fr"'
    # Verifiziere im SignaturePad-Kontext (nahes Umfeld muss SignaturePad oder
    # Signatur enthalten)
    found = False
    for m in re.finditer(pattern, text):
        window = text[max(0, m.start() - 800): m.end() + 800]
        if 'SignaturePad' in window or 'ignatur' in window:
            found = True
            break
    assert found, (
        'v3.8.85 Polish-X Regression: SignaturePad-Grid braucht '
        'gridTemplateColumns:isMob?"1fr":"1fr 1fr" (Mobile-Stack).'
    )
