"""HTTP-Schnittstelle der Minol-Montageplattform."""
import json
import os

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import db, llm, transition as tr, workflow as wf, zcode
from .sap import adapter

STATIC = os.path.join(os.path.dirname(__file__), "..", "static")
TEAMS = os.path.join(os.path.dirname(__file__), "..", "teams")
app = FastAPI(title="Brunata Minol Montageplattform (Prototyp)", version="0.1")
db.init()


@app.exception_handler(wf.RuleError)
async def rule_error(_, e: wf.RuleError):
    return JSONResponse({"error": str(e)}, status_code=422)


@app.middleware("http")
async def token_guard(request: Request, call_next):
    """Optionaler Schutz für Freigaben im Netz: APP_TOKEN setzen, dann ?token=… oder Header X-Token."""
    tok = os.environ.get("APP_TOKEN")
    if tok and request.url.path.startswith(("/api", "/sap")) and not request.url.path.startswith("/api/confirm"):
        given = request.headers.get("x-token") or request.query_params.get("token")
        if given != tok:
            return JSONResponse({"error": "Zugang verweigert"}, status_code=401)
    return await call_next(request)


def actor(req: Request, default="Anwender"):
    return req.headers.get("x-user") or default


def order_view(con, oid):
    o = wf.get_order(con, oid)
    o["property"] = db.row(con, "SELECT * FROM properties WHERE id=?", o["property_id"])
    o["partner"] = db.row(con, "SELECT * FROM partners WHERE id=?", o["partner_id"]) if o["partner_id"] else None
    o["technician"] = db.row(con, "SELECT * FROM technicians WHERE id=?", o["technician_id"]) if o["technician_id"] else None
    o["events"] = db.rows(con, "SELECT * FROM events WHERE order_id=? ORDER BY id", oid)
    o["devices"] = db.rows(con, "SELECT kind,serial,unit,scanned_at FROM devices WHERE order_id=? ORDER BY id", oid)
    o["photos"] = db.rows(con, "SELECT id,unit,name,taken_at FROM photos WHERE order_id=?", oid)
    o["step_name"] = wf.STEP_NAME[o["step"]]
    o["systems"] = json.loads(o["systems"] or "{}")
    o["recon"] = db.rows(con, "SELECT * FROM recon WHERE order_id=? ORDER BY id", oid)
    if o["step"] == 4 and not o["done_at"]:
        o["material_plan"] = wf.material_plan(con, oid)
    if o["step"] == 5:
        o["partner_proposals"] = wf.partner_proposals(con, oid)
    if o["step"] >= 8:
        o["completeness"] = wf.completeness(con, oid)
    o["confirm_token"] = o["blocked_reason"] if o["step"] == 6 and o["appointment"] else None
    return o


# ---------- Stammdaten und Übersicht ----------
@app.get("/api/meta")
def meta():
    with db.tx() as con:
        return {"steps": wf.STEPS, "modes_now": tr.modes(con), "process_labels": {k: v["label"] for k, v in tr.PROCESSES.items()},
                "materials": wf.MATERIAL, "short": wf.SHORT, "services": wf.SERVICES, "sap": adapter().name, "llm": llm.available(),
                "partners": db.rows(con, "SELECT * FROM partners"),
                "technicians": db.rows(con, "SELECT * FROM technicians"),
                "warehouses": db.rows(con, "SELECT * FROM warehouses")}


@app.get("/api/kpis")
def kpis():
    with db.tx() as con:
        return wf.kpis(con)


@app.get("/api/stock")
def stock():
    with db.tx() as con:
        return db.rows(con, "SELECT s.*, w.name FROM stock s JOIN warehouses w ON w.id=s.warehouse_id ORDER BY w.id, material")


