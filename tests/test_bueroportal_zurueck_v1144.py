# -*- coding: utf-8 -*-
"""v3.9.1144 - Buero-Portal: Zurueck geht zum vorigen Reiter (GF 29.11.2026, Entscheidung 2).

Befund N4 (C:/repos/epk-a55-massiv-befunde-geprueft-2026-11-29.md): Rueckschritt aus Paket 15. Das alte
Buero-Portal VBueroExport hatte seit v3.9.796 (E3) useBackLayer, das neue BueroPortalNeu nicht.
Auflage: Verhalten GENAU wie im alten Portal:
  Restore-Ziel = der BEIM MOUNT aufgeloeste Reiter (EINMAL in eine Ref eingefroren);
  anderer Reiter -> Zurueck -> Mount-Reiter; weiteres Zurueck -> keine Ebene mehr (Hauptseiten-Nav).
  Mehrere Reiterwechsel hintereinander = weiterhin EINE Ebene (zurueck auf den Mount-Reiter).

Der Test fuehrt den ECHTEN Code aus index.html in Node aus (useBackLayer + der Reiter-Teil des
Portals) mit Mini-Hooks und einer Attrappe fuer __epkPushLayer/__epkPopLayer - einmal fuer das neue
BueroPortalNeu, einmal fuer das alte VBueroExport (Seite an Seite), und verlangt dieselbe Folge.

Gegenprobe: gegen 3.9.1143 (ohne die Verdrahtung) -> rot; wieder eingesetzt (md5 gleich) -> gruen.
    EPK_GEGENPROBE_INDEX=<pfad> pytest tests/test_bueroportal_zurueck_v1144.py
"""
import io
import json
import os
import re
import subprocess
import tempfile

import pytest

from conftest import EPK_TEST_TIMEOUT, _find_node

_REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


@pytest.fixture(scope="module")
def src():
    p = os.environ.get("EPK_GEGENPROBE_INDEX") or os.path.join(_REPO, "index.html")
    return io.open(p, encoding="utf-8").read()


def _node(js):
    exe = _find_node()
    if not exe:
        pytest.skip("Node.js fehlt")
    fd, pfad = tempfile.mkstemp(suffix=".js")
    try:
        with io.open(fd, "w", encoding="utf-8") as f:
            f.write(js)
        r = subprocess.run([exe, pfad], capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=EPK_TEST_TIMEOUT)
    finally:
        os.remove(pfad)
    assert r.returncode == 0, r.stderr[-2000:]
    return json.loads(r.stdout.strip().splitlines()[-1])


HARNESS = r"""
let hooks=[],hi=0,pend=[],dirty=false,LAYERS=[],Comp=null,out=null;
const _react={
  useState:{call:(_,init)=>{const i=hi++;if(!(i in hooks))hooks[i]={v:typeof init==='function'?init():init};const h=hooks[i];return [h.v,(v)=>{h.v=typeof v==='function'?v(h.v):v;dirty=true;}];}},
  useRef:{call:(_,init)=>{const i=hi++;if(!(i in hooks))hooks[i]={current:init};return hooks[i];}},
  useEffect:{call:(_,fn,deps)=>{const i=hi++;const h=hooks[i];if(!h||!deps||deps.some((d,k)=>d!==h.deps[k])){hooks[i]={deps:deps};pend.push(fn);}}}
};
const LS={};globalThis.localStorage={getItem:k=>(k in LS?LS[k]:null),setItem:(k,v)=>{LS[k]=String(v);}};
globalThis.window={__epkPushLayer:(cb)=>LAYERS.push(cb),__epkPopLayer:()=>LAYERS.pop()};
function _mfIstAktiv(){return false;}
function render(){let n=0;do{dirty=false;hi=0;pend=[];out=Comp();pend.forEach(f=>f());if(++n>20)throw new Error('Schleife');}while(dirty);}
function zurueck(){const cb=LAYERS.pop();if(!cb)return false;cb();render();return true;}
function mount(c){hooks=[];LAYERS=[];Comp=c;render();}
function folge(c,tabs,start){
  for(const k in LS)delete LS[k];
  if(start!==undefined)LS[KEY]=tabs[start];
  mount(c);const ix=()=>tabs.indexOf(out.tab);const r=[];
  r.push(['mount',ix(),LAYERS.length]);
  const m=ix();const a=(m+1)%tabs.length,b=(m+2)%tabs.length;
  out.setTab(tabs[a]);render();r.push(['wechsel',ix(),LAYERS.length]);
  out.setTab(tabs[b]);render();r.push(['wechsel2',ix(),LAYERS.length]);
  r.push(['zurueck',zurueck(),ix(),LAYERS.length]);
  r.push(['zurueck2',zurueck(),ix(),LAYERS.length]);
  out.setTab(tabs[a]);render();out.setTab(tabs[m]);render();r.push(['selbst_zurueck_auf_mount',ix(),LAYERS.length]);
  return r;
}
"""


