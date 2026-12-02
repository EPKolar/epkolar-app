"""v3.9.1172 - Die Unterschrift des Geschaeftsfuehrers wird nicht mehr ausgeliefert (GF 02.12.).

Bis 3.9.1170 lag sie als Bild (const SIG_GF, data:image/jpeg) in der oeffentlichen index.html. Kuenftig kommt
sie vom Server und nur fuer berechtigte Rollen; bis dahin ist die Bescheinigung lenkfreier Tage mit Meldung
abgeschaltet. Gegenprobe: im Stand 3.9.1170 (a4aba89) MUSS der Test die Unterschrift finden.
"""
import os
import re
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASIS = "a4aba89"  # 3.9.1170, Unterschrift noch drin
ERLAUBTE_BILDER = {"LOGO_SM", "LOGO_MD"}  # Firmenlogo, oeffentlich gewollt


def _lesen():
    with open(os.path.join(ROOT, "index.html"), encoding="utf-8") as f:
        return f.read()


def _eingebettete_bilder(s):
    """Name der Konstante je eingebettetem Bild (data:image ... base64 mit mehr als 500 Zeichen)."""
    namen = []
    for m in re.finditer(r"data:image/[a-z+]+;base64,[A-Za-z0-9+/=]{500,}", s):
        kopf = s[max(0, m.start() - 80):m.start()]
        k = re.search(r"const\s+([A-Za-z_][A-Za-z0-9_]*)\s*=\s*[\"'`]$", kopf)
        namen.append(k.group(1) if k else "?")
    return namen


def test_keine_unterschrift_in_der_auslieferung():
    s = _lesen()
    assert "SIG_GF" not in s
    assert set(_eingebettete_bilder(s)) <= ERLAUBTE_BILDER, _eingebettete_bilder(s)


def test_gegenprobe_alter_stand_hatte_die_unterschrift():
    alt = subprocess.run(["git", "-C", ROOT, "show", BASIS + ":index.html"], capture_output=True, check=True).stdout.decode("utf-8")
    assert "SIG_GF" in _eingebettete_bilder(alt)
    assert not set(_eingebettete_bilder(alt)) <= ERLAUBTE_BILDER


def test_bescheinigung_abgeschaltet_mit_meldung():
    s = _lesen()
    assert 'const _BESCH_AUS="Bescheinigung lenkfreier Tage vorübergehend abgeschaltet' in s
    # Riegel sitzt VOR dem einzigen Aufruf, nichts wird gedruckt oder in den Verlauf geschrieben
    aufrufe = [m.start() for m in re.finditer(r"genBescheinigung\(beschForm", s)]
    assert len(aufrufe) == 1
    davor = s[aufrufe[0] - 120:aufrufe[0]]
    assert 'if(_BESCH_AUS){_showToast(_BESCH_AUS,"warn",9000);return;}' in davor
