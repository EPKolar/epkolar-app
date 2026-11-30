"""Netz-Waechter fuer ALLE Browser-Tests (Sebastian 29.11.2026, Overnight Phase 2: "Kein Test darf mehr vom Internet abhaengen").

Gemessen 29.11. (Diagnose, 3 Dateien ohne Last): die roten Laeufe hingen an den 8 SRI-gepinnten Bibliotheken auf
cdnjs.cloudflare.com - eine kam erst nach 16-22 s, eine brach mit net::ERR_NETWORK_CHANGED ab; dann fehlte React,
die Seite blieb leer und der Test mass zu seinem festen Zeitpunkt eine nicht gestartete App.

Was dieser Waechter tut (wird von conftest.py einmal installiert, gilt fuer jeden browser.new_context()):
  1. cdnjs.cloudflare.com  -> Antwort aus tests/_vendor/cdnjs/<pfad> (byte-gleich, sha512 = integrity in index.html,
     geprueft von test_testvendor_sri.py). Fehlt eine Datei: Abbruch + Eintrag in fremd.
  2. 127.0.0.1 / localhost -> unveraendert weiter (der Testserver).
  3. alles andere ausser data:/blob: -> abgebrochen (net::ERR_INTERNET_DISCONNECTED) und in ctx._epk_fremd vermerkt.
Die Route wird ZUERST angelegt und hat damit die NIEDRIGSTE Prioritaet: die eigenen Routen der Tests (rest/v1, auth,
KI-Attrappe, index.html-Austausch) greifen weiter wie bisher. Eine Test-Route, die etwas Fremdes nicht selbst
beantwortet, ruft route.fallback() (nicht continue_()), damit es hier landet.
Zusaetzlich startet Chromium mit einem toten Proxy (127.0.0.1:9): was an jeder Route vorbei ins Netz wollte
(z. B. ein Service Worker), scheitert sofort statt zufaellig. Lokale Adressen umgehen den Proxy (Chromium-Standard).
Abschalten nur zur Diagnose: EPK_TESTBROWSER_NETZ=frei.
"""
import os
import urllib.parse

# EPK_TESTBROWSER_VENDOR nur fuer die Gegenprobe (leerer Ordner -> Bibliotheken fehlen -> Tests muessen rot werden).
VENDOR = os.environ.get("EPK_TESTBROWSER_VENDOR") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "_vendor", "cdnjs")
# Lokale Adressen ausdruecklich am Proxy vorbei: Playwright schickt sonst auch 127.0.0.1 durch den Proxy
# (gemessen 30.11.: 59 rote Tests mit ERR_PROXY_CONNECTION_FAILED auf dem lokalen Testserver).
TOTER_PROXY = {"server": "http://127.0.0.1:9", "bypass": "127.0.0.1,localhost,[::1]"}
_ARTEN = {".js": "application/javascript; charset=utf-8", ".css": "text/css; charset=utf-8", ".map": "application/json"}


def _lokal(host):
    return host in ("127.0.0.1", "localhost", "[::1]", "::1")


def waechter(ctx):
    fremd = []
    ctx._epk_fremd = fremd

    def route(r):
        req = r.request
        u = urllib.parse.urlsplit(req.url)
        host = (u.hostname or "").lower()
        if u.scheme not in ("http", "https"):
            return r.fallback()
        if _lokal(host):
            return r.continue_()
        if host == "cdnjs.cloudflare.com" and req.method in ("GET", "HEAD"):
            pfad = os.path.normpath(os.path.join(VENDOR, u.path.lstrip("/")))
            if pfad.startswith(VENDOR + os.sep) and os.path.isfile(pfad):
                with open(pfad, "rb") as f:
                    daten = f.read()
                return r.fulfill(status=200, body=daten, headers={
                    "Content-Type": _ARTEN.get(os.path.splitext(pfad)[1], "application/octet-stream"),
                    "Access-Control-Allow-Origin": "*", "Cache-Control": "no-store"})
        if req.method == "OPTIONS":
            # CORS-Vorabfrage an Supabase o. ae., die ein Test nicht selbst beantwortet: wie bisher kein echtes Netz
            fremd.append("OPTIONS " + host + u.path)
            return r.abort("internetdisconnected")
        fremd.append(req.method + " " + host + u.path)
        return r.abort("internetdisconnected")

    ctx.route("**/*", route)
    return ctx


def installieren():
    """Einmal je Prozess: Browser.new_context und BrowserType.launch umhuellen."""
    try:
        from playwright.sync_api import Browser, BrowserType
    except ImportError:
        return
    if getattr(Browser, "_epk_netz", False):
        return
    frei = os.environ.get("EPK_TESTBROWSER_NETZ") == "frei"
    alt_ctx = Browser.new_context
    alt_launch = BrowserType.launch

    def new_context(self, *a, **k):
        ctx = alt_ctx(self, *a, **k)
        return ctx if frei else waechter(ctx)

    def launch(self, *a, **k):
        if not frei and "proxy" not in k:
            k["proxy"] = TOTER_PROXY
        return alt_launch(self, *a, **k)

    Browser.new_context = new_context
    BrowserType.launch = launch
    Browser._epk_netz = True