@app.get("/api/quotes")
def quotes():
    with db.tx() as con:
        qs = db.rows(con, "SELECT q.*, p.street, p.city, p.kind, p.units FROM quotes q JOIN properties p ON p.id=q.property_id ORDER BY q.created_at DESC")
        for q in qs:
            q["items"] = json.loads(q["items"])
        return qs


class QuoteIn(BaseModel):
    customer: str
    street: str = ""
    plz: str = ""
    city: str = ""
    kind: str = "MFH"
    units: int = 0
    access_note: str = ""
    service: str = "Umrüstung auf Funk"
    items: list[dict]


@app.post("/api/portal/quotes")
def portal_quote(q: QuoteIn, req: Request):
    with db.tx() as con:
        qid = wf.create_quote(con, q.customer, q.model_dump(), q.items, actor(req, "Portal"), q.service)
        return {"id": qid}


@app.post("/api/quotes/{qid}/accept")
def accept(qid: str, req: Request):
    with db.tx() as con:
        oid = wf.accept_quote(con, qid, actor(req, "Innendienst"))
        return order_view(con, oid)


@app.get("/api/orders")
def orders(step: int | None = None, partner: str | None = None, technician: str | None = None):
    with db.tx() as con:
        sql = "SELECT o.*, p.street, p.city, p.plz, p.kind, p.units FROM orders o JOIN properties p ON p.id=o.property_id WHERE 1=1"
        args = []
        for col, val in (("o.step", step), ("o.partner_id", partner), ("o.technician_id", technician)):
            if val is not None:
                sql += f" AND {col}=?"
                args.append(val)
        out = db.rows(con, sql + " ORDER BY o.updated_at DESC", *args)
        for o in out:
            o["items"] = json.loads(o["items"])
            o["step_name"] = wf.STEP_NAME[o["step"]]
        return out


@app.get("/api/orders/{oid}")
def order(oid: str):
    with db.tx() as con:
        return order_view(con, oid)


class Body(BaseModel):
    partner_id: str | None = None
    technician_id: str | None = None
    appointment: str | None = None
    kind: str | None = None
    serial: str | None = None
    unit: str | None = None
    name: str | None = None
    data: str | None = None
    signature: str | None = None
    ts: str | None = None


ACTIONS = {
    "transfer": lambda con, oid, b, a: wf.confirm_transfer(con, oid, a),
    "recheck": lambda con, oid, b, a: wf.check_material(con, oid, a),
    "partner": lambda con, oid, b, a: wf.assign_partner(con, oid, b.partner_id, a),
    "accept": lambda con, oid, b, a: wf.partner_accept(con, oid, b.technician_id, b.appointment, a),
    "confirm": lambda con, oid, b, a: wf.confirm_appointment(con, oid, None, a),
    "start": lambda con, oid, b, a: wf.start_job(con, oid, a),
    "device": lambda con, oid, b, a: wf.add_device(con, oid, b.kind, b.serial or "", b.unit, a, b.ts),
    "photo": lambda con, oid, b, a: wf.add_photo(con, oid, b.unit, b.name, b.data, a, b.ts),
    "complete": lambda con, oid, b, a: wf.complete_job(con, oid, b.signature, a),
    "resend": lambda con, oid, b, a: wf.post_to_sap(con, oid, a),
}


@app.post("/api/orders/{oid}/{action}")
def act(oid: str, action: str, body: Body, req: Request):
    if action not in ACTIONS:
        raise HTTPException(404, "Aktion unbekannt")
    with db.tx() as con:
        ACTIONS[action](con, oid, body, actor(req))
        return order_view(con, oid)


@app.get("/api/confirm/{oid}/{token}", response_class=HTMLResponse)
def customer_confirm(oid: str, token: str):
    """Link für Hausverwaltung oder Mieter: bestätigt den vorgeschlagenen Termin."""
    try:
        with db.tx() as con:
            wf.confirm_appointment(con, oid, token, "Kunde (Link)")
            o = wf.get_order(con, oid)
        msg = f"Danke. Der Termin am {o['appointment'].replace('T', ' um ')} Uhr ist bestätigt."
    except wf.RuleError as e:
        msg = str(e)
    return f"<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width'><body style='font:18px system-ui;padding:32px'><h1>Montagetermin</h1><p>{msg}</p>"


