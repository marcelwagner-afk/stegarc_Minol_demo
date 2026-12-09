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


def new_order(plz="70173"):
    q = post("/api/portal/quotes", {"customer": "Test eG", "street": "Teststr. 1", "plz": plz, "city": "Stuttgart",
             "kind": "MFH", "units": 3, "service": "Umrüstung auf Funk",
             "items": [{"material": "HKV", "qty": 3}, {"material": "RWM", "qty": 6}]})
    return post(f"/api/quotes/{q['id']}/accept")


def finish(o, client="phone"):
    """Material, Partner (falls Entscheidung offen), Termin, App-Sync bis Abschluss."""
    oid = o["id"]
    if o["step"] == 4:
        o = post(f"/api/orders/{oid}/transfer")
    if o["step"] == 5:
        best = next(p for p in o["partner_proposals"] if p["eligible"])
        o = post(f"/api/orders/{oid}/partner", {"partner_id": best["partner"]["id"]})
    assert o["step"] == 6, o["status"]
    tech = next(t for t in c.get("/api/meta").json()["technicians"] if t["partner_id"] == o["partner_id"])
    when = (datetime.now() + timedelta(days=2)).strftime("%Y-%m-%dT%H:%M")
    o = post(f"/api/orders/{oid}/accept", {"technician_id": tech["id"], "appointment": when})
    if o["confirm_token"]:
        assert "bestätigt" in c.get(f"/api/confirm/{oid}/{o['confirm_token']}").text
    else:
        post(f"/api/orders/{oid}/confirm")
    acts = [{"id": "s", "order": oid, "action": "start"}]
    acts += [{"id": f"d{i}", "order": oid, "action": "device", "body": {"kind": "HKV" if i < 3 else "RWM",
              "serial": f"{oid}-{i:04d}", "unit": f"Whg {i % 3 + 1}"}} for i in range(9)]
    acts += [{"id": "early", "order": oid, "action": "complete", "body": {"signature": "Max Test"}}]
    res = post("/api/sync", {"client_id": client, "actions": acts})["results"]
    assert all(r["ok"] for r in res[:-1]) and not res[-1]["ok"]  # Fotos fehlen
    acts = [{"id": f"p{i}", "order": oid, "action": "photo", "body": {"unit": f"Whg {i+1}", "name": "x.jpg", "data": "data:,"}} for i in range(3)]
    acts += [{"id": "fin", "order": oid, "action": "complete", "body": {"signature": "Max Test"}}]
    assert all(r["ok"] for r in post("/api/sync", {"client_id": client, "actions": acts})["results"])
    assert all(r["ok"] for r in post("/api/sync", {"client_id": client, "actions": acts})["results"])  # idempotent
    o = c.get(f"/api/orders/{oid}").json()
    assert o["done_at"] and o["status"] == "Abgeschlossen"
    return o


def test_heute_alles_in_sap():
    c.post("/api/admin/reset")
    post("/api/transition/phase/heute")
    post("/api/portal/quotes", {"customer": "X", "items": [{"material": "HKV", "qty": 1}]}, ok=False)
    o = new_order()
    assert o["sap_sales_order"] and o["sap_service_order"] and not o["st_sales_order"]
    assert o["status"] == "Umlagerung bestätigen"  # Lager Süd hat nur 4 Rauchwarnmelder
    o = post(f"/api/orders/{o['id']}/transfer")
    assert o["step"] == 6 and o["partner_id"] == "P-01"  # Z-Programm setzt automatisch
    o = finish(o, "h1")
    assert set(o["systems"][k] for k in "2345") == {"sap"} and o["systems"]["9"] == "sap"
    cnf = c.get("/sap/opu/odata/sap/API_SERVICE_CONFIRMATION_SRV/A_ServiceConfirmation").json()["d"]["results"]
    assert cnf[-1]["ServiceOrder"] == o["sap_service_order"] and len(cnf[-1]["Payload"]["devices"]) == 9


def test_zielbild_stegarc_fuehrend():
    c.post("/api/admin/reset")
    post("/api/transition/phase/ziel")
    o = new_order()
    assert not o["sap_sales_order"] and o["st_sales_order"].startswith("KA-") and o["st_service_order"].startswith("MA-")
    o = post(f"/api/orders/{o['id']}/transfer")
    assert o["step"] == 5  # STEGARC schlägt vor, Disposition entscheidet
    post(f"/api/orders/{o['id']}/partner", {"partner_id": "P-05"}, ok=False)  # falsche Region
    o = finish(o, "z1")
    assert o["systems"]["9"] == "stegarc"
    assert any("Fakturavorlage" in e["text"] and e["system"] == "SAP" for e in o["events"])
    s = c.get("/api/transition").json()
    assert s["share_stegarc"] == 1.0 and "Z_MONT_PARTNER_SEL" in s["z_retired"]


def test_parallelbetrieb_und_umschaltregeln():
    c.post("/api/admin/reset")
    post("/api/transition/phase/heute")
    post("/api/transition/process/partnerwahl", {"mode": "stegarc"}, ok=False)  # nicht ohne Parallelbetrieb
    post("/api/transition/process/partnerwahl", {"mode": "parallel"})
    post("/api/transition/process/partnerwahl", {"mode": "stegarc"}, ok=False)  # noch kein Fall
    o = new_order()
    post(f"/api/orders/{o['id']}/transfer")
    s = c.get("/api/transition").json()
    rec = [r for r in s["recon"] if r["process"] == "partnerwahl"][0]
    if rec["diff"]:
        post("/api/transition/process/partnerwahl", {"mode": "stegarc"}, ok=False)  # offene Abweichung
        assert c.get("/api/worklist?role=lead").json()[0]["type"] == "recon"
        post(f"/api/transition/recon/{rec['id']}/resolve", {"note": "Kapazitätsregel bestätigt"})
    s = post("/api/transition/process/partnerwahl", {"mode": "stegarc"})
    assert [p for p in s["processes"] if p["process"] == "partnerwahl"][0]["mode"] == "stegarc"
    # Abhängigkeit: Kundenauftrag nicht auf STEGARC, solange der Serviceauftrag in SAP läuft
    post("/api/transition/process/kundenauftrag", {"mode": "parallel"})
    post(f"/api/orders/{new_order()['id']}/transfer")
    post("/api/transition/process/kundenauftrag", {"mode": "stegarc"}, ok=False)
    # Rückweg geht immer
    post("/api/transition/process/partnerwahl", {"mode": "sap"})
    post("/api/transition/process/abrechnung", {"mode": "parallel"}, ok=False)


def test_worklist_copilot_zcode():
    assert c.get("/api/worklist?role=service").json()
    assert c.post("/api/copilot/ticket/TK-77412").json()["facts"]["Ticket"] == "TK-77412"
    src = c.get("/api/zcode/sample").json()["source"]
    z = c.post("/api/zcode/analyze", json={"source": src, "use_llm": False}).json()
    assert z["object"] == "Z_MONT_PARTNER_SEL" and "VBAK" in z["writes"] and "ZMONT_PARTNER" in z["reads"]
    assert z["decision"] in ("cc", "st") and z["findings"]
