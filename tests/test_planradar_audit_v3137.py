"""v3.9.137 — Agententeam-Audit-Fixes (Auditor A+B) + Sync-Tier funktional."""


def test_mapplan_passes_intrinsic(index_html):
    # P1 (Auditor B): _mapPlan reicht page_count/intrinsic durch → Backfill-Guard greift nach Pull (kein Spam)
    assert "page_count:p.page_count!=null?p.page_count:1,intrinsic_w:p.intrinsic_w!=null?p.intrinsic_w:null,intrinsic_h:p.intrinsic_h!=null?p.intrinsic_h:null" in index_html


def test_backfill_waits_for_load(index_html):
    # P2: Backfill erst nach Load (pageCount echt, nicht Default 1).
    # v3.9.1138 (GF 28./29.11.2026 Punkt 5, A55 Z2): der Rueckschrieb beim Ansehen ist ganz entfernt - es gibt keinen
    # Backfill mehr, der zu frueh laufen koennte. Die Aussage dieses Riegels (nie mit unechten Massen schreiben) gilt
    # damit strenger: es wird gar nicht geschrieben. Verhaltenstest: tests/test_plan_ansehen_schreibt_nicht_v1138.py.
    assert "if(!plan || !plan.id || !_isPdf || loading) return;/* v3.9.137 P2" not in index_html
    assert "intrinsic_w: pageDims.baseWidth" not in index_html
    assert "v3.9.1138 GF 28./29.11.2026 Punkt 5 (A55 Z2): Ansehen schreibt nichts mehr." in index_html


def test_ebene_edit_sets_gewerk(index_html):
    # P1 (Auditor B): Ebene-Edit setzt gewerk (kanonisch) + value gewerk||layer
    # v3.9.925 NACHGEZOGEN - nicht abgeschwaecht. Hier stand der Wert-Ausdruck
    # woertlich, samt onChange. v3.9.925 hat ihn zu `ed.gewerk||ed.layer||""`
    # gemacht, weil ein Ticket mit einem Gewerk-FREITEXT (z.B. "Elektro
    # komplett") im Feld die erste Ebene zeigte, waehrend Liste, PDF-Report und
    # XLS-Export die Spalte LEER liessen - der Bildschirm widersprach dem
    # abgelegten Beleg. Der Riegel wurde dadurch rot, obwohl seine Aussage
    # unveraendert gilt: das dritte Mal an einem Tag, dass ein Riegel rot wird,
    # WEIL DER CODE BESSER WIRD.
    #
    # Gesichert wird jetzt die Eigenschaft, nicht die Schreibweise:
    #   der Wert liest gewerk ZUERST, dann layer  (kanonische Reihenfolge)
    #   der onChange setzt BEIDE Felder            (sonst driften sie)
    i = index_html.index("value: ed.gewerk")
    zelle = index_html[i:i + 220]
    assert zelle.startswith("value: ed.gewerk||ed.layer"), (
        "Der Ebenen-Wert liest nicht mehr gewerk zuerst: " + zelle[:60])
    assert "setEd(p=>({...p,layer:e.target.value,gewerk:e.target.value}))" in zelle, (
        "Der Ebenen-Wechsel setzt nicht mehr BEIDE Felder - gewerk und layer "
        "wuerden auseinanderlaufen.")
    # updateTicket PUT persistiert gewerk+layer
    # v3.9.180: updateTicket-Rewrite (Journal-Auto-Log) nutzt _u statt u; Ebene wird weiterhin persistiert.
    assert 'gewerk:_u.gewerk||_u.layer||"",layer:_u.layer||""' in index_html


def test_layerbar_count_uses_gewerk(index_html):
    # P2: Layer-Bar-Count konsistent mit Sichtbarkeit (gewerk||layer)
    assert "allTickets.filter(t=>(t.gewerk||t.layer)===l.id).length" in index_html


def test_sync_tier_functional(index_html):
    # "tier anpassen": orange-Stufe echt — Ticket-ID im Sync-Queue → orange Rand
    assert 'const _isUnsynced = (pendingIds && pendingIds.has && pendingIds.has(ticket.id)) || ticket.push_pending || ticket._offline;' in index_html
    assert "const [_pendingTicketIds,_setPendingTicketIds]=_react.useState.call(void 0, ()=>new Set());" in index_html
    assert "pendingIds: _pendingTicketIds," in index_html
    # v3.9.184: Signatur um Pin-Drag-Props erweitert (draggable, pctFromClient, onPinMove)
    # v3.9.1125: + gesperrt (gesetzter Pin, Rolle darf nicht verschieben -> Hinweis statt Ziehen)
    assert "function PlanCanvasPinMarker({ticket, idx, isSelected, xPct, yPct, onClick, layers, monteure, zoom, pendingIds, draggable, pctFromClient, onPinMove, gesperrt})" in index_html
