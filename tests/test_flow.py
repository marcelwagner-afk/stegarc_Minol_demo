"""End-to-End-Tests: vier Business Cases vom Lead bis zum Geldeingang, mit Varianten."""
import os
import tempfile
from datetime import datetime, timedelta

os.environ["MINOL_DB"] = os.path.join(tempfile.mkdtemp(), "t.db")
from app import api  # noqa: E402


def call(method, path, body=None, ok=True, query=None):
    s, r = api.dispatch(method, path, query, body, "Test")
    assert (s == 200) == ok, (path, s, r)
    return r


def P(path, body=None, ok=True):
    return call("POST", path, body, ok)


def G(path, query=None):
    return call("GET", path, query=query)


def reset(phase):
    P("/api/admin/reset")
    P(f"/api/transition/phase/{phase}")


def order_from_lead(lid):
    q = P(f"/api/leads/{lid}/quote")["id"]
    return P(f"/api/quotes/{q}/accept")


def resolve_checks(o):
    while o["step"] == 4:
        c = next(c for c in o["checks"] if c["result"] not in ("ok", "freigegeben"))
        decision = next(iter(api.wf.DECISIONS[c["code"]]))
        if c["code"] == "bonitaet":
            decision = "approve"
        o = P(f"/api/orders/{o['id']}/decide", {"code": c["code"], "decision": decision})
    return o


def schedule(o, confirm_link=True):
    if o["step"] == 6 and not o["partner_id"]:
        best = next(p for p in o["partner_proposals"] if p["eligible"])
        o = P(f"/api/orders/{o['id']}/partner", {"partner_id": best["partner"]["id"]})
    tech = next(t for t in G("/api/meta")["technicians"] if t["partner_id"] == o["partner_id"])
    when = (datetime.fromisoformat(G("/api/meta")["today"]) + timedelta(days=3)).strftime("%Y-%m-%dT09:00")
    o = P(f"/api/orders/{o['id']}/accept", {"technician_id": tech["id"], "appointment": when})
    if o["confirm_token"] and confirm_link:
        P("/api/confirm", {"order": o["id"], "token": o["confirm_token"]})
    else:
        P(f"/api/orders/{o['id']}/confirm")
    return G(f"/api/orders/{o['id']}")


def visit_until_done(o):
    o = P(f"/api/orders/{o['id']}/simulate")
    while o["step"] == 7 and o["status"] == "Folgetermin nötig":
        o = schedule(o)
        o = P(f"/api/orders/{o['id']}/simulate")
    if o["step"] == 9 and o["status"].startswith("Nacharbeit"):  # einzelnes Gerät sendet nicht
        o = P(f"/api/orders/{o['id']}/rework", {"action": "relearn"})
    return o


def test_case1_funkumruestung_heute_mit_nacharbeit_und_mahnung():
    reset("heute")
    o = order_from_lead("L-5001")
    assert o["sap_sales_order"] and not o["st_sales_order"]
    assert any(c["code"] == "technik" and "Altprozess" in c["note"] for c in o["checks"])  # Altprozess prüft keine Technik
    assert o["step"] == 6 and o["partner_id"] == "P-01"  # Z-Programm setzt automatisch
    assert o["priority"] == "dringend"  # Funkpflicht 31.12.2026
    o = schedule(o, confirm_link=False)
    o = P(f"/api/orders/{o['id']}/simulate")
    assert o["status"] == "Folgetermin nötig" and any(u["status"] == "folgetermin" for u in o["units"])
    o = schedule(o, confirm_link=False)
    o = P(f"/api/orders/{o['id']}/simulate")
    # ohne Gateway kein Funkempfang: Nacharbeit
    assert o["step"] == 9 and o["status"].startswith("Nacharbeit") and "Gateway" in o["blocked_reason"]
    P(f"/api/orders/{o['id']}/rework", {"action": "relearn"}, ok=False)
    o = P(f"/api/orders/{o['id']}/rework", {"action": "gateway"})
    if o["step"] == 9:
        o = P(f"/api/orders/{o['id']}/rework", {"action": "relearn"})
    assert o["step"] == 11, o["status"]
    inv = o["invoices"][0]
    codes = {l["code"] for l in inv["lines"]}
    assert {"HKV", "HKV-M", "FF", "FT", "GW"} <= codes  # Kauf, Montage, Fernfühler, Folgetermin, Gateway-Nachtrag
    assert inv["einvoice"].startswith("XRechnung")
    assert o["credit_notes"] and o["credit_notes"][0]["net"] > 0
    assert any(c["kind"] == "Wartungsvertrag" and c["status"] == "aktiv" for c in o["contracts"])
    P("/api/clock", {"days": 30})  # 16 Tage überfällig: Mahnstufe 1
    o = G(f"/api/orders/{o['id']}")
    assert o["invoices"][0]["dunning"] == 1
    P(f"/api/invoices/{inv['id']}/pay", {"amount": 500})
    assert G(f"/api/orders/{o['id']}")["invoices"][0]["status"] == "teilbezahlt"
    rest = G(f"/api/orders/{o['id']}")["invoices"][0]
    P(f"/api/invoices/{inv['id']}/pay", {"amount": rest["gross"] - rest["paid"]})
    o = G(f"/api/orders/{o['id']}")
    assert o["done_at"] and o["step"] == 12
    kinds = {f["kind"] for f in o["followups"]}
    assert {"Eichtausch", "Erste Heizkostenabrechnung", "Jahresrechnung Wartungsvertrag"} <= kinds
    assert all(o["systems"][str(k)] == "sap" for k in (3, 4, 5, 6, 8, 10))


