# -*- coding: utf-8 -*-
"""v3.9.1137 - Abwesenheiten: Eintragen nur ueber Auswahl, Loeschen nur mit Rueckfrage (GF 28./29.11.2026 Punkt 4).

4a: ein Tipp auf einen Tag oeffnet ein Blatt ("<Typ> ganzer Tag" / "Abbrechen"); erst die Auswahl legt an + meldet.
4b: Loeschen nie durch blossen Tipp: ausstehend -> Rueckfrage; genehmigt -> nur Buero/Admin, mit Rueckfrage.
4d: Stunden 8,5/4,5 und Resturlaub-Rechnung unveraendert.

Gemessen wird der ECHTE Handler `tog` (aus AbsView geschnitten) samt echtem _stdVonTagK/_wocheOfK/_resolveApprK in
node, mit Attrappen fuer SQ, pushNotif, setAbs/setApprovals und _confirmModal (Antwort je Fall vorgegeben).
Byte-Vergleich: Fuer dieselbe Wahl muessen SQ-Koerper, Meldungen und der neue lokale Zustand ZEICHENGLEICH dem
Stand vor 1137 sein. SOLL = am Stand 0d6ab0d (3.9.1136) mit genau diesem Lauf gemessen (Stand vor 1137 ruft beim
Anlegen ohne Projektzeit kein _confirmModal auf, darum ist "bestaetigt" dort der einzige Weg).

Gegenprobe (28.11.2026 ausgefuehrt): EPK_GEGENPROBE_INDEX=<git show 0d6ab0d:index.html> -> 5 von 11 ROT (Abbrechen
schreibt nichts, ausstehend nur mit Rueckfrage, genehmigt Monteur/PL gesperrt, genehmigt Buero/Admin mit Rueckfrage,
Liste PL gesperrt - der Altstand schreibt bzw. loescht sofort); die 5 Byte-Gleich-Faelle und 8,5/4,5 gruen. Grenze: "halber Tag" ist NICHT gebaut (Modell kennt keinen halben Tag, siehe Bericht) - kein Test dafuer.
"""
import io
import json
import os
import subprocess

import pytest

from conftest import _extract_fn

_REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


@pytest.fixture(scope="module")
def src():
    p = os.environ.get("EPK_GEGENPROBE_INDEX") or os.path.join(_REPO, "index.html")
    return io.open(p, encoding="utf-8", newline="").read()


def _tog(src):
    a = src.index("  const tog=async d=>{")
    b = src.index("\n  const ga=(m,d)=>", a)
    return src[a:b].replace("\r\n", "\n")


def _delentry(src):
    a = src.index("  const delEntry=async(m,d)=>{")
    return src[a:src.index("\n", a)].rstrip("\r")


STUBS = r"""
var window={__toast:function(m,t){LOG.toast.push(String(m));}};
var LOG={sq:[],notif:[],modal:[],toast:[]};
var SQ={push:function(x){LOG.sq.push(JSON.parse(JSON.stringify(x)));}};
function pushNotif(t,ti,b){LOG.notif.push([t,ti,b]);}
var ANTWORT=true;
async function _confirmModal(m,o){LOG.modal.push({m:String(m),o:o||{}});return ANTWORT;}
function _optionalChain(ops){var v=ops[0];for(var i=1;i<ops.length;i+=2){var op=ops[i],f=ops[i+1];if((op==='optionalAccess'||op==='optionalCall')&&v==null)return undefined;v=f(v);}return v;}
function _isATFeiertag(d){var s=d.getFullYear()+"-"+String(d.getMonth()+1).padStart(2,"0")+"-"+String(d.getDate()).padStart(2,"0");return s==="2026-12-08";}
function dk(d){return d.getFullYear()+"-"+String(d.getMonth()+1).padStart(2,"0")+"-"+String(d.getDate()).padStart(2,"0");}
function fdt(s){var p=String(s).split("-");return p[2]+"."+p[1]+"."+p[0];}
function td2(){return "2026-11-28";}
function fmtStd(v){return String(v).replace(".",",");}
var AT_T={urlaub:{l:"Urlaub",kat:"urlaub"},krankenstand:{l:"Krankenstand",kat:"krank"},zeitausgleich:{l:"Zeitausgleich",kat:"za"},sonder_arzt:{l:"Arztbesuch",kat:"sonder"}};
"""


