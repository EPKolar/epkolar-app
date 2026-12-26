# -*- coding: utf-8 -*-
"""v3.9.1179 - Kundenportal zeigt archivierte Plaene nicht mehr.

Bei einer neuen Plan-Revision wird der alte Stand nur mit archived=true markiert;
seine Freigabe fuer den Kunden (kunde_freigabe) bleibt dabei stehen. Das Portal
filterte bisher nur auf die Freigabe und zeigte so auch ueberholte Plaene.
Geprueft wird der echte Filter aus index.html, ausgefuehrt in Node.
"""
import re
import subprocess


def _filterzeile(index_html):
    m = re.search(r"const freedPlans=plans\.filter\((pl=>[^;]*?)\);", index_html)
    assert m, "Filter der freigegebenen Plaene im Kundenportal nicht gefunden"
    return m.group(1)


def test_filter_laesst_archivierte_weg(index_html, node_exe, tmp_path):
    fn = _filterzeile(index_html)
    js = (
        "var f=" + fn + ";\n"
        "var plans=[\n"
        " {id:'a',kunde_freigabe:1,archived:false},\n"
        " {id:'b',kunde_freigabe:1,archived:true},\n"
        " {id:'c',kunde_freigabe:0,archived:false},\n"
        " {id:'d',kunde_freigabe:true},\n"
        " {id:'e',kunde_freigabe:true,archived:null},\n"
        " {id:'g',kunde_freigabe:0,archived:true}\n"
        "];\n"
        "console.log(plans.filter(f).map(function(p){return p.id;}).join(','));\n"
    )
    f = tmp_path / "portal_plaene.js"
    f.write_text(js, encoding="utf-8")
    r = subprocess.run([node_exe, str(f)], capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    # freigegeben + nicht archiviert sichtbar; archiviert nie, auch mit Freigabe
    assert r.stdout.strip() == "a,d,e", r.stdout


def test_nur_eine_ladestelle_fuer_portalplaene(index_html):
    # Schutz gegen eine zweite, ungefilterte Ladestelle im Portal
    assert index_html.count("const freedPlans=") == 1
