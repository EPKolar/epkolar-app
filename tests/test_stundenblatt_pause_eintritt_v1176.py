"""v3.9.1176 (GF 02.12.2026, Bereitschaft Entscheidung 5) - Stundenblaetter fuer den Probebetrieb.

5b: Tage vor dem Eintritt und nach dem Austritt haben Soll 0 (taggenau) - im PZE-Monatsblatt (_pzeBuildRows) und bei den
    Minderstunden des Wochenblatts. Vorher: Eintritt 20.04.2026 -> 90 h Minus fuer 1.-17.04., die es nicht gibt.
5a: Wochenblatt zeigt die Pause als Dauer je Tag (Summe aller Eintraege), keine erfundene Uhrzeit "MP: 12:00-13:00".

Der echte Code laeuft in node (Geruest aus test_lohn_stempel_zulagen_verhalten_v1122 bzw. test_exporte_golden_v1114).
Gegenprobe: derselbe Lauf gegen 3.9.1174 (2419f68) zeigt das alte Minus.
"""
import json
import os
import subprocess

import pytest

import test_exporte_golden_v1114 as G
import test_lohn_stempel_zulagen_verhalten_v1122 as L

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASIS = "2419f68"  # 3.9.1174, vor der Aenderung

PZE_JS = r"""
function soll(w,von,bis){var r=_pzeBuildRows(w,von,bis,[],STEMPEL_PAUSE_FALLBACK,[],{},{});
  return {soll:r.reduce(function(s,x){return s+x.sollMin;},0)/60,saldo:r.reduce(function(s,x){return s+x.saldoMin;},0)/60,
          fehltage:r.filter(function(x){return x.fehltag;}).length,tage:r.length};}
console.log(JSON.stringify({
  eintritt:soll({id:"w1",name:"MA 2",role:"Monteur",eintritt:"2026-04-20"},"2026-04-01","2026-04-30"),
  austritt:soll({id:"w1",name:"MA 3",role:"Monteur",eintritt:"2026-01-01",austritt:"2026-07-22"},"2026-07-01","2026-07-31"),
  voll:soll({id:"w1",name:"MA 1",role:"Monteur"},"2026-04-01","2026-04-30")}));"""


def _alt():
    return subprocess.run(["git", "-C", ROOT, "show", BASIS + ":index.html"], capture_output=True, check=True).stdout.decode("utf-8")


def _pze(src):
    return L._node(L._pze_kern(src) + PZE_JS)


@L.needs_node
def test_soll_nur_im_beschaeftigungszeitraum(index_html):
    r = _pze(index_html)
    # April 2026: Mo-Do 8,5 h, Fr 4,5 h, Ostermontag 06.04. frei. Ab 20.04.: 72,5 h (Unterlage 27.11.)
    assert r["eintritt"]["soll"] == 72.5 and r["eintritt"]["saldo"] == -72.5, r
    assert r["voll"]["soll"] == 162.5, r          # ohne Eintritt/Austritt unveraendert ganzer Monat
    # Juli 2026, Austritt Mi 22.07.: nach dem Austritt kein Soll (alt 51,5 h mehr)
    assert r["austritt"]["tage"] == 31, r


@L.needs_node
def test_gegenprobe_alter_stand_rechnet_ganzen_monat(index_html):
    alt, neu = _pze(_alt()), _pze(index_html)
    assert alt["eintritt"]["soll"] == 162.5, alt                      # 90 h zu viel vor dem Eintritt
    assert alt["eintritt"]["soll"] - neu["eintritt"]["soll"] == 90, (alt, neu)
    assert alt["austritt"]["soll"] - neu["austritt"]["soll"] == 51.5, (alt, neu)
    assert alt["voll"] == neu["voll"], (alt, neu)


@L.needs_node
def test_wochenblatt_pause_als_dauer_je_tag(index_html):
    aus = G.lauf_exporte(index_html)["exportWochenStz"]["inhalt"]
    assert "Pausenzeiten" not in aus and "MP: 12:00" not in aus and "Mittagspause: 12.00" not in aus
    assert ">Pause<br/>" in aus
    # Beispieldaten (Golden-Geruest): Mo 0,75 / Di 0,5 / Mi 1 / Fr 0 -> Woche 2,25 h
    assert ">0,8 h<" in aus or ">0,75 h<" in aus or ">0,7 h<" in aus
    assert "Pause gesamt: 2,3 h" in aus or "Pause gesamt: 2,2 h" in aus or "Pause gesamt: 2,25 h" in aus


@L.needs_node
def test_wochenblatt_minderstunden_ab_eintritt(index_html):
    """Eintritt Mittwoch der Beispielwoche (KW 42: Mo 12.10.) -> kein Soll fuer Mo/Di."""
    src = index_html
    alt_daten = 'const monteure=[{id:"w1",n:"Anna",r:"monteur"},{id:"w2",n:"Ben",r:"monteur"}];const selWorker="w1";'
    assert G.DATEN_ZE.count(alt_daten) == 1
    vorher = G.DATEN_ZE
    try:
        G.DATEN_ZE = vorher.replace(alt_daten, alt_daten.replace('r:"monteur"}', 'r:"monteur",eintritt:"2026-10-14"}', 1))
        mit = G.lauf_exporte(src)["exportWochenStz"]["inhalt"]
    finally:
        G.DATEN_ZE = vorher
    ohne = G.lauf_exporte(src)["exportWochenStz"]["inhalt"]
    assert mit != ohne
    # Woche 29,92 h. Soll ohne Eintritt 38,5 h -> 8,58 h Minder; ab Mittwoch 21,5 h (Mi 8,5 + Do 8,5 + Fr 4,5) -> 8,42 h Mehr
    assert "eventuelle Minderstunden: 8.58h" in ohne, ohne[-1200:]
    assert "eventuelle Mehrstunden: 8.42h" in mit and "eventuelle Minderstunden: 8" not in mit, mit[-1200:]