class SyncIn(BaseModel):
    client_id: str
    actions: list[dict]


@app.post("/api/sync")
def sync(s: SyncIn, req: Request):
    """Offline-Warteschlange der Techniker-App. Jede Aktion trägt eine eindeutige id → idempotent."""
    results = []
    for a in s.actions:
        key = f"{s.client_id}:{a.get('id')}"
        with db.tx() as con:
            seen = db.row(con, "SELECT result FROM sync_log WHERE client_id=?", key)
            if seen:
                results.append({"id": a.get("id"), **json.loads(seen["result"])})
                continue
            try:
                fn = ACTIONS[a["action"]]
                fn(con, a["order"], Body(**a.get("body", {})), a.get("actor") or actor(req, "Techniker"))
                res = {"ok": True}
            except (wf.RuleError, KeyError) as e:
                res = {"ok": False, "error": str(e)}
            con.execute("INSERT INTO sync_log VALUES(?,?,?)", (key, db.now(), json.dumps(res)))
            results.append({"id": a.get("id"), **res})
    return {"results": results}


# ---------- Arbeitsplatz ----------
@app.get("/api/worklist")
def worklist(role: str = "dispo"):
    with db.tx() as con:
        items = []
        if role in ("dispo", "lead"):
            for o in db.rows(con, "SELECT o.*, p.street, p.city FROM orders o JOIN properties p ON p.id=o.property_id WHERE done_at IS NULL"):
                need = o["step"] in (4, 5) or o["status"] in ("Fehler SAP", "Rückmeldung fehlgeschlagen")
                items.append({"type": "order", "id": o["id"], "title": f"{o['id']} {o['street']}",
                              "sub": f"Schritt {o['step']}: {o['status']}", "prio": "Entscheidung" if need else "läuft",
                              "systems": systems_for(con, o["step"]), "action_needed": need})
            if role == "lead":
                for r in db.rows(con, "SELECT * FROM recon WHERE diff=1 AND resolved=0"):
                    items.append({"type": "recon", "id": str(r["id"]), "title": f"Abweichung {tr.PROCESSES[r['process']]['label']}",
                                  "sub": f"{r['order_id']}: {r['note']}", "prio": "Parallelbetrieb",
                                  "systems": ["SAP", "STEGARC"], "action_needed": True})
        if role in ("service", "lead"):
            for t in db.rows(con, "SELECT * FROM tickets WHERE status='offen'"):
                items.append({"type": "ticket", "id": t["id"], "title": f"{t['id']} {t['subject']}", "sub": t["customer"],
                              "prio": "Ticket", "systems": ["Zendesk", "S/4HANA", "Snowflake"], "action_needed": True})
        if role == "service":
            for q in db.rows(con, "SELECT * FROM quotes WHERE status='offen'"):
                items.append({"type": "quote", "id": q["id"], "title": f"{q['id']} {q['customer']}", "sub": "Angebot aus Portal",
                              "prio": "Angebot", "systems": ["Portal", "Dynamics 365"], "action_needed": True})
        return sorted(items, key=lambda i: not i["action_needed"])


def systems_for(con, step):
    proc = wf.STEPS[step - 1][2]
    if proc == "portal":
        return ["Portal", "Dynamics 365"]
    if proc == "app":
        return ["STEGARC App"]
    m = tr.mode(con, proc)
    return {"sap": ["SAP", "STEGARC"], "parallel": ["SAP", "STEGARC"], "stegarc": ["STEGARC"]}[m]


