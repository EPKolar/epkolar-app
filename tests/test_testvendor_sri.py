"""Netz-Waechter der Browser-Tests (29.11.2026, Overnight Phase 2) - prueft den Waechter selbst.

1. Jede SRI-gepinnte cdnjs-Einbindung in index.html hat in tests/_vendor eine Datei, deren sha512 GENAU der
   integrity entspricht (aendert jemand die Version in index.html, wird dieser Test rot statt dass die Browser-Tests
   still wieder ins Internet gehen bzw. an der Pruefsumme scheitern). Dazu der pdf.js-Worker (ohne SRI: md5-Pin).
2. Gegenprobe: eine um ein Byte veraenderte Datei wird als falsch erkannt.
3. Im Browser: cdnjs kommt byte-gleich aus _vendor, eine fremde Adresse wird abgewiesen und vermerkt,
   127.0.0.1 geht durch.
"""
import base64
import functools
import hashlib
import http.server
import os
import re
import socketserver
import threading

import pytest

import _netz

WURZEL = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
WORKER_MD5 = {"ajax/libs/pdf.js/3.11.174/pdf.worker.min.js": "a53a71a2a5d618ed0f86ebf099db032a"}


def _einbindungen():
    s = open(os.path.join(WURZEL, "index.html"), encoding="utf-8").read()
    return re.findall(r'integrity="(sha512-[^"]+)"\s+(?:src|href)="https://cdnjs\.cloudflare\.com/([^"]+)"', s)


def _sri(daten):
    return "sha512-" + base64.b64encode(hashlib.sha512(daten).digest()).decode()


def _stimmt(pfad, integ):
    with open(pfad, "rb") as f:
        return _sri(f.read()) == integ


def test_jede_einbindung_liegt_pruefsummengleich_vor():
    e = _einbindungen()
    assert len(e) == 8, "erwartet 8 SRI-Einbindungen auf cdnjs, gefunden %d" % len(e)
    falsch = [p for integ, p in e if not (os.path.isfile(os.path.join(_netz.VENDOR, p)) and _stimmt(os.path.join(_netz.VENDOR, p), integ))]
    assert not falsch, "tests/_vendor fehlt oder weicht ab: %s" % falsch


def test_worker_liegt_vor_und_ist_gepinnt():
    s = open(os.path.join(WURZEL, "index.html"), encoding="utf-8").read()
    w = re.findall(r'workerSrc="https://cdnjs\.cloudflare\.com/([^"]+)"', s)
    assert w and set(w) <= set(WORKER_MD5), w
    for p, md5 in WORKER_MD5.items():
        with open(os.path.join(_netz.VENDOR, p), "rb") as f:
            assert hashlib.md5(f.read()).hexdigest() == md5


def test_gegenprobe_ein_byte_anders_ist_falsch(tmp_path):
    integ, p = _einbindungen()[0]
    with open(os.path.join(_netz.VENDOR, p), "rb") as f:
        daten = bytearray(f.read())
    daten[100] ^= 1
    kaputt = tmp_path / "kaputt.js"
    kaputt.write_bytes(bytes(daten))
    assert not _stimmt(str(kaputt), integ)


class _Still(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


@pytest.fixture(scope="module")
def server():
    srv = socketserver.TCPServer(("127.0.0.1", 0), functools.partial(_Still, directory=WURZEL))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield "http://127.0.0.1:%d/" % srv.server_address[1]
    srv.shutdown()
    srv.server_close()


def test_browser_vendor_lokal_fremdes_abgewiesen(server):
    sync_api = pytest.importorskip("playwright.sync_api")
    if os.environ.get("EPK_TESTBROWSER_NETZ") == "frei":
        pytest.skip("Netz-Waechter zur Diagnose abgeschaltet")
    integ, p = _einbindungen()[0]
    with sync_api.sync_playwright() as pw:
        br = pw.chromium.launch()
        try:
            ctx = br.new_context(service_workers="block")
            s = ctx.new_page()
            s.goto(server + "manifest.json")
            erg = s.evaluate("""async (u) => {
                const r = await fetch(u); const b = new Uint8Array(await r.arrayBuffer());
                const h = new Uint8Array(await crypto.subtle.digest('SHA-512', b));
                let bin = ''; h.forEach(x => bin += String.fromCharCode(x));
                let fremd = 'durch';
                try { await fetch('https://beispiel.invalid/x?y=1'); } catch (e) { fremd = 'abgewiesen'; }
                const lokal = (await fetch(location.origin + '/manifest.json')).status;
                return {sri: 'sha512-' + btoa(bin), fremd, lokal};
            }""", "https://cdnjs.cloudflare.com/" + p)
            assert erg["sri"] == integ
            assert erg["fremd"] == "abgewiesen"
            assert erg["lokal"] == 200
            assert any("beispiel.invalid" in f for f in ctx._epk_fremd), ctx._epk_fremd
            ctx.close()
        finally:
            br.close()