def test_case2_neubau_mietservice_zielbild_lastschrift_und_ruecklastschrift():
    reset("ziel")
    o = order_from_lead("L-5002")
    assert not o["sap_sales_order"] and o["st_sales_order"].startswith("KA-")
    assert o["step"] == 6 and not o["partner_id"]  # STEGARC schlägt vor, Mensch entscheidet
    o = schedule(o)
    assert o["partner"]["rwm_cert"] == 1  # Rauchwarnmelder: nur DIN-14676-Fachkraft
    o = visit_until_done(o)
    assert o["step"] == 11
    inv = o["invoices"][0]
    assert inv["kind"] == "Mietservice" and inv["method"] == "Lastschrift"
    assert any("1. Vertragsjahr" in l["text"] for l in inv["lines"])
    P("/api/clock", {"days": 15})  # Einzug zur Fälligkeit
    o = G(f"/api/orders/{o['id']}")
    assert o["done_at"] and o["invoices"][0]["status"] == "bezahlt"
    P(f"/api/invoices/{inv['id']}/return")
    o = G(f"/api/orders/{o['id']}")
    assert o["step"] == 11 and o["invoices"][0]["status"] == "Rücklastschrift"
    P(f"/api/invoices/{inv['id']}/pay", {"amount": o["invoices"][0]["gross"]})
    o = G(f"/api/orders/{o['id']}")
    assert o["step"] == 12 and o["invoices"][0]["status"] == "bezahlt"
    assert {"Ferninspektion Rauchwarnmelder", "Jahresrechnung Mietvertrag"} <= {f["kind"] for f in o["followups"]}
    assert all(o["systems"][str(k)] == "stegarc" for k in (3, 4, 5, 6, 8, 10, 12))
    assert any(e["system"] == "SAP" and "FI" in e["text"] for e in o["events"])  # FI bleibt in SAP


def test_case2_fussbodenheizung_und_bonitaet():
    reset("entkoppeln")
    lid = P("/api/portal/leads", {"customer": "Neubau Test GmbH", "street": "Neue Mitte 1", "plz": "60311", "city": "Frankfurt",
                                  "units": 4, "heating": "Fußbodenheizung", "case_type": "umruestung",
                                  "items": [{"material": "HKV", "per_unit": 2}]})["id"]
    o = order_from_lead(lid)
    open_ = {c["code"] for c in o["checks"] if c["result"] not in ("ok", "freigegeben")}
    assert "technik" in open_
    o = resolve_checks(o)
    assert o["totals"].get("WMZ") == 4 and "HKV" not in o["totals"]


