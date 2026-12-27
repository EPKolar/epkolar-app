# -*- coding: utf-8 -*-
"""Stufe 11, die letzte Stufe der Breitenstufen (GF 20.11.2026, "EINE Oberflaeche, drei Breiten-Stufen").

Vorher entschieden App (Kopf/Navigation), HomeView, WeekPlan, ChartBox,
ChefDashboard, AuswertungView und KameraView selbst ueber die Breite
(isMob=ww<BP_MOB). Jetzt fragen alle die gemeinsame Stufe _layoutStufe(w,h).

Nur Darstellung - und in dieser Stufe bewusst OHNE sichtbare Aenderung:
  schmal  = genau die alte Handygrenze (599 Handy, 600 nicht)
  mittel  = wie bisher breit: an keiner der sieben Stellen bringt ein eigener
            Tablet-Zweig klar etwas (Kennzahlen 4/5 Spalten, Zweispalter und
            das 330-px-Diagrammraster passen bei 800 px hochkant bereits;
            die Planung ist eine Tabelle mit Direkt-Aendern und bleibt Tabelle;
            die Navigation hat mit _isTabletNav (600-1199) schon ihren
            Tablet-Zweig).
  breit   = wie bisher.

Benannte Ausnahmen (bleiben eigene Vergleiche, gepinnt):
  App        main-pad scrollPaddingBottom `ww<BP_MOB?` - wortgleich gepinnt in
             tests/test_scan1051_funde_v1053.py (_SP); _isTabletNav=ww>=600&&ww<1200
             ist die Navigationsgrenze (Desktop-Leiste ab 1200), keine Mobilschwelle.
  WeekPlan   _wpEng=ww<760, _wpZeile1 ww>=1200, Klebekopf ww<1200 - Spaltengrenzen
             der Planungstabelle (v3.9.944: dort fest vermessen).
  Auswertung gemeinsamer Seitentitel fontSize:window.innerWidth<BP_MOB?... (gepinnt
             in test_d9_seitenueberschriften_v956 u. a.).

Jeder Riegel mit Umkehrprobe. Rueckbau der Deklaration ergibt origin/main
(v3.9.1078, d1cbd11) byte-gleich - je ganze Komponente.
"""
import hashlib
import io
import json
import os
import re

import pytest

from conftest import run_node_snippet
from _hilfen import nur_code

PFAD = os.path.join(os.path.dirname(__file__), "..", "index.html")
HOEHE = '(typeof window!=="undefined"?window.innerHeight:0)'
KOMM = r"/\* Stufe 11 \(GF 20\.11\.2026\):.*?\*/"

KURZ = {"App": "ap", "HomeView": "hv", "WeekPlan": "wp", "ChartBox": "cb",
        "ChefDashboard": "cd", "AuswertungView": "av"}
NAMEN = list(KURZ) + ["KameraView"]


def _dekl(k):
    return 'const _%sStufe=_layoutStufe(ww,%s);const isMob=_%sStufe==="schmal";' % (k, HOEHE, k)


KA_STUFE = 'const _kaStufe=_layoutStufe(ww,' + HOEHE + ');var stufe=_kaStufe;'
KA_MOB = 'const isMob=_kaStufe==="schmal";'


@pytest.fixture(scope="module")
def roh():
    return io.open(PFAD, encoding="utf-8", newline="").read().replace("\r\n", "\n")


def _teil(src, n):
    if n == "App":
        i = src.index("\n function App(){")
        return src[i:src.index("\n} exports.default = App;", i)]
    i = src.index("\nfunction " + n + "(")
    return src[i:src.index("\nfunction ", i + 5)]


def _stufe_code(src):
    i = src.index("const BP_MOB=600;")
    mob = src[i:i + len("const BP_MOB=600;")]
    j = src.index("const BP_BREIT=")
    k = src.index("function _grobZeiger(", j)
    return mob + "\n" + src[j:k]