def _use_back_layer(src):
    return re.search(r"function useBackLayer\(isOpen, onClose\)\{.*?\n\}\n", src, re.S).group(0)


def _neu(src):
    a = src.index("function BueroPortalNeu(props){")
    reiter = re.search(r"  const REITER=\[.*?\]\.filter\(function\(r\)\{return r\[0\]!==\"freigabe\"\|\|_mfIstAktiv\(\);\}\);", src[a:]).group(0)
    i = src.index("  const [tab,setTabRaw]=", a)
    j = src.index("  const [ym,setYm]=", i)
    return reiter + "\n" + src[i:j], "tab", "setTab"


def _alt(src):
    a = src.index("function VBueroExport({")
    tabs = re.search(r"  var BX_TABS=\[.*?\];", src[a:]).group(0)
    i = src.index("  const [_bxTab,_setBxTabRaw]=", a)
    j = src.index("useBackLayer(_bxTab!==_bxDefaultTab.current, ()=>_setBxTab(_bxDefaultTab.current));", i)
    j = src.index("\n", j) + 1
    return tabs + "\n" + src[i:j], "_bxTab", "_setBxTab"


def _lauf(src, teil, tabs_js, key, start_ix):
    code, tvar, svar = teil
    js = HARNESS + _use_back_layer(src) + "\nconst KEY=%s;\n" % json.dumps(key) + \
        "function C(){const eingebettet=undefined;\n" + code + "\nreturn {tab:%s,setTab:%s,TABS:%s};}\n" % (tvar, svar, tabs_js) + \
        "mount(C);const TABS=out.TABS;\nconsole.log(JSON.stringify(folge(C,TABS,%s)));" % (
            "undefined" if start_ix is None else str(start_ix))
    return _node(js)


@pytest.mark.parametrize("start", [None, 2])
def test_neues_portal_zurueck_wie_altes(src, start):
    neu = _lauf(src, _neu(src), "REITER.map(r=>r[0])", "epk_bueroportal_neu_tab", start)
    alt = _lauf(src, _alt(src), "BX_TABS.map(r=>r[0])", "epk_bueroexport_tab", start)
    m = 0 if start is None else start
    # Feste Erwartung (altes Verhalten v3.9.796): eine Ebene ab dem ersten Wechsel, Zurueck -> Mount-Reiter,
    # weiteres Zurueck -> keine Ebene mehr (verlaesst die Seite), Rueckkehr von Hand auf den Mount-Reiter raeumt die Ebene ab.
    for f in (neu, alt):
        assert f[0] == ["mount", m, 0], f
        assert f[1][2] == 1 and f[1][1] != m, f
        assert f[2][2] == 1 and f[2][1] not in (m, f[1][1]), f
        assert f[3] == ["zurueck", True, m, 0], f
        assert f[4] == ["zurueck2", False, m, 0], f
        assert f[5] == ["selbst_zurueck_auf_mount", m, 0], f
    # Seite an Seite: dieselbe Folge (Mount-Reiter ja/nein, Zurueck moeglich, Ebenen) im neuen und im alten
    # Portal (die Reiterlisten sind verschieden lang, deshalb nicht der rohe Index).
    def norm(f):  # [schritt, (zurueck moeglich,) steht auf Mount-Reiter, Ebenen]
        return [z[:-2] + [z[-2] == m, z[-1]] for z in f]
    assert norm(neu) == norm(alt), (neu, alt)


def test_verdrahtung_im_neuen_portal(src):
    a = src.index("function BueroPortalNeu(props){")
    b = src.index("\nfunction ", a + 10)
    k = src[a:b]
    assert "const _bpDefaultTab=_react.useRef.call(void 0, void 0);" in k
    assert "if(_bpDefaultTab.current===void 0)_bpDefaultTab.current=tab;" in k
    assert "useBackLayer(tab!==_bpDefaultTab.current, ()=>setTab(_bpDefaultTab.current));" in k
    code = re.sub(r"/\*.*?\*/", "", k, flags=re.S)
    for bad in ("_navPush", "history.state", "location.hash=", "pushState"):
        assert bad not in code, bad