def test_case3_rwm_service_parallel_abweichung_und_umschalten():
    reset("layer")
    o = order_from_lead("L-5003")
    assert any(c["code"] == "bonitaet" and c["result"] == "entscheidung" for c in o["checks"])  # Score 540
    o = resolve_checks(o)
    # Z-Programm wählt P-01 ohne DIN-14676-Fachkraft, STEGARC empfiehlt einen qualifizierten Partner
    assert o["partner_id"] == "P-01"
    rec = [r for r in G("/api/transition")["recon"] if r["process"] == "disposition"][0]
    assert rec["diff"] == 1
    P("/api/transition/process/disposition", {"mode": "stegarc"}, ok=False)
    P(f"/api/transition/recon/{rec['id']}/resolve", {"note": "Qualifikationsregel bestätigt"})
    P("/api/transition/process/disposition", {"mode": "stegarc"})
    P("/api/transition/process/rueckmeldung", {"mode": "stegarc"}, ok=False)  # nur aus Parallelbetrieb
    o = schedule(o)
    o = visit_until_done(o)
    inv = o["invoices"][0]
    assert inv["kind"] == "Servicevertrag"
    P("/api/clock", {"days": 40})
    assert G(f"/api/orders/{o['id']}")["invoices"][0]["dunning"] == 2  # Mahnstufe 2 mit Gebühr
    m = G("/api/monitor")
    assert any(a["title"] == "Zahlung überfällig" for a in m["process"]["alerts"])


def test_case4_eichtausch_aus_geraetestamm_kostenfrei():
    reset("entkoppeln")
    ids = P("/api/calibration/scan")["orders"]
    assert len(ids) == 1
    o = G(f"/api/orders/{ids[0]}")
    assert o["case_type"] == "eichtausch" and o["priority"] == "dringend"
    o = resolve_checks(o)
    o = schedule(o)
    o = visit_until_done(o)
    # Geräte und Tausch im Wartungsvertrag enthalten, berechnet wird nur der Folgetermin wegen Nichtantreffen
    assert [l["code"] for l in o["invoices"][0]["lines"]] == ["FT"]
    P("/api/clock", {"days": 15})  # Lastschrift zur Fälligkeit
    o = G(f"/api/orders/{o['id']}")
    assert o["done_at"]
    assert all(d["old_serial"] for d in o["devices"] if d["status"] == "montiert")
    st = G("/api/stamm")
    assert not any(r["next_calib"] <= "2026-12-31" for r in st["installed"] if r["property_id"] == "O-1004")
    assert P("/api/calibration/scan")["orders"] == []


def test_montage_regeln_und_app_sync():
    reset("ziel")
    o = schedule(order_from_lead("L-5001") if False else resolve_checks(order_from_lead("L-5001")))
    oid = o["id"]
    acts = [{"id": "a", "order": oid, "action": "unit", "body": {"unit": "W01", "result": "erledigt"}},
            {"id": "b", "order": oid, "action": "device", "body": {"unit": "W01", "kind": "HKV", "serial": "HKV-T-1"}},
            {"id": "c", "order": oid, "action": "unit", "body": {"unit": "W02", "result": "nicht_montierbar"}},
            {"id": "d", "order": oid, "action": "unit", "body": {"unit": "W02", "result": "verweigert", "note": "Mieter lehnt ab"}},
            {"id": "e", "order": oid, "action": "unit", "body": {"unit": "W02", "result": "nicht_montierbar"}}]
    r = P("/api/sync", {"client_id": "x", "actions": acts})["results"]
    assert [x["ok"] for x in r] == [False, True, False, True, True]
    assert P("/api/sync", {"client_id": "x", "actions": acts})["results"] == r  # idempotent
    P(f"/api/orders/{oid}/device", {"unit": "W01", "kind": "HKV", "serial": "HKV-T-1"}, ok=False)  # doppelt
    P(f"/api/orders/{oid}/device", {"unit": "W01", "kind": "HKV", "serial": "HKV-T-9", "extra": True}, ok=False)  # ohne Grund


def test_monitoring_snowflake_ledger_zcode():
    m = G("/api/monitor")
    assert {s["name"] for s in m["infra"]} >= {"SAP S/4HANA", "Snowflake", "Minol Connect", "STEGARC-Engine"}
    sf = P("/api/snowflake/sync")
    assert sf["syncs"] and sf["tables"][0]["rows"] > 0
    assert G("/api/ledger")["by_system"]
    z = P("/api/zcode/analyze", {"source": G("/api/zcode/sample")["source"], "use_llm": False})
    assert z["object"] == "Z_MONT_PARTNER_SEL" and "VBAK" in z["writes"]
    assert G("/api/worklist", {"role": "lead"}) is not None