# ── Entscheidung: die ECHTEN Deklarationen ausgefuehrt ──────────────────────
def _entscheidung(node_exe, src, faelle):
    fns = []
    for n in NAMEN:
        v = _teil(src, n)
        if n == "KameraView":
            assert v.count(KA_STUFE) == 1 and v.count(KA_MOB) == 1
            fns.append("function KameraView(ww){" + KA_STUFE + KA_MOB + "return [stufe,isMob];}")
        else:
            d = _dekl(KURZ[n])
            assert v.count(d) == 1, n
            fns.append("function %s(ww){%sreturn [_%sStufe,isMob];}" % (n, d, KURZ[n]))
    js = ("var window={innerWidth:0,innerHeight:0};\n" + _stufe_code(src) + "\n" + "\n".join(fns) + "\n"
          "function f(ww,hh){window.innerWidth=ww;window.innerHeight=hh;return ["
          + ",".join(n + "(ww)" for n in NAMEN) + "];}\n"
          "process.stdout.write(JSON.stringify(" + json.dumps(faelle)
          + ".map(function(x){return f(x[0],x[1]);})));")
    return json.loads(run_node_snippet(node_exe, js))


FAELLE = [
    ([384, 832], "schmal", True),
    ([412, 915], "schmal", True),
    ([599, 900], "schmal", True),
    ([600, 900], "mittel", False),
    ([800, 1280], "mittel", False),
    ([1280, 800], "breit", False),
    ([1920, 1080], "breit", False),
]


def test_entscheidung_alle_sieben_gleich_und_wie_vorher(roh, node_exe):
    r = _entscheidung(node_exe, roh, [f for f, _, _ in FAELLE])
    for (f, stufe, mob), zeile in zip(FAELLE, r):
        assert zeile == [[stufe, mob]] * len(NAMEN), (f, zeile)
        # isMob == alte Bedingung ww<BP_MOB
        assert all(z[1] == (f[0] < 600) for z in zeile), f


def test_umkehr_verschobene_handygrenze_waere_rot(roh, node_exe):
    kaputt = roh.replace('if(n<BP_MOB)return "schmal";', 'if(n<=BP_MOB)return "schmal";', 1)
    assert kaputt != roh
    r = _entscheidung(node_exe, kaputt, [[599, 900], [600, 900]])
    assert r != [[["schmal", True]] * len(NAMEN), [["mittel", False]] * len(NAMEN)]


