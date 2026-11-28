# -*- coding: utf-8 -*-
"""v3.9.1134 - Kleine Korrekturen aus dem A55-Bughunt (GF 28./29.11.2026, Punkt 1).

Quelle: C:/repos/epk-a55-befunde-geprueft-2026-11-29.md, Paket "kleine sichere Text- und
Layoutfixes ohne Lohnbezug": M1, M2, M8, M9, M10a, L3, L5, L7, L9, L16, L18, L22, L24, L26.

Jeder Test misst eine Stelle im Quelltext. Gegenprobe: dieselben Tests gegen den Stand
VOR 1134 (c1b1fef) muessen ALLE rot werden:
    EPK_GEGENPROBE_INDEX=<pfad zu git show c1b1fef:index.html> pytest tests/test_a55_kleine_korrekturen_v1134.py
(28.11.2026 ausgefuehrt: 14 von 14 rot; mit dem Stand 1134 14 von 14 gruen.)
"""
import io
import os
import re

import pytest

_REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


@pytest.fixture(scope="module")
def src():
    p = os.environ.get("EPK_GEGENPROBE_INDEX") or os.path.join(_REPO, "index.html")
    return io.open(p, encoding="utf-8").read()


def _zeile(src, anker):
    i = src.index(anker)
    a = src.rfind("\n", 0, i) + 1
    b = src.find("\n", i)
    return src[a:b]


def test_m1_hinweis_nennt_vorhandenen_reiter(src):
    z = _zeile(src, "'data-ze-portal-hinweis':\"1\"")
    assert "› Zeiterfassung\"" not in z, z[-200:]
    m = re.search(r'Büro-Portal › ([^"]+)"', z)
    assert m, z[-200:]
    reiter = re.search(r"const REITER=\[(.*?)\]\.filter", src).group(1)
    assert '"' + m.group(1) + '"' in reiter, (m.group(1), reiter)


def test_m2_update_balken_ci_gruen(src):
    z = _zeile(src, "swUpdate&&syncStatus.connected&&syncStatus.serverOk&&React.createElement('div'")
    assert "#0ea5e9" not in z and "#0284c7" not in z, z[:300]
    assert "#009640" in z, z[:300]


def test_m8_kontingent_handy_werte_in_zweiter_zeile(src):
    z = _zeile(src, "'data-kont-werte':\"1\"")
    assert 'order:3,flexBasis:"100%"' in z, z[:300]
    a = src.index("(isAdmin?_kontNames:_kontNames.filter(n=>n===myMonteurName)).map(m=>")
    zeilen = src[a:a + 6000]
    assert 'flexWrap:isMob?"wrap":undefined' in zeilen
    assert "...(isMob?{order:2}:{})" in zeilen


def test_m9_sigma_legende_nennt_den_monat(src):
    a = src.index("function AbwMonatAlle(")
    b = src.index("\nfunction ", a + 10)
    k = src[a:b]
    assert '"Σ = Abwesenheitstage (Arbeitstage)"' not in k
    assert '"Σ = Abwesenheitstage im "+MO_DE[mo]+' in k


def test_m10a_handy_rollt_zum_detail(src):
    a = src.index("function MitarbeiterView(")
    b = src.index("\nfunction ", a + 10)
    k = src[a:b]
    # Pin nachgezogen 3.9.1142 (A55-Live 1138): der Sprung landete am Geraet zu tief und das Detail war rechts
    # abgeschnitten. Die Huelle traegt jetzt minWidth 0, der Sprung laeuft ueber _maDetSprung (Ziel aus der
    # sichtbaren Oberkante + einmal nachrichten). "Nach dem Tipp zum Detail rollen" bleibt; Browser-Messung:
    # tests/test_folge_1142.py.
    assert "{ref:_maDetRef,'data-ma-detail':\"1\",style:{minWidth:0}}" in k
    m = re.search(r"_react\.useEffect\.call\(void 0, \(\)=>\{if\(!sel\|\|!isMob\)return;const el=_maDetRef\.current;if\(!el\)return;return _maDetSprung\(el\);", k)
    assert m, "kein Sprung zum Detail nach setSel"
    assert "},[sel]);" in k[m.start():m.start() + 400]


def test_l3_wochenbericht_untertitel(src):
    assert "Stunden pro Mitarbeiter & Gewerk" not in src
    assert '" — Stunden pro Gewerk im Wochenüberblick."' in src


def test_l5_wochensummen_brechen_nicht_um(src):
    z = _zeile(src, '"Σ Woche"')
    a = src.index('"Σ Woche"')
    nach = src[a:a + 400]
    assert 'whiteSpace:"nowrap",...UI.zahlen}},fmtStd(weekTotal)," h")' in nach, nach
    vor = src[a - 1200:a]
    assert 'whiteSpace:"nowrap",...UI.zahlen}},dt>0?fmtStd(dt)+" h":"—")' in vor


def test_l7_gps_zaehler_nur_mit_tracker(src):
    z = _zeile(src, "' mit GPS-Ortung'")
    assert "trackerFz.length>0" in z.split("?h('div'")[0], z[:300]


def test_l9_pdf_report_neutral(src):
    z = _zeile(src, '_ikVw("dokument","PDF-Report")')
    m = re.search(r'onClick: genMangelPdf,[^}]*style: \{([^}]*)\}', z)
    assert m, z[:300]
    assert "ef4444" not in m.group(1), m.group(1)


def test_l16_profil_rolle_als_anzeigename(src):
    assert '_pRow("Rolle",curUser.role)' not in src
    assert '_pRow("Rolle",_rolleAnzeige(curUser.role))' in src


def test_l18_km_stand_app_schrift_nowrap(src):
    z = _zeile(src, '_fzDE(+selFz.kmStand,0)+" km":"—"')
    assert 'fontFamily:"monospace",fontSize:20' not in z
    assert 'fontFamily:mono,fontSize:20,fontWeight:800,color:V.acTx,whiteSpace:"nowrap"' in z


def test_l22_plaene_tickets_einzahl(src):
    assert 'plans.length, " Pläne · "' not in src
    assert '_nWort(plans.length,"Plan","Pläne")' in src
    assert '_nWort(stats.total,"Ticket","Tickets")' in src


def test_l24_schreibknoepfe_nur_in_der_planung(src):
    for anker in ("onClick: ()=>setSa(!sa), style: sa?bdS:bpS",
                  "onClick: ()=>copyWeek(_wpVorlageKw)",
                  "onClick: _wpCopyFromPrevWeek,"):
        i = src.index(anker)
        b = src.rfind("React.createElement('button'", 0, i)
        vor = src[b - 160:b]
        assert 'wpView==="planung"' in vor, (anker, vor)


def test_l26_bauprovisorien_kundensuche_klasse(src):
    z = _zeile(src, 'placeholder:"Name, Nummer oder Matchcode…"')
    assert 'className:"epk-suche"' in z, z[:300]
    i = src.index('placeholder:"Name, Nummer oder Matchcode…"')
    davor = src[i - 600:i]
    assert '_ik("suche",16))' not in davor, "eigene Lupe (span) noch da"