def test_wissen():
    from app import api
    s, o = api.dispatch("GET", "/api/wissen", {})
    assert s == 200 and o["entries"] >= 10
    s, a = api.dispatch("GET", "/api/wissen", {"q": "Mieter nicht angetroffen"})
    assert a["hits"][0]["source"] == "Z_SVO_STATUS"
    s, a = api.dispatch("GET", "/api/wissen", {"q": "Quantenphysik"})
    assert a["hits"] == []


def test_agents():
    from app import api
    s, o = api.dispatch("GET", "/api/agents", {})
    assert s == 200 and len(o["agents"]) == 8
    assert all(a["pay"] == 0 for a in o["agents"])
    assert {a["id"] for a in o["agents"] if a["book"]} == {"gutschrift", "zahlung"}


def test_sapwissen():
    from app import api
    s, o = api.dispatch("GET", "/api/sapwissen", {})
    assert s == 200 and o["total"] == 13 and o["mapped"] == 0
    for _ in range(4):
        s, o = api.dispatch("POST", "/api/sapwissen/faktura", {}, {})
    assert next(p for p in o["processes"] if p["process"] == "faktura")["stage"] == 3 and o["mapped"] == 1


def test_twin():
    reset("layer")
    P("/api/admin/demoday")
    t = G("/api/twin")
    assert len(t["steps"]) == 12 and t["orders"] >= 1
    m = G("/api/mining")
    assert m["objects"][0]["type"] == "Auftrag" and m["variants"]
    r = G("/api/rootcause")
    assert r["open"] >= 1 and r["factors"]
    w = G("/api/whatif", {"units": "4000", "per_job": "10", "cap": "50"})
    assert w["best"]["jobs"] == 440.0 and w["worst"]["jobs"] == 500.0
    assert w["worst"]["capacity"] < w["best"]["capacity"]


def test_erp_abrechnung_einkauf_hauptbuch():
    """Abrechnungskette, Einkauf und Hauptbuch, im Altsystem und nach Vollablösung."""
    from app import api
    api.dispatch("POST", "/api/admin/reset", {}, {})
    s, o = api.dispatch("GET", "/api/abrechnung", {})
    assert s == 200 and o["properties"]
    pid = o["properties"][0]["id"]
    assert api.dispatch("POST", f"/api/abrechnung/{pid}/schaetzen", {}, {})[0] == 200
    s, calc = api.dispatch("POST", f"/api/abrechnung/{pid}/berechnen", {}, {})
    assert s == 200 and calc["total"] > 0 and 0 < calc["ww_share"] < 1
    assert 0 <= calc["co2"]["landlord_share"] <= 0.95
    assert abs(calc["co2"]["landlord_eur"] + calc["co2"]["tenant_eur"] - calc["co2"]["cost"]) < 0.05
    s, rel = api.dispatch("POST", f"/api/abrechnung/{pid}/freigeben", {}, {})
    assert s == 200 and rel["invoice"].startswith("RE-")
    s, u = api.dispatch("POST", "/api/uvi/senden", {}, {})
    assert s == 200 and u["sent"] > 0
    s, b = api.dispatch("POST", "/api/einkauf/bestellen", {}, {"all": True})
    assert s == 200 and b["orders"]
    assert api.dispatch("POST", f"/api/einkauf/{b['orders'][0]}/wareneingang", {}, {})[0] == 200
    # Vollablösung: STEGARC-Hauptbuch führt, Soll = Haben
    s, _ = api.dispatch("POST", "/api/transition/phase/voll", {}, {})
    assert s == 200
    s, hb = api.dispatch("GET", "/api/hauptbuch", {})
    assert s == 200 and hb["mode"] == "stegarc"
    pid2 = o["properties"][1]["id"]
    # Ausreißer werden geprüft und bestätigt, fehlende Werte geschätzt
    for r in api.dispatch("GET", f"/api/abrechnung/{pid2}", {})[1]["check"]["rows"]:
        if r["issue"] and "Median" in r["issue"]:
            assert api.dispatch("POST", f"/api/abrechnung/{pid2}/bestaetigen", {}, {"unit": r["unit"]})[0] == 200
    api.dispatch("POST", f"/api/abrechnung/{pid2}/schaetzen", {}, {})
    for st in ("berechnen", "freigeben"):
        assert api.dispatch("POST", f"/api/abrechnung/{pid2}/{st}", {}, {})[0] == 200
    s, hb = api.dispatch("GET", "/api/hauptbuch", {})
    assert hb["balance"]["balanced"] and hb["balance"]["docs"] > 0
