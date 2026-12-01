"""v3.9.1168 - Keine Namen aus der Datenbank in index.html, in Code UND Kommentaren.

Abgleich nur ueber Pruefsummen: tests/namen_pruefsummen_v1168.json enthaelt je Wort
HMAC(schluessel, sha256(wort)[:10])[:12]. Die Woerter stammen aus der Prod-Datenbank
(workers.name, users.name/username, projects.ansprechpartner = "P"; kunden.name,
projects.kunde = "K"), Stand 01.12.2026, nur Woerter ab 4 Buchstaben. Der Schluessel liegt
AUSSERHALB des Repos (C:/repos/epk-geheim/namen_hmac.key oder EPK_NAMEN_SCHLUESSEL) - ohne
ihn lassen sich die Pruefsummen nicht durch Raten zurueckrechnen. Fehlt er, ist der Test
ROT (fail-closed), nicht uebersprungen.

Erlaubte Bereiche (Treffer zaehlen dort nicht):
  - const SACHBEARBEITER=[...]   (Werte stehen so in Arbeitsscheinen, OFFA-nah, bleibt)
  - const _fixAdminName=...       (Anzeigename-Korrektur, Entscheidung offen)
  - je 4000 Zeichen ab "function <name>" der 7 md5-geschuetzten Funktionen (Tor 4)
  - Ruempfe der OFFA-Funktionen aus Tor 7b (byte-gleich, Kommentare eingeschlossen)
P_ERLAUBT: Personen-Woerter, die zugleich Rollen/Allgemeinwoerter sind (mit Grund in der JSON).
K_HEUTE: Kunden-Woerter treffen fast nur Allgemeinwoerter (Plan, Service, Elektro ...);
         deshalb Sperrklinke: kein Kunden-Wort darf NEU hinzukommen.

Namen unter 4 Buchstaben (01.12.: 2 Personen-, 348 Kunden-Woerter) sind NICHT abgedeckt:
als Pruefsumme waeren sie in Sekunden durchprobiert, und sie treffen jedes Kuerzel im Code.
Vorschlag: eigene Liste nur ausserhalb des Repos (lokaler Torlauf), Treffer nur als ganze
Woerter in Zeichenketten/Kommentaren.

Gegenproben: derselbe Test gegen 2238c0f (3.9.1165, vor der Bereinigung) MUSS Personen-
und neue Kunden-Treffer liefern; Rechte: alter Stand gibt Mitarbeiter-ID w4 das SDB-Recht.
"""
import hashlib
import hmac
import io
import json
import os
import re
import subprocess

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASIS = "2238c0f"
LISTE = os.path.join(ROOT, "tests", "namen_pruefsummen_v1168.json")
SCHLUESSEL = os.environ.get("EPK_NAMEN_SCHLUESSEL", "C:/repos/epk-geheim/namen_hmac.key")
GESCHUETZT = ["_ezEffTage", "_asEskalierbar", "_dispoPlan", "_maIstEhemalig", "_maWaehlbar",
              "_juprowaPush", "_juprowaSanitize"]
OFFA = ["_juprowaSync", "_juprowaMapWorksheet", "_juprowaStartAutoSync", "_juprowaStopAutoSync",
        "_juprowaDrainPending", "_juprowaPush", "_juprowaPushAll", "_juprowaSchedulePush",
        "_juprowaReversMap", "_juprowaSanitize", "_juprowaResolveWorker", "_juprowaStatusUnbekannt",
        "_juprowaPushSperre", "_juprowaPushSperreFuerId", "_asPullFresh", "_sbPatchBedingt",
        "_jpMountAbrufFaellig", "_jpLetzterAbrufMs"]  # = Tor-7b-Liste (epk_tor7b.FUNKTIONEN, 01.12.)
WORT = re.compile(r"[A-Za-zÄÖÜäöüß]+")


def _key():
    if not os.path.exists(SCHLUESSEL):
        pytest.fail("Pruefsummen-Schluessel fehlt (%s) - Test ist fail-closed" % SCHLUESSEL)
    return open(SCHLUESSEL).read().strip().encode()


def _liste():
    return json.load(io.open(LISTE, encoding="utf-8"))


def _jetzt():
    return io.open(os.path.join(ROOT, "index.html"), encoding="utf-8", newline="").read()


def _basis():
    try:
        out = subprocess.run(["git", "-C", ROOT, "show", BASIS + ":index.html"], capture_output=True, check=True)
    except (subprocess.CalledProcessError, FileNotFoundError):
        pytest.fail("Basis %s nicht lesbar - Gegenprobe unmoeglich" % BASIS)
    return out.stdout.decode("utf-8")


def erlaubt(src):
    b = []
    for rx in (r"const SACHBEARBEITER=\[[^\]]*\]", r"const _fixAdminName=\(u\)=>\{.*?return u;\};"):
        b += [(m.start(), m.end()) for m in re.finditer(rx, src)]
    for f in GESCHUETZT:
        i = src.find("function " + f)
        assert i >= 0, "geschuetzte Funktion fehlt: " + f
        b.append((i, i + 4000))
    for f in OFFA:  # Tor 7b: OFFA-Ruempfe samt Kommentaren byte-gleich, Namen dort bleiben bis zur OFFA-Freigabe
        m = re.search(r"function\s+" + re.escape(f) + r"\s*\(", src)
        if m:  # wie Tor 7b: fehlt sie, meldet das Tor 7b (ABWESEND), nicht dieser Test
            b.append((m.start(), _ende(src, m.start())))
    return b