def _lauf(node_exe, src, fall):
    teile = [STUBS]
    for fn in ("_wocheOfK", "_stdVonTagK", "_resolveApprK"):
        f = _extract_fn(src, fn)
        assert f, fn
        teile.append(f)
    if "function _absGenehmigtLoeschDarf(" in src:
        teile.append(_extract_fn(src, "_absGenehmigtLoeschDarf"))
    teile.append(r"""
async function lauf(F){
  var abs=F.abs, approvals=F.approvals||{}, curUser=F.user, sel=F.sel, typ=F.typ, isAdmin=F.isAdmin;
  var myMonteurName=F.my, monteure=[{id:"w1",n:"Anton"},{id:"w2",n:"Berta"}], entries=[], kontingent={};
  ANTWORT=F.antwort;
  /* wie React: abs/approvals bleiben im Handler der Stand des Renderns, die Setter sammeln nur den naechsten Zustand */
  var absNeu=abs, apprNeu=approvals;
  function setAbs(fn){absNeu=fn(absNeu);} function setApprovals(fn){apprNeu=fn(apprNeu);}
  const _absH=(v,d)=>fmtStd(v);
  const _wocheOf=nm=>_wocheOfK(kontingent,nm);
  const stdVonTag=_stdVonTagK;
  const _teAmTag=(who,iso)=>0;
""" + _tog(src) + "\n" + _delentry(src) + r"""
  var d=new Date(F.tag+"T00:00:00");
  if(F.weg==="liste"){var p=F.tag;await delEntry(F.sel,d);}else{await tog(d);}
  return {sq:LOG.sq,notif:LOG.notif,abs:absNeu,approvals:apprNeu,modal:LOG.modal.map(function(x){return x.o.confirmLabel||"";}),toast:LOG.toast};
}
lauf(""" + json.dumps(fall) + ").then(function(r){process.stdout.write(JSON.stringify(r));});")
    r = subprocess.run([node_exe, "-e", "\n".join(teile)], capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


ADMIN = {"role": "admin", "name": "Chef"}
BUERO = {"role": "buero", "name": "Bea"}
PL = {"role": "projektleiter", "name": "Paul"}
MONTEUR = {"role": "monteur", "name": "Anton", "monteurId": "w1"}


def _neu(user, tag, typ="urlaub", antwort=True, sel="Anton", is_admin=None):
    return {"abs": {}, "user": user, "sel": sel, "typ": typ, "isAdmin": user["role"] != "monteur" if is_admin is None else is_admin,
            "my": "Anton", "antwort": antwort, "tag": tag}


# ---------------------------------------------------------------- 4a Anlegen
def test_tipp_abbrechen_schreibt_nichts(node_exe, src):
    for u in (ADMIN, MONTEUR):
        r = _lauf(node_exe, src, _neu(u, "2026-12-01", antwort=False))
        assert r["sq"] == [] and r["notif"] == [] and r["abs"] == {} and r["approvals"] == {}, (u, r)
        assert r["modal"] == ["Urlaub ganzer Tag"], r["modal"]


# SOLL: gemessen am Stand vor 1137 (3.9.1136) - dort ohne Blatt, sofort.
SOLL_ANLEGEN = {
    'arzt_sonder': '{"abs": {"Anton_2026-12-02": {"by": "Bea", "date": "2026-11-28", "hours": 8.5, "type": "sonder_arzt"}}, "approvals": {"Anton_2026-12-02": "ausstehend"}, "notif": [["absence_sonder", "\U0001f4cc Arztbesuch", "Anton: Arztbesuch am 02.12.2026 (8,5 h)"]], "sq": [{"body": {"from_date": "2026-12-02", "hours": 8.5, "id": "Anton_2026-12-02", "note": "", "tage": 1, "to_date": "2026-12-02", "type": "sonder_arzt", "worker_id": "w1"}, "method": "POST", "url": "/api/absences"}]}',
    'di_krank_admin_fuer_berta': '{"abs": {"Berta_2026-12-01": {"by": "Chef", "date": "2026-11-28", "hours": 8.5, "type": "krankenstand"}}, "approvals": {"Berta_2026-12-01": "ausstehend"}, "notif": [["absence_sick", "\U0001f912 Krankmeldung", "Berta hat sich krankgemeldet (01.12.2026)"]], "sq": [{"body": {"from_date": "2026-12-01", "hours": 8.5, "id": "Berta_2026-12-01", "note": "", "tage": 1, "to_date": "2026-12-01", "type": "krankenstand", "worker_id": "w2"}, "method": "POST", "url": "/api/absences"}]}',
    'feiertag_za': '{"abs": {"Anton_2026-12-08": {"by": "Chef", "date": "2026-11-28", "hours": 0, "type": "zeitausgleich"}}, "approvals": {"Anton_2026-12-08": "ausstehend"}, "notif": [["absence_new", "Neue Abwesenheit", "Anton: Zeitausgleich am 08.12.2026 (0 h)"]], "sq": [{"body": {"from_date": "2026-12-08", "hours": 0, "id": "Anton_2026-12-08", "note": "", "tage": 0, "to_date": "2026-12-08", "type": "zeitausgleich", "worker_id": "w1"}, "method": "POST", "url": "/api/absences"}]}',
    'fr_urlaub_monteur': '{"abs": {"Anton_2026-12-04": {"by": "Anton", "date": "2026-11-28", "hours": 4.5, "type": "urlaub"}}, "approvals": {"Anton_2026-12-04": "ausstehend"}, "notif": [["absence_new", "Neue Abwesenheit", "Anton: Urlaub am 04.12.2026 (4,5 h)"]], "sq": [{"body": {"from_date": "2026-12-04", "hours": 4.5, "id": "Anton_2026-12-04", "note": "", "tage": 1, "to_date": "2026-12-04", "type": "urlaub", "worker_id": "w1"}, "method": "POST", "url": "/api/absences"}]}',
    'mo_urlaub_admin': '{"abs": {"Anton_2026-11-30": {"by": "Chef", "date": "2026-11-28", "hours": 8.5, "type": "urlaub"}}, "approvals": {"Anton_2026-11-30": "ausstehend"}, "notif": [["absence_new", "Neue Abwesenheit", "Anton: Urlaub am 30.11.2026 (8,5 h)"]], "sq": [{"body": {"from_date": "2026-11-30", "hours": 8.5, "id": "Anton_2026-11-30", "note": "", "tage": 1, "to_date": "2026-11-30", "type": "urlaub", "worker_id": "w1"}, "method": "POST", "url": "/api/absences"}]}',
}
FAELLE_ANLEGEN = {
    "mo_urlaub_admin": _neu(ADMIN, "2026-11-30"),
    "fr_urlaub_monteur": _neu(MONTEUR, "2026-12-04"),
    "di_krank_admin_fuer_berta": _neu(ADMIN, "2026-12-01", typ="krankenstand", sel="Berta"),
    "feiertag_za": _neu(ADMIN, "2026-12-08", typ="zeitausgleich"),
    "arzt_sonder": _neu(BUERO, "2026-12-02", typ="sonder_arzt"),
}


@pytest.mark.parametrize("name", sorted(FAELLE_ANLEGEN))
def test_auswahl_schreibt_byte_gleich_wie_vorher(node_exe, src, name):
    r = _lauf(node_exe, src, FAELLE_ANLEGEN[name])
    ist = json.dumps({"sq": r["sq"], "notif": r["notif"], "abs": r["abs"], "approvals": r["approvals"]}, sort_keys=True,
                     ensure_ascii=False)
    assert ist == SOLL_ANLEGEN[name], ist


def test_stunden_8_5_und_4_5(node_exe, src):
    mo = _lauf(node_exe, src, FAELLE_ANLEGEN["mo_urlaub_admin"])["sq"][0]["body"]
    fr = _lauf(node_exe, src, FAELLE_ANLEGEN["fr_urlaub_monteur"])["sq"][0]["body"]
    ft = _lauf(node_exe, src, FAELLE_ANLEGEN["feiertag_za"])["sq"][0]["body"]
    assert (mo["hours"], mo["tage"]) == (8.5, 1)
    assert (fr["hours"], fr["tage"]) == (4.5, 1)
    assert (ft["hours"], ft["tage"]) == (0, 0)


# ---------------------------------------------------------------- 4b Loeschen
def _da(user, status, antwort=True, appr=None, weg="tipp"):
    k = "Anton_2026-12-01"
    a = {k: {"type": "urlaub", "date": "2026-11-20", "by": "x", "hours": 8.5}}
    if status:
        a[k]["status"] = status
    return {"abs": a, "approvals": appr or {}, "user": user, "sel": "Anton", "typ": "urlaub",
            "isAdmin": user["role"] != "monteur", "my": "Anton", "antwort": antwort, "tag": "2026-12-01", "weg": weg}


DELETE = [{"url": "/api/absences/Anton_2026-12-01", "method": "DELETE"}]


def test_ausstehend_loeschen_nur_mit_rueckfrage(node_exe, src):
    for u in (MONTEUR, ADMIN, PL, BUERO):
        nein = _lauf(node_exe, src, _da(u, "beantragt", antwort=False))
        assert nein["sq"] == [] and "Anton_2026-12-01" in nein["abs"], (u, nein)
        assert nein["modal"] == ["Löschen"], nein["modal"]
        ja = _lauf(node_exe, src, _da(u, "beantragt", antwort=True))
        assert ja["sq"] == DELETE and ja["abs"] == {} and ja["notif"] == [], (u, ja)


def test_genehmigt_monteur_und_pl_gesperrt(node_exe, src):
    for u in (MONTEUR, PL):
        for appr in ({}, {"Anton_2026-12-01": "genehmigt"}):
            r = _lauf(node_exe, src, _da(u, "genehmigt", antwort=True, appr=appr))
            assert r["sq"] == [] and r["modal"] == [] and "Anton_2026-12-01" in r["abs"], (u, appr, r)
            assert any("nur Büro oder Admin" in t for t in r["toast"]), r["toast"]


def test_genehmigt_buero_admin_mit_rueckfrage(node_exe, src):
    for u in (ADMIN, BUERO):
        nein = _lauf(node_exe, src, _da(u, "genehmigt", antwort=False))
        assert nein["sq"] == [] and nein["modal"] == ["Löschen"], (u, nein)
        ja = _lauf(node_exe, src, _da(u, "genehmigt", antwort=True))
        assert ja["sq"] == DELETE and ja["abs"] == {}, (u, ja)


def test_liste_loeschen_genehmigt_pl_gesperrt(node_exe, src):
    r = _lauf(node_exe, src, _da(PL, "genehmigt", antwort=True, weg="liste"))
    assert r["sq"] == [] and r["modal"] == [], r
    r = _lauf(node_exe, src, _da(BUERO, "genehmigt", antwort=True, weg="liste"))
    assert r["sq"][-1] == DELETE[0], r