# ---------- Protokoll: jede Aktion mit Person, System und Zugriffsweg ----------
PATHS = {"SAP": "SAP über freigegebene Schnittstelle (OData)", "STEGARC": "STEGARC-Engine",
         "STEGARC App": "STEGARC App → Engine", "Portal": "Minol-Portal über Konnektor"}


@app.get("/api/ledger")
def ledger(limit: int = 300):
    with db.tx() as con:
        rows = db.rows(con, "SELECT id, ts, order_id, step, actor, kind, text, system FROM events ORDER BY id DESC LIMIT ?", limit)
        for r in rows:
            r["path"] = PATHS.get(r["system"], r["system"])
        by_sys = db.rows(con, "SELECT system, COUNT(*) AS n FROM events GROUP BY system ORDER BY n DESC")
        per_order = db.rows(con, """SELECT o.id, o.done_at, SUM(e.system='SAP') AS sap, SUM(e.system LIKE 'STEGARC%') AS stegarc
                                    FROM orders o LEFT JOIN events e ON e.order_id=o.id GROUP BY o.id ORDER BY o.created_at""")
        return {"rows": rows, "by_system": by_sys, "per_order": per_order, "paths": PATHS}


@app.get("/api/ledger.csv")
def ledger_csv():
    import csv, io
    from fastapi.responses import Response
    data = ledger(100000)["rows"]
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";")
    w.writerow(["Zeit", "Auftrag", "Schritt", "Person", "System", "Zugriffsweg", "Aktion"])
    for r in reversed(data):
        w.writerow([r["ts"], r["order_id"], r["step"], r["actor"], r["system"], r["path"], r["text"]])
    return Response(buf.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": "attachment; filename=stegarc-protokoll.csv"})


# ---------- Ablöse-Cockpit ----------
@app.get("/api/transition")
def transition_view():
    with db.tx() as con:
        return tr.summary(con)


class ModeIn(BaseModel):
    mode: str


@app.post("/api/transition/phase/{name}")
def transition_phase(name: str, req: Request):
    with db.tx() as con:
        tr.apply_phase(con, name, actor(req, "Leitung"))
        return tr.summary(con)


@app.post("/api/transition/process/{process}")
def transition_set(process: str, m: ModeIn, req: Request):
    with db.tx() as con:
        tr.set_mode(con, process, m.mode, actor(req, "Leitung"))
        return tr.summary(con)


class NoteIn(BaseModel):
    note: str = ""


@app.post("/api/transition/recon/{rid}/resolve")
def transition_resolve(rid: int, n: NoteIn, req: Request):
    with db.tx() as con:
        tr.resolve(con, rid, actor(req, "Leitung"), n.note)
        return tr.summary(con)


@app.get("/api/tickets/{tid}")
def ticket(tid: str):
    with db.tx() as con:
        t = db.row(con, "SELECT * FROM tickets WHERE id=?", tid)
        if not t:
            raise HTTPException(404)
        related = db.rows(con, "SELECT o.id,o.status,o.step FROM orders o WHERE o.customer=?", t["customer"])
        return {**t, "related_orders": related}


@app.post("/api/copilot/{kind}/{oid}")
def copilot(kind: str, oid: str):
    """Zusammenfassung und nächster Schritt. Regelbasiert, mit Modell ausführlicher."""
    with db.tx() as con:
        if kind == "order":
            o = order_view(con, oid)
            facts = {"Auftrag": o["id"], "Kunde": o["customer"], "Objekt": f"{o['property']['street']}, {o['property']['city']}",
                     "Schritt": f"{o['step']} {o['step_name']}", "Status": o["status"],
                     "Letzte Ereignisse": [e["text"] for e in o["events"][-4:]]}
            hint = next_hint(o)
        else:
            t = ticket(oid)
            facts = {"Ticket": t["id"], "Kunde": t["customer"], "Anliegen": t["body"],
                     "Aufträge des Kunden": [f"{r['id']} {r['status']}" for r in t["related_orders"]] or ["keine"]}
            hint = "Antwort mit Bezug auf die Aufträge des Kunden entwerfen; Verbrauchsdaten in Snowflake prüfen."
    text = llm.complete("Du bist Assistent im Kundenservice eines Messdienstleisters. Fasse in 3 Sätzen zusammen "
                        "und schlage den nächsten Schritt vor. Nur aus den Fakten, nichts erfinden.",
                        json.dumps(facts, ensure_ascii=False)) if llm.available() else None
    return {"facts": facts, "hint": hint, "text": text, "source": "Sprachmodell" if text else "regelbasiert"}


def next_hint(o):
    if o["done_at"]:
        return "Abgeschlossen. Abrechnung läuft."
    s = o["step"]
    if s == 4:
        p = o.get("material_plan") or {}
        return "Umlagerung bestätigen." if p.get("feasible") else "Bestand nachbestellen, dann neu prüfen."
    if s == 5:
        best = next((x for x in o["partner_proposals"] if x["eligible"]), None)
        return f"Servicepartner {best['partner']['name']} zuweisen (Score {best['score']})." if best else "Kein zulässiger Servicepartner frei."
    return {2: "SAP-Fehler prüfen und erneut anlegen.", 6: "Auf Annahme und Terminbestätigung warten.",
            7: "Techniker startet am Termin.", 8: "Vollständigkeit vor Ort sicherstellen.",
            9: "Rückmeldung erneut senden."}.get(s, "")


# ---------- Z-Code ----------
class ZIn(BaseModel):
    source: str
    name: str | None = None
    use_llm: bool = True


@app.post("/api/zcode/analyze")
def z_analyze(z: ZIn):
    if len(z.source) > 200_000:
        raise HTTPException(413, "Quelltext zu groß")
    return zcode.analyze(z.source, z.name, z.use_llm)


@app.get("/api/zcode/sample")
def z_sample():
    return {"source": zcode.SAMPLE}


# ---------- SAP-Mock als OData-ähnliche Sicht ----------
@app.get("/sap/opu/odata/sap/API_SALES_ORDER_SRV/A_SalesOrder")
def sap_so():
    with db.tx() as con:
        return {"d": {"results": [{"SalesOrder": r["id"], "SoldToParty": r["customer"], "CreationDate": r["created_at"]}
                                  for r in db.rows(con, "SELECT * FROM sap_sales_orders")]}}


@app.get("/sap/opu/odata/sap/API_SERVICE_ORDER_SRV/A_ServiceOrder")
def sap_svo():
    with db.tx() as con:
        return {"d": {"results": [{"ServiceOrder": r["id"], "ReferenceSalesOrder": r["sales_order"],
                                   "ServiceOrderStatus": r["status"], "ConfirmedAt": r["confirmed_at"]}
                                  for r in db.rows(con, "SELECT * FROM sap_service_orders")]}}


@app.get("/sap/opu/odata/sap/API_SERVICE_CONFIRMATION_SRV/A_ServiceConfirmation")
def sap_cnf():
    with db.tx() as con:
        return {"d": {"results": [{"ServiceOrder": r["service_order"], "Payload": json.loads(r["payload"]),
                                   "CreatedAt": r["created_at"]} for r in db.rows(con, "SELECT * FROM sap_confirmations")]}}


@app.post("/api/admin/reset")
def reset():
    db.init(reset=True)
    return {"ok": True}


# ---------- Oberflächen ----------
@app.get("/")
def home():
    return FileResponse(os.path.join(STATIC, "index.html"))


@app.get("/sw.js")
def sw():
    return FileResponse(os.path.join(STATIC, "sw.js"), media_type="application/javascript")


@app.get("/mobil")
def mobile():
    return FileResponse(os.path.join(STATIC, "mobile.html"))


app.mount("/static", StaticFiles(directory=STATIC), name="static")
app.mount("/teams", StaticFiles(directory=TEAMS), name="teams")