# ── Rueckbau: ganze Komponente byte-gleich mit origin/main ──────────────────
MD5 = {
    "App": "9727dab3d8f76cab9734d76c02175bc8",  # v3.9.1180 (27.12.2026): Werkzeug (Kalibrier-Erinnerung als Effekt nur fuer Admin/PL/Buero statt overdue-Push, Konflikt-Zuhoerer uebernimmt uebernahme_offen) + A6 (Mitarbeiter: Adresse/SV-Nummer nur fuer berechtigte Rollen) - bewusst neu gehasht; Werkzeug allein 86ef0c4d0e0b9bdd6e98196321df1b81, A6 allein e878acd945f3187889f64e307fb0f77e, Riegel test_werkzeug_*_v1180.py und test_workers_personaldaten_a6_v1181.py | vorher 7dad31847cc562f5bd7f19b8987a8fd0 | v3.9.1158 (30.11.2026) A55 N12: syncStatus-Startwert lastSync "" statt Schein-Stempel - bewusst neu gehasht | vorher 57db5e6c | v3.9.1157 (30.11.2026): Abwesenheits-Fehlerblock aus 1152 im doSync HINTER den JP-SELFHEAL-HOOK verschoben (Riegel test_juprowa_selfheal_v755), Zeilen sonst identisch - bewusst neu gehasht | vorher 55864dad: v3.9.1152 Abwesenheit ohne Protokoll (GF 29.11.2026 Punkt a): doSync verwirft absences-Eintraege mit HTTP4xx+ABS_PROTOKOLL sofort nach syncQueueFailed, zeigt ABS_PROTOKOLL_MELDUNG (startFehler-Leiste + Toast) und laedt ueber _frischeZaehler neu; Erfolgs-Toast zaehlt sie nicht mit - bewusst neu gehasht, Riegel+Gegenprobe in test_abs_speichern_fehler_v1152.py; vorher 1d80d77182283b742edba2270cb769a4 | v3.9.1150 Kette: KI-Hilfe-Knopf im Kopf (wie 1140) auf 1146 Versionsmessung - bewusst neu gehasht | vorher bafa0fe1 | v3.9.1146 Versionsmessung (GF 29.11. "2 ja"): ein useEffect ruft _epkVersionMelden("start",curUser) nach dem Anmelden (nur Messzeile activity_log, keine Anzeige) - bewusst neu gehasht, Riegel in test_app_start_v1146.py; vorher 76921819a140537e5ba0d0c7293fcd64 | v3.9.1134 A55 M2 (GF 28./29.11.2026 Punkt 1): Balken "Neue Version" CI-Gruen statt Blau (nur Farbe + Kommentar) - bewusst neu gehasht, Riegel in test_a55_kleine_korrekturen_v1134.py; vorher a787ecb47b67d30e02c9c8f47f968ab6 | v3.9.1126 GF 26.11. eingeklappt: globale Suche ueber _asAuffindbar (abgeschlossene Scheine bleiben auffindbar) - bewusst neu gehasht, Riegel in test_as_monteur_sicht_v1126.py; vorher 2603a7226521fb43903b2aaa2c89097b | v3.9.1126 AS-Sicht Feldrollen: globale Suche liest Scheine ueber _asFuerRolle (Schalter AS_FELD_SICHT, Standard alle = unveraendert) - bewusst neu gehasht, Riegel+Umkehrproben in test_as_monteur_sicht_v1126.py; vorher a8df14c1ef31397a2c9b94c493312445 | v3.9.1121: Such-Beispiel ohne Mitarbeiter-Nachnamen (Knopf "Monteur") - bewusst neu gehasht, Riegel test_keine_echten_namen_v1121.py; Stand 54d5659 ergibt d938211ff23043799f3ff2915c1dea03 | v3.9.1120 Nachtrag: Seed INIT_PROJECTS/MONT entfernt, Meldung leerer Stammtabellen (startFehler-Zustand, _startdatenFehler, Hinweisleiste, Benutzerliste leer) - bewusst neu gehasht, Riegel test_keine_startdaten_schreiben_v1120.py; Stand 7bfb9b6 ergibt den alten Hash ea7cc70ba83322b88cc7af30561f0dea | Monatsfreigabe-Schalter (GF 24.11.2026 abends): App reagiert auf epk-mf-schalter (Reiter/Zaehler ein/aus) - bewusst neu gehasht, Riegel test_mf_schalter_p16.py; vorher c427f9a4af6098850242b7acebd8d0e5 | Monatsfreigabe (GF 24.11.2026, feature/monatsfreigabe, unsichtbar ohne Datenmodell): App - Datenmodell-Pruefung _mfModellPruefen + Zaehler _mfZahlen/Startmeldungen, mf_-Vorgaben in notifPrefs, pushNotif mit Deep-Link, Glocke Object.assign(_typeTab,_mfNotifTab(n)), Navigation _mfNavZahl/_mfNavPunkt, ChefDashboard/BueroPortal bekommen users/pushNotif - bewusst neu gehasht, Riegel test_monatsfreigabe_v1108.py; vorher 72650a9e18bec660c703b0a46b0f03e1 | v3.9.1111 GF 24.11.: TimerBanner-Aufruf und Abmelde-Timerwarnung entfernt (Timer weg) - bewusst neu gehasht; vorher 4e63a3908c4503f071676545905657e2 | v3.9.1106 Meine Stempelzeiten: StundenzettelView bekommt pushNotif (Korrektur anfragen) - bewusst neu gehasht; vorher 226bd719871282beb7dad32c5896aedf | v3.9.1105: BueroPortal-Aufruf (1104) + SW-Guard reg&&reg.update (Rollen) + Nav _navTeilBreit (PWA-Nav) zusammen - einzeln 10bb5304e7710ed20b6dc5510706a286 / 72a41d1fdab929af7d39d5e465d7fc1b / 95b20256b4ece38cec419b194da33036; vorher 2d472f59b05548f46e7b58400e53e0d0
    "HomeView": "0613cfc9ebac3a4e3ee5044e119fba77",  # v3.9.1143 N14 Kachelauswahl mit Ueberschrift und Fertig-Knopf - bewusst neu gehasht | vorher a91bc52e | v3.9.1126 AS-Sicht Feldrollen: _visibleAS ueber _asFuerRolle, AS-Kacheln/Termine/Liste lesen _visibleAS, Status-Kacheln ueber _asFeldStatusVerborgen (Standard alle = unveraendert fuer Feldrollen; Admin/Buero/PL identisch) - bewusst neu gehasht, Riegel+Umkehrproben in test_as_monteur_sicht_v1126.py; vorher 9a746923656eb42af21109ed290ea8e6 | Paket 13 (GF 24.11.2026): Stunden-Anzeige zentral ueber fmtStd (zwei Nachkommastellen) - bewusst neu gehasht (Statistik-Kacheln) - vorher 3d463786b334ef7d5b4f2c25887242c9 | Monatsfreigabe (GF 24.11.2026, feature/monatsfreigabe, unsichtbar ohne Datenmodell): freigegeben zaehlt wie genehmigt als erledigt (_mfErledigt) - Rueckbau dieser Ersetzungen ergibt den alten Hash; vorher 59e15f388697e7cb9a114587f54e691c | v3.9.1104 GF 24.11. (Rollen-Sicht): Feldrollen sehen auf Home nur zugewiesene Projekte (_projSichtbarFuer, gleiche Regel wie Reiter Projekte), Team-Block und Firmen-Tankkosten nur isOps, FinkZeit-Abruf nur mit Recht stunden - bewusst neu gehasht, Riegel+Umkehrprobe in test_rollen_sicht_v1104.py; vorher 52635826687d42ae4a88cee77a70ea1a | 1079: Samsung-Zweig zeigt die Version ueber _verAnzeige (ohne -supabase) - bewusste Aenderung, Pruefsumme nachgezogen | Render-Funde 1096: nur Anzeige - Temperaturfarben der Wetterleiste ueber _lesbar (0 Grad blau 2,54:1) - bewusst neu gehasht; der Altstand 5807fce ergibt den alten Hash c86ca7b03e675361a1d9456b7f24ce52
    "WeekPlan": "0f8089e8278eb3cef973322908022448",  # v3.9.1134 A55 L24 (GF 28./29.11.2026 Punkt 1): Schreibknoepfe (+ Zeile, KW-Vorlage, Vorwoche) nur bei wpView==="planung" - Handler unveraendert, bewusst neu gehasht, Riegel in test_a55_kleine_korrekturen_v1134.py; vorher 0e9be1ede75f8ec46d54b352cb5120f8 | v3.9.1122: Handy-Planungskarte - Tageszellen als Raster 3x2 (data-wp-tage-mobil) statt sechs nebeneinander, Namen am Handy nicht mehr abgeschnitten - bewusst neu gehasht, Riegel+Umkehrprobe in test_planung_namen_mobil_v1122.py; Stand 1f3791c ergibt den alten Hash a342e6c028c12d9b59dd614e3c1fbeae | Render 1089 P3: leere Zeilennummern V.tx statt #555 (1,40 -> 4,45 unter Deckkraft .5) und MA-Uebersicht overflowWrap break-word fuer ein zu langes Einzelwort - bewusste Aenderungen (Riegel in test_render_funde_v1089.py); vorher 33b42034306b2785f38e426cfc688679. Davor: 1085: beide Zweige zusammen - P3 (Chip bricht in mittel um) + A55 Runde 3 (Kennzeichen am Handy umbrechend, Kopf "Mo .. – Sa .."); einzeln 0aab4acb.. bzw. 41fe6254.., ohne beide aee55d9dc37dda2d1c26ccae5970eb0c | Render-Funde 1096: nur Anzeige - Datum im MA-Uebersicht-Kopf weiss auf abgedunkeltem Feld (2,64 -> 5,8:1), Temperaturfarben ueber _lesbar, Zeilen-Deckkraft .5 weg (leere Zeile ueber V.mt) - bewusst neu gehasht; der Altstand 5807fce ergibt den alten Hash 00453227eff2cb358e58a36b28adc694
    "ChartBox": "0c795027cde4f0d474bc7d4f710eeaef",
    "ChefDashboard": "9b1ab6d65f4b274825298d77043cda59",  # Monatsfreigabe-Schalter (GF 24.11.2026 abends): ChefDashboard zeigt MonatsfreigabeSchalter fuer Admin - bewusst neu gehasht, Riegel test_mf_schalter_p16.py; vorher c145087fb50e6c01142bc35998430f32 | Paket 13 (GF 24.11.2026): Stunden-Anzeige zentral ueber fmtStd (zwei Nachkommastellen) - bewusst neu gehasht (Stunden-Kacheln) - vorher 7258eefc39c3f847bf911d64823c8c5c | Monatsfreigabe (GF 24.11.2026, feature/monatsfreigabe, unsichtbar ohne Datenmodell): users-Prop, MonatsfreigabeChef nur role admin + Datenmodell, finkOpen ohne freigegeben - Rueckbau ergibt den alten Hash; vorher 42a07d678c7b02c53c6a23070d460eed | Backlog 1094: Tankkosten-Monat ausgeschrieben (_monatAnz), Karte Gefahrenstoffe wie Navigation - bewusste Anzeige-Aenderung, Riegel+Umkehrprobe in test_backlog_v1094.py; vorher 91da847b0545367d5f82b752b9ab2469 | 1080 A55 (4): topOver ohne Kappung auf 8, Titel 'Kritisch überfällig' ohne 'die ältesten N' - bewusste Aenderung, Pruefsumme nachgezogen (Riegel in test_a55_funde_v1080.py)
    "AuswertungView": "2ae693b7fb4cb3c70870226aaf0a69e2",  # Anzeige 1095 (6): Donut "Werkzeuge nach Status" nennt im Titel die Datum-Faelligkeit (wzKalibDatum ueber _wzKalibFaellig) - bewusste Anzeige-Aenderung, Status-Zaehlung unveraendert; Riegel+Umkehrprobe in test_anzeige_funde_v1095.py; vorher 01ec1e729f29416681c33602bfb3365c | Render-Funde 1096: nur Anzeige - "Keine Daten" V.dm statt #71717a (4,31/3,00:1) - bewusst neu gehasht; der Altstand 5807fce ergibt den alten Hash 5435e24d66b49127102c5550d3a53097
    "KameraView": "2bb2c1041ac987f06f6beafe4bdda3dd",  # v3.9.1101 Hotfix: Anordnung speichern style:bpS statt bpS() (bpS ist ein Objekt, KameraView stuerzte beim Anordnen ab) - bewusst neu gehasht, Riegel test_knopfstil_aufruf_v1101.py; vorher 79de624a31c40fa3c7595dc51d2e7ebb | v3.9.1099 GF 23.11.: Standardansicht Alle statt 2x2 + Anordnung durch den Admin (Zustand ordnen, Liste mit Pfeilen, Knopf Anordnung aendern) - bewusst neu gehasht, Riegel+Umkehrfaelle in test_kamera_anordnung_v1099.py; vorher 473255e66bb76536993ded5fa0b74cb8 | 1088 LNA-Diagnose: Erneut pruefen stoesst den Abruf in der Nutzergeste an (_kamLnaAnstoss), Kachel-Grund lna/lna_frage (Riegel test_kamera_lna_v1088); vorher 2ccebbe69990b2c9c900567a72f7a866
}


