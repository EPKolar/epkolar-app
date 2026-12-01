"""v3.9.1170 - Service Worker: Navigation mit 404/5xx faellt auf die gespeicherte App zurueck.

Warum: Bei der Umstellung "Quelltext privat" (Plan C:/repos/epk-quelltext-privat-PLAN-2026-12-02.md) ist die
App-Adresse einige Minuten 404. Gemessen 01.12. (lokaler Trockenlauf): der alte SW reicht die 404 bei der
Navigation durch -> installierte App zeigt die Fehlerseite. Mit Rueckfall zeigt sie die gespeicherte App.

Der Test startet einen lokalen Server, der die Auslieferungsdateien unter /epkolar-app/ liefert und auf
"alles 404" umschalten kann. Gegenprobe: derselbe Ablauf mit dem sw.js von 3.9.1168 MUSS die Fehlerseite zeigen.
Netz: conftest installiert den Netz-Waechter (kein Internet).
"""
import http.server
import json
import os
import subprocess
import threading

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASIS = "ea1343a"  # 3.9.1168, SW ohne Rueckfall
DATEIEN = ["index.html", "sw.js", "manifest.json", "icon-192.png", "icon-512.png", "icon-192-maskable.png",
           "icon-512-maskable.png", "fonts/archivo-var-latin.woff2", "fonts/archivo-var-latin-ext.woff2"]
MARKE = "Pages-Luecke (Test v1170)"


def _server(sw_bytes):
    zustand = {"m": "normal"}

    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            pfad = self.path.split("?")[0]
            if zustand["m"] == "404" or not pfad.startswith("/epkolar-app/"):
                b = ("<html><body><h1>404</h1><p>%s</p></body></html>" % MARKE).encode()
                self.send_response(404)
            else:
                rel = pfad[len("/epkolar-app/"):] or "index.html"
                if rel not in DATEIEN:
                    b = b"nicht da"; self.send_response(404)
                else:
                    b = sw_bytes if rel == "sw.js" else open(os.path.join(ROOT, rel), "rb").read()
                    self.send_response(200)
                    self.send_header("Content-Type", {"html": "text/html; charset=utf-8", "js": "application/javascript",
                                                      "json": "application/json", "png": "image/png", "woff2": "font/woff2"}[rel.rsplit(".", 1)[1]])
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, zustand


ZUSTAND = """() => ({fehlerseite: document.body ? document.body.innerText.includes(%s) : false,
  app: !!document.getElementById('root') && document.getElementById('root').children.length > 0})""" % json.dumps(MARKE)


def _ablauf(browser, sw_bytes):
    srv, z = _server(sw_bytes)
    url = "http://127.0.0.1:%d/epkolar-app/" % srv.server_address[1]
    ctx = browser.new_context()
    try:
        s = ctx.new_page()
        s.goto(url, wait_until="load")
        s.evaluate("() => navigator.serviceWorker.ready")
        s.reload(wait_until="load")
        s.wait_for_function("() => !!navigator.serviceWorker.controller", timeout=15000)
        s.wait_for_function("() => !!document.getElementById('root') && document.getElementById('root').children.length > 0", timeout=30000)
        vorher = s.evaluate(ZUSTAND)
        z["m"] = "404"
        s.reload(wait_until="load")
        s.wait_for_timeout(2500)
        luecke = s.evaluate(ZUSTAND)
        s2 = ctx.new_page()
        s2.goto(url, wait_until="load")
        s2.wait_for_timeout(2500)
        neu_offen = s2.evaluate(ZUSTAND)
        return vorher, luecke, neu_offen
    finally:
        ctx.close()
        srv.shutdown()


@pytest.fixture(scope="module")
def browser():
    pw = pytest.importorskip("playwright.sync_api")
    with pw.sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


def test_luecke_zeigt_gespeicherte_app(browser):
    sw = open(os.path.join(ROOT, "sw.js"), "rb").read()
    vorher, luecke, neu_offen = _ablauf(browser, sw)
    assert vorher["app"] and not vorher["fehlerseite"]
    assert luecke["app"] and not luecke["fehlerseite"], luecke
    assert neu_offen["app"] and not neu_offen["fehlerseite"], neu_offen


def test_gegenprobe_alter_sw_zeigt_fehlerseite(browser):
    alt = subprocess.run(["git", "-C", ROOT, "show", BASIS + ":sw.js"], capture_output=True, check=True).stdout
    _, luecke, _ = _ablauf(browser, alt)
    assert luecke["fehlerseite"] and not luecke["app"], "Gegenprobe: der SW von 3.9.1168 muss die 404 durchreichen"


def test_rueckfall_nur_bei_404_und_5xx():
    s = open(os.path.join(ROOT, "sw.js"), encoding="utf-8").read()
    assert "response.status === 404 || response.status >= 500" in s
    assert s.count("caches.match('./index.html')") >= 2  # Netzfehler-Weg und 404/5xx-Weg
