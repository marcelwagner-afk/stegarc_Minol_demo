import os, tempfile
os.environ["MINOL_DB"] = os.path.join(tempfile.mkdtemp(), "t.db")
from datetime import datetime, timedelta
from fastapi.testclient import TestClient
from app.main import app

c = TestClient(app)
H = {"x-user": "Test"}

def post(path, body=None, ok=True):
    r = c.post(path, json=body or {}, headers=H)
    assert (r.status_code == 200) == ok, r.text
    return r.json()

def test_full_montage_flow():
    c.post("/api/admin/reset")
    # Schritt 1: Portal
    q = post("/api/portal/quotes", {"customer": "Test eG", "street": "Teststr. 1", "plz": "70173", "city": "Stuttgart",
        "kind": "MFH", "units": 3, "items": [{"material": "HKV", "qty": 3}, {"material": "RWM", "qty": 6}]})
    # unvollständig wird abgelehnt
    post("/api/portal/quotes", {"customer": "X", "items": [{"material": "HKV", "qty": 1}]}, ok=False)
    # Schritte 2-4
    o = post(f"/api/quotes/{q['id']}/accept")
    oid = o["id"]
    assert o["sap_sales_order"] and o["sap_service_order"]
    assert o["step"] == 4 and o["status"] == "Umlagerung bestätigen"  # Lager Süd hat nur 4 RWM
    o = post(f"/api/orders/{oid}/transfer")
    assert o["step"] == 5
    best = next(p for p in o["partner_proposals"] if p["eligible"])
    post(f"/api/orders/{oid}/partner", {"partner_id": "P-05"}, ok=False)  # falsche Region
    o = post(f"/api/orders/{oid}/partner", {"partner_id": best["partner"]["id"]})
    assert o["step"] == 6
    tech = next(t for t in c.get("/api/meta").json()["technicians"] if t["partner_id"] == best["partner"]["id"])
    when = (datetime.now() + timedelta(days=2)).strftime("%Y-%m-%dT%H:%M")
    o = post(f"/api/orders/{oid}/accept", {"technician_id": tech["id"], "appointment": when})
    r = c.get(f"/api/confirm/{oid}/{o['confirm_token']}")
    assert "bestätigt" in r.text
    # Offline-Sync der App
    acts = [{"id": "a1", "order": oid, "action": "start"}]
    acts += [{"id": f"d{i}", "order": oid, "action": "device", "body": {"kind": "HKV" if i < 3 else "RWM", "serial": f"DEV{i:06d}", "unit": f"Whg {i%3+1}"}} for i in range(9)]
    acts += [{"id": "early", "order": oid, "action": "complete", "body": {"signature": "Max Test"}}]
    res = post("/api/sync", {"client_id": "phone1", "actions": acts})["results"]
    assert all(r["ok"] for r in res[:-1]) and not res[-1]["ok"]  # Fotos fehlen
    acts = [{"id": f"p{i}", "order": oid, "action": "photo", "body": {"unit": f"Whg {i+1}", "name": "x.jpg", "data": "data:,"}} for i in range(3)]
    acts += [{"id": "fin", "order": oid, "action": "complete", "body": {"signature": "Max Test"}}]
    res = post("/api/sync", {"client_id": "phone1", "actions": acts})["results"]
    assert all(r["ok"] for r in res), res
    # Idempotent
    res = post("/api/sync", {"client_id": "phone1", "actions": acts})["results"]
    assert all(r["ok"] for r in res)
    o = c.get(f"/api/orders/{oid}").json()
    assert o["step"] == 9 and o["done_at"] and o["status"] == "Abgeschlossen"
    cnf = c.get("/sap/opu/odata/sap/API_SERVICE_CONFIRMATION_SRV/A_ServiceConfirmation").json()["d"]["results"]
    assert cnf[0]["ServiceOrder"] == o["sap_service_order"] and len(cnf[0]["Payload"]["devices"]) == 9
    k = c.get("/api/kpis").json()
    assert k["done"] == 1

def test_worklist_copilot_zcode():
    assert c.get("/api/worklist?role=service").json()
    cp = c.post("/api/copilot/ticket/TK-77412").json()
    assert cp["facts"]["Ticket"] == "TK-77412"
    src = c.get("/api/zcode/sample").json()["source"]
    z = c.post("/api/zcode/analyze", json={"source": src, "use_llm": False}).json()
    assert z["object"] == "Z_MONT_PARTNER_SEL" and "VBAK" in z["writes"] and "ZMONT_PARTNER" in z["reads"]
    assert z["decision"] in ("cc", "st") and z["findings"]