def _md5(t):
    return hashlib.md5(t.encode("utf-8")).hexdigest()


def _zurueck(src, n):
    v = _teil(src, n)
    if n == "KameraView":
        assert v.count(KA_STUFE) == 1
        v = v.replace(KA_STUFE, "var stufe=_layoutStufe(ww);", 1)
        m = re.search(re.escape(KA_MOB) + KOMM, v)
        assert m
        return v[:m.start()] + "var isMob=ww<BP_MOB;" + v[m.end():]
    m = re.search(re.escape(_dekl(KURZ[n])) + KOMM, v)
    assert m, "Stufen-Deklaration samt Kommentar nicht gefunden: " + n
    return v[:m.start()] + "const isMob=ww<BP_MOB;" + v[m.end():]


@pytest.mark.parametrize("n", NAMEN)
def test_rueckbau_ergibt_vorher(roh, n):
    assert _md5(_zurueck(roh, n)) == MD5[n]


@pytest.mark.parametrize("n,alt,neu", [
    ("App", "const _isTabletNav=ww>=600&&ww<1200;", "const _isTabletNav=ww>=600&&ww<1100;"),
    ("App", "const _navSicht=isMob?tabs:", "const _navSicht=_apStufe!==\"breit\"?tabs:"),
    ("HomeView", 'gridTemplateColumns:isMob?"repeat(2,1fr)":"repeat(4,1fr)"', 'gridTemplateColumns:isMob?"repeat(2,1fr)":"repeat(3,1fr)"'),
    ("WeekPlan", "const _wpEng=ww<760;", "const _wpEng=ww<800;"),
    ("ChartBox", 'maxWidth:isMob?"none":520', 'maxWidth:isMob?"none":560'),
    ("ChefDashboard", "gridTemplateColumns:isMob?'repeat(2,1fr)':'repeat(5,1fr)'", "gridTemplateColumns:isMob?'repeat(2,1fr)':'repeat(3,1fr)'"),
    ("AuswertungView", 'minmax(330px,1fr)', 'minmax(300px,1fr)'),
    ("KameraView", "var r=_kamRaster(ansicht,aktive.length,isMob);", "var r=_kamRaster(ansicht,aktive.length,stufe!==\"breit\");"),
])
def test_umkehr_jede_aenderung_waere_rot(roh, n, alt, neu):
    v = _teil(roh, n)
    assert v.count(alt) >= 1, (n, alt)
    kaputt = roh.replace(v, v.replace(alt, neu, 1), 1)
    assert _md5(_zurueck(kaputt, n)) != MD5[n]