def treffer(src, menge, key=None):
    """Liefert (pruefsumme, zeile) fuer jedes Wort >= 4 Buchstaben ausserhalb erlaubter Bereiche."""
    key = key or _key()
    fr = erlaubt(src)
    out = []
    cache = {}
    for m in WORT.finditer(src):
        w = m.group(0)
        if len(w) < 4:
            continue
        lw = w.lower()
        h = cache.get(lw)
        if h is None:
            h = hmac.new(key, hashlib.sha256(lw.encode()).hexdigest()[:10].encode(), hashlib.sha256).hexdigest()[:12]
            cache[lw] = h
        if h in menge and not any(a <= m.start() < e for a, e in fr):
            out.append((h, src.count("\n", 0, m.start()) + 1))
    return out


def _personen(L):
    return set(L["P"]) - set(L["P_ERLAUBT"])


def test_liste_vollstaendig():
    L = _liste()
    assert len(L["P"]) >= 15 and len(L["K"]) >= 1000, "Pruefsummenliste zu klein"
    assert set(L["P_ERLAUBT"]) <= set(L["P"])
    assert all(len(g) > 10 for g in L["P_ERLAUBT"].values()), "jede Ausnahme braucht einen Grund"


def test_keine_personennamen_in_code_und_kommentaren():
    t = treffer(_jetzt(), _personen(_liste()))
    assert not t, "Personennamen aus der DB in index.html, Zeilen: %r" % sorted({z for _, z in t})


def test_keine_neuen_kundennamen():
    L = _liste()
    neu = [(h, z) for h, z in treffer(_jetzt(), set(L["K"])) if h not in set(L["K_HEUTE"])]
    assert not neu, "Neue Kundennamen-Woerter in index.html, Zeilen: %r" % sorted({z for _, z in neu})


def test_gegenprobe_basis_hat_personennamen():
    t = treffer(_basis(), _personen(_liste()))
    assert len(t) >= 20, "Gegenprobe: 3.9.1165 muss Personennamen liefern, gefunden %d" % len(t)


def test_gegenprobe_basis_hat_neue_kundennamen():
    L = _liste()
    neu = [h for h, _ in treffer(_basis(), set(L["K"])) if h not in set(L["K_HEUTE"])]
    assert len(neu) >= 5, "Gegenprobe: 3.9.1165 muss Kundennamen ausserhalb K_HEUTE liefern, gefunden %d" % len(neu)


def test_startliste_w0_leer_und_gegenprobe():
    assert "const W0=[];" in _jetzt()
    alt = re.search(r"const W0=(\[.*?\]);", _basis())
    assert alt and len(alt.group(1)) > 100, "Gegenprobe: alte Startliste muss Eintraege haben"


# --- Rechte von Namen auf Rollen ------------------------------------------------------------
def _cando(src):
    a = src.index("function canDo(action,user,ownerId){")
    return src[a:_ende(src, a)]


def _ende(src, a):
    """Index hinter der schliessenden Klammer des Funktionsrumpfs ab Position a."""
    i, tiefe, st = src.index("{", src.index(")", a)), 0, None
    while True:  # Klammern zaehlen, Kommentare und Zeichenketten ueberspringen
        c = src[i]
        if st:
            if c == "\\":
                i += 2
                continue
            if c == st:
                st = None
        elif src.startswith("/*", i):
            i = src.index("*/", i) + 2
            continue
        elif src.startswith("//", i) and src[i - 1] not in ":\"'\\":
            i = src.index("\n", i)
            continue
        elif c in "\"'`":
            st = c
        elif c == "{":
            tiefe += 1
        elif c == "}":
            tiefe -= 1
            if tiefe == 0:
                return i + 1
        i += 1


def _node(src, faelle):
    js = _cando(src) + "\nconst F=" + json.dumps(faelle) + ";\nconsole.log(JSON.stringify(F.map(u=>canDo('gefahrstoff_edit',u))));"
    r = subprocess.run(["node", "-e", js], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr[-500:]
    return json.loads(r.stdout.strip().splitlines()[-1])


FAELLE = [
    {"role": "admin", "username": "a1", "monteurId": ""},
    {"role": "projektleiter", "username": "p1", "monteurId": ""},
    {"role": "buero", "username": "b1", "monteurId": ""},
    {"role": "monteur", "username": "m1", "monteurId": "w4"},
    {"role": "monteur", "username": "m2", "monteurId": "w9"},
]


def test_sicherheitsdatenblaetter_nach_rolle():
    assert _node(_jetzt(), FAELLE) == [True, True, False, False, False]


def test_gegenprobe_alt_gab_recht_nach_mitarbeiter_id():
    alt = _node(_basis(), FAELLE)
    assert alt[3] is True, "Gegenprobe: 3.9.1165 gab Mitarbeiter-ID w4 das Recht"
    assert alt[1] is False, "Gegenprobe: 3.9.1165 gab Projektleitern ohne Namen KEIN Recht"


def test_stundenzettel_ohne_namenspruefung_und_gegenprobe():
    zeile = lambda s: re.search(r"const canUpload=[^;]*;", s).group(0)
    assert "username" not in zeile(_jetzt())
    assert 'curUser.role==="admin"' in zeile(_jetzt()) and 'curUser.role==="buero"' in zeile(_jetzt())
    assert "username===" in zeile(_basis()), "Gegenprobe: alter Stand prueft einen Benutzernamen"


def test_keine_benutzernamen_vergleiche_mehr():
    code = _jetzt()
    rest = [x for x in re.findall(r'\.username==="[a-z]+"', code) if x != '.username==="string"']  # typeof-Pruefungen
    fix = re.search(r"const _fixAdminName=\(u\)=>\{.*?return u;\};", code).group(0)
    assert len(rest) == len(re.findall(r'\.username==="[a-z]+"', fix)), "Benutzernamen-Vergleich ausserhalb _fixAdminName: %r" % rest