# ── Abdeckung: keine eigenen Mobilvergleiche mehr, Ausnahmen namentlich ─────
BREITEN = re.compile(r"\bww\s*[<>]=?\s*\w+|\(ww\|\|0\)\s*[<>]|innerWidth\s*[<>]=?\s*\w+|matchMedia\([^)]*\)|userAgent")
AUSNAHMEN = {
    "App": ["ww>=600", "ww<1200", 'matchMedia("(pointer:fine)', "ww<BP_MOB"],
    "HomeView": [],
    "WeekPlan": ["matchMedia(q)", "ww<760", "ww>=1200", "ww<1200"],
    "ChartBox": [],
    "ChefDashboard": [],
    "AuswertungView": ["innerWidth<BP_MOB"],
    "KameraView": ["matchMedia('(pointer: fine)"],
}
SP_MAIN = ("React.createElement('main', { className: \"main-pad\", ...mainSwipe, style: ww<BP_MOB?{scrollPaddingBottom:"
           "\"calc(var(--epk-bar-h,58px) + var(--epk-bar-warn,24px) + env(safe-area-inset-bottom,0px))\"}:undefined}")
TITEL = "fontSize:window.innerWidth<BP_MOB?UI.fSeiteMob:UI.fSeite"


def _breiten(src, n):
    return [m.group(0) for m in BREITEN.finditer(nur_code(_teil(src, n)))]


@pytest.mark.parametrize("n", NAMEN)
def test_abdeckung_nur_benannte_ausnahmen(roh, n):
    assert _breiten(roh, n) == AUSNAHMEN[n]


def test_ausnahmen_sind_die_gepinnten_ausdruecke(roh):
    assert _teil(roh, "App").count(SP_MAIN) == 1
    assert nur_code(_teil(roh, "App")).count("ww<BP_MOB") == 1
    assert _teil(roh, "AuswertungView").count(TITEL) == 1


@pytest.mark.parametrize("n,alt", [
    ("HomeView", 'const isMob=_hvStufe==="schmal";'),
    ("ChartBox", 'const isMob=_cbStufe==="schmal";'),
    ("KameraView", KA_MOB),
])
def test_umkehr_abdeckung_findet_alten_vergleich(roh, n, alt):
    v = _teil(roh, n)
    kaputt = roh.replace(v, v.replace(alt, "const isMob=ww<BP_MOB;", 1), 1)
    assert _breiten(kaputt, n) != AUSNAHMEN[n]


def test_umkehr_abdeckung_findet_useragent(roh):
    v = _teil(roh, "ChefDashboard")
    alt = 'const isMob=_cdStufe==="schmal";'
    kaputt = roh.replace(v, v.replace(alt, alt + "const _ua=navigator.userAgent;", 1), 1)
    assert _breiten(kaputt, "ChefDashboard") != AUSNAHMEN["ChefDashboard"]


# ── Geltungsbereich ─────────────────────────────────────────────────────────
def _bloecke(s):
    aus = []
    for m in re.finditer(r"<script\b[^>]*>", s, re.I):
        e = s.find("</script>", m.end())
        aus.append((m.end(), e if e > 0 else len(s)))
    return aus


@pytest.mark.parametrize("n", NAMEN)
def test_stufe_steht_im_selben_block(roh, n):
    bl = _bloecke(roh)
    p1 = roh.index("function _layoutStufe(w,h){")
    p2 = roh.index(_teil(roh, n))
    n1 = [i for i, (a, b) in enumerate(bl) if a <= p1 < b]
    n2 = [i for i, (a, b) in enumerate(bl) if a <= p2 < b]
    assert n1 and n2 and n1[0] == n2[0]


def test_isMob_vor_erster_verwendung_deklariert(roh):
    """const statt var in KameraView: keine Verwendung vor der Deklaration (TDZ)."""
    for n in NAMEN:
        code = nur_code(_teil(roh, n))
        erste = re.search(r"\bisMob\b", code)
        assert erste and code[erste.start() - 6:erste.start()] == "const ", n
