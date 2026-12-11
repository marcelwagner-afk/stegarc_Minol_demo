"""Schnittstelle der STEGARC-Engine als reine Funktionstabelle.

Dieselbe Tabelle bedient den FastAPI-Server (app/main.py) und den Betrieb direkt im
Browser über Pyodide (static/engine.js), etwa auf GitHub Pages.
"""
import json
import re
from datetime import timedelta

from . import abrechnung as ab, agents, db, fibu, twin, llm, monitor, sapwissen, transition as tr, wissen, workflow as wf, zcode
from .cases import CASES, BILLING
from .sap import adapter

ROUTES = []


def route(method, pattern):
    rx = re.compile("^" + re.sub(r"\{(\w+)\}", r"(?P<\1>[^/]+)", pattern) + "$")

    def deco(fn):
        ROUTES.append((method, rx, fn))
        return fn
    return deco


class HTTPError(Exception):
    def __init__(self, status, msg):
        super().__init__(msg)
        self.status = status


_READY = {"v": False}


def dispatch(method, path, query=None, body=None, user="Anwender"):
    """Gibt (Status, JSON) zurück. Fachliche Fehler: 422, unbekannt: 404."""
    if not _READY["v"]:
        db.init()
        _READY["v"] = True
    path = path.split("?")[0]
    if method == "POST" and path == "/api/admin/reset":
        db.init(reset=True)
        return 200, {"reset": True}
    if method == "POST" and path == "/api/admin/demoday":
        from . import demo
        return 200, demo.run(dispatch)
    for m, rx, fn in ROUTES:
        hit = rx.match(path)
        if hit and m == method:
            try:
                with db.tx() as con:
                    return 200, fn(con, query=query or {}, body=body or {}, user=user, **hit.groupdict())
            except wf.RuleError as e:
                return 422, {"error": str(e)}
            except HTTPError as e:
                return e.status, {"error": str(e)}
    return 404, {"error": "Nicht gefunden"}


def j(v):
    return json.loads(v) if isinstance(v, str) and v else (v or [])


# ---------- Übersicht ----------
@route("GET", "/api/meta")
def meta(con, **_):
    return {"steps": wf.STEPS, "modes_now": tr.modes(con), "processes": {k: {"label": v["label"], "legacy": v["legacy"]}
            for k, v in tr.PROCESSES.items()}, "catalog": db.rows(con, "SELECT * FROM catalog"),
            "cases": CASES, "billing": BILLING, "decisions": wf.DECISIONS, "sap": adapter().name, "llm": llm.available(),
            "partners": db.rows(con, "SELECT * FROM partners"), "technicians": db.rows(con, "SELECT * FROM technicians"),
            "today": db.today().isoformat(), "clock_offset": db.clock_offset()}


@route("GET", "/api/kpis")
def kpis(con, **_):
    orders = db.rows(con, "SELECT * FROM orders")
    open_ = [o for o in orders if not o["done_at"]]
    inv = db.row(con, "SELECT COALESCE(SUM(gross-paid),0) AS v FROM invoices WHERE status!='bezahlt'")["v"]
    return {"open": len(open_), "done": len(orders) - len(open_),
            "decisions": sum(1 for o in open_ if o["step"] in (4, 6) and not o["partner_id"] or (o["status"] or "").startswith("Nacharbeit")),
            "urgent": sum(1 for o in open_ if o["priority"] == "dringend"), "open_items": round(inv, 2),
            "open_diffs": con.execute("SELECT COUNT(*) FROM recon WHERE diff=1 AND resolved=0").fetchone()[0]}


@route("GET", "/api/cases")
def cases(con, **_):
    leads = db.rows(con, """SELECT l.*, c.name AS customer, p.street, p.city, p.units FROM leads l
                            JOIN customers c ON c.id=l.customer_id JOIN properties p ON p.id=l.property_id ORDER BY l.created_at DESC""")
    quotes = {q["lead_id"]: q for q in db.rows(con, "SELECT * FROM quotes")}
    orders = {o["lead_id"]: o for o in db.rows(con, "SELECT id, lead_id, step, status, done_at FROM orders")}
    for l in leads:
        l["items"] = j(l["items"])
        q = quotes.get(l["id"])
        if q:
            q["lines"] = j(q["lines"])
            q["once"], q["year"] = wf.sums(q["lines"])
        l["quote"] = q
        l["order"] = orders.get(l["id"])
    return {"cases": CASES, "leads": leads}


@route("POST", "/api/leads")
def new_lead(con, body, user, **_):
    return {"id": wf.create_lead(con, body.get("case_type"), actor=user)}


@route("POST", "/api/portal/leads")
def portal_lead(con, body, user, **_):
    return {"id": wf.create_portal_lead(con, body, "Minol direct")}


@route("POST", "/api/leads/{lid}/quote")
def quote(con, lid, user, **_):
    return {"id": wf.make_quote(con, lid, user)}


@route("POST", "/api/quotes/{qid}/accept")
def accept(con, qid, user, **_):
    return order_view(con, wf.accept_quote(con, qid, user))


@route("POST", "/api/quote-link")
def accept_link(con, body, **_):
    return {"id": wf.accept_by_link(con, body.get("token", ""))}


@route("GET", "/api/quote-link/{token}")
def quote_link(con, token, **_):
    q = db.row(con, "SELECT * FROM quotes WHERE link=?", token)
    if not q:
        raise HTTPError(404, "Angebotslink ungültig")
    lead = db.row(con, "SELECT * FROM leads WHERE id=?", q["lead_id"])
    q["lines"] = j(q["lines"])
    q["once"], q["year"] = wf.sums(q["lines"])
    q["customer"] = db.row(con, "SELECT name FROM customers WHERE id=?", lead["customer_id"])["name"]
    q["property"] = wf.property_of(con, lead["property_id"])
    q["case"] = CASES[lead["case_type"]]["title"]
    return q


# ---------- Aufträge ----------
def order_view(con, oid):
    o = wf.get_order(con, oid)
    o["case"] = CASES[o["case_type"]]
    o["property"] = wf.property_of(con, o["property_id"])
    o["customer"] = db.row(con, "SELECT * FROM customers WHERE id=?", o["customer_id"])
    o["partner"] = db.row(con, "SELECT * FROM partners WHERE id=?", o["partner_id"]) if o["partner_id"] else None
    o["technician"] = db.row(con, "SELECT * FROM technicians WHERE id=?", o["technician_id"]) if o["technician_id"] else None
    o["events"] = db.rows(con, "SELECT * FROM events WHERE order_id=? ORDER BY id", oid)
    o["units"] = wf.units(con, oid)
    o["devices"] = db.rows(con, "SELECT unit, kind, serial, status, old_serial, radio_ok, extra, calib_until FROM devices WHERE order_id=? ORDER BY id", oid)
    o["photos"] = db.rows(con, "SELECT id, unit, name, taken_at FROM photos WHERE order_id=?", oid)
    o["checks"] = db.rows(con, "SELECT * FROM checks WHERE order_id=? ORDER BY id", oid)
    o["contracts"] = db.rows(con, "SELECT * FROM contracts WHERE order_id=?", oid)
    o["invoices"] = db.rows(con, "SELECT * FROM invoices WHERE order_id=?", oid)
    for i in o["invoices"]:
        i["lines"] = j(i["lines"])
        i["payments"] = db.rows(con, "SELECT * FROM payments WHERE invoice_id=? ORDER BY id", i["id"])
    o["credit_notes"] = db.rows(con, "SELECT * FROM credit_notes WHERE order_id=?", oid)
    for c in o["credit_notes"]:
        c["lines"] = j(c["lines"])
    o["followups"] = db.rows(con, "SELECT * FROM followups WHERE order_id=? ORDER BY due", oid)
    q = db.row(con, "SELECT * FROM quotes WHERE id=?", o["quote_id"])
    if q:
        q["lines"] = j(q["lines"])
        q["once"], q["year"] = wf.sums(q["lines"])
    o["quote"] = q
    o["systems"] = json.loads(o["systems"] or "{}")
    o["recon"] = db.rows(con, "SELECT * FROM recon WHERE order_id=? ORDER BY id", oid)
    o["step_name"] = wf.STEP_NAME[o["step"]]
    o["totals"] = wf.totals(o["property"], o["items"])
    if o["step"] == 4 and not o["done_at"]:
        o["material_plan"] = wf.material_plan(con, oid)
    if o["step"] == 6 and not o["partner_id"]:
        o["partner_proposals"] = wf.partner_proposals(con, oid)
    return o


@route("GET", "/api/orders")
def orders(con, query, **_):
    sql = """SELECT o.id, o.case_type, o.step, o.status, o.priority, o.partner_id, o.technician_id, o.appointment, o.done_at,
             o.updated_at, o.visits, p.street, p.city, p.plz, c.name AS customer FROM orders o
             JOIN properties p ON p.id=o.property_id JOIN customers c ON c.id=o.customer_id WHERE 1=1"""
    args = []
    for col, key in (("o.step", "step"), ("o.partner_id", "partner"), ("o.technician_id", "technician")):
        if query.get(key) not in (None, ""):
            sql += f" AND {col}=?"
            args.append(int(query[key]) if key == "step" else query[key])
    out = db.rows(con, sql + " ORDER BY o.updated_at DESC", *args)
    for o in out:
        o["step_name"] = wf.STEP_NAME[o["step"]]
        o["case_short"] = CASES[o["case_type"]]["short"]
    return out


@route("GET", "/api/orders/{oid}")
def order(con, oid, **_):
    return order_view(con, oid)


def _b(body, k, d=None):
    v = body.get(k)
    return d if v is None else v


ACTIONS = {
    "decide": lambda con, oid, b, a: wf.decide_check(con, oid, b.get("code"), b.get("decision"), a),
    "partner": lambda con, oid, b, a: wf.assign_partner(con, oid, b.get("partner_id"), a),
    "accept": lambda con, oid, b, a: wf.partner_accept(con, oid, b.get("technician_id"), b.get("appointment"), a),
    "confirm": lambda con, oid, b, a: wf.confirm_appointment(con, oid, None, a),
    "start": lambda con, oid, b, a: wf.start_job(con, oid, a),
    "device": lambda con, oid, b, a: wf.add_device(con, oid, b.get("unit"), b.get("kind"), b.get("serial"), a,
                                                  bool(b.get("extra")), b.get("reason", ""), b.get("ts")),
    "defect": lambda con, oid, b, a: wf.defect_device(con, oid, b.get("serial"), a),
    "unit": lambda con, oid, b, a: wf.unit_result(con, oid, b.get("unit"), b.get("result"), a, b.get("note", "")),
    "photo": lambda con, oid, b, a: wf.add_photo(con, oid, b.get("unit"), b.get("name"), b.get("data"), a, b.get("ts")),
    "finish": lambda con, oid, b, a: wf.finish_visit(con, oid, b.get("signature"), a),
    "rework": lambda con, oid, b, a: wf.rework(con, oid, b.get("action"), a),
    "simulate": lambda con, oid, b, a: wf.simulate_visit(con, oid),
}


@route("POST", "/api/orders/{oid}/{action}")
def act(con, oid, action, body, user, **_):
    if action not in ACTIONS:
        raise HTTPError(404, "Aktion unbekannt")
    ACTIONS[action](con, oid, body, user)
    return order_view(con, oid)


@route("POST", "/api/confirm")
def confirm(con, body, **_):
    wf.confirm_appointment(con, body.get("order"), body.get("token") or "-", "Verwaltung (Link)")
    o = wf.get_order(con, body.get("order"))
    return {"ok": True, "appointment": o["appointment"]}


@route("POST", "/api/sync")
def sync(con, body, user, **_):
    """Offline-Warteschlange der App. Jede Aktion trägt eine eindeutige id und wird nur einmal ausgeführt."""
    results = []
    for a in body.get("actions", []):
        key = f"{body.get('client_id')}:{a.get('id')}"
        seen = db.row(con, "SELECT result FROM sync_log WHERE client_id=?", key)
        if seen:
            results.append({"id": a.get("id"), **json.loads(seen["result"])})
            continue
        con.execute("SAVEPOINT a")
        try:
            ACTIONS[a["action"]](con, a["order"], a.get("body", {}), a.get("actor") or user)
            con.execute("RELEASE a")
            res = {"ok": True}
        except (wf.RuleError, KeyError) as e:
            con.execute("ROLLBACK TO a")
            con.execute("RELEASE a")
            res = {"ok": False, "error": str(e)}
        con.execute("INSERT INTO sync_log VALUES(?,?,?)", (key, db.now(), json.dumps(res)))
        results.append({"id": a.get("id"), **res})
    return {"results": results}


# ---------- Finanzen ----------
@route("GET", "/api/invoices")
def invoices(con, **_):
    out = db.rows(con, """SELECT i.*, c.name AS customer FROM invoices i JOIN customers c ON c.id=i.customer_id ORDER BY i.issued DESC""")
    for i in out:
        i["lines"] = j(i["lines"])
    return out


@route("POST", "/api/invoices/{iid}/pay")
def pay(con, iid, body, user, **_):
    wf.pay(con, iid, body.get("amount"), body.get("method", "Überweisung"), user)
    return {"ok": True}


@route("POST", "/api/invoices/{iid}/return")
def ret(con, iid, **_):
    wf.return_debit(con, iid)
    return {"ok": True}


@route("POST", "/api/finance/run")
def finance_run(con, **_):
    return {"processed": wf.run_payments(con)}


@route("POST", "/api/clock")
def clock(con, body, **_):
    """Demo-Uhr: Tage vorspulen, danach laufen Zahl- und Mahnlauf."""
    days = int(body.get("days", 0))
    if body.get("reset"):
        db.set_offset(con, 0)
    else:
        db.set_offset(con, max(0, db.clock_offset() + days))
    n = wf.run_payments(con)
    return {"today": db.today().isoformat(), "offset": db.clock_offset(), "processed": n}


@route("POST", "/api/calibration/scan")
def calib(con, **_):
    return {"orders": wf.scan_calibration(con)}


# ---------- Arbeitsplatz ----------
@route("GET", "/api/worklist")
def worklist(con, query, **_):
    role = query.get("role", "dispo")
    items = []
    if role in ("dispo", "lead", "service"):
        for o in db.rows(con, """SELECT o.*, p.street, p.city FROM orders o JOIN properties p ON p.id=o.property_id
                                 WHERE done_at IS NULL ORDER BY priority='dringend' DESC, updated_at DESC"""):
            need = (o["step"] == 4) or (o["step"] == 6 and not o["partner_id"]) or (o["step"] == 6 and o["appointment"] and not o["appointment_confirmed"]) \
                or (o["status"] or "").startswith(("Nacharbeit", "Folgetermin", "Mahn", "Rücklast", "Fehler"))
            if role == "service" and o["step"] not in (10, 11):
                continue
            items.append({"type": "order", "id": o["id"], "title": f"{o['id']} {o['street']}, {o['city']}",
                          "sub": f"{CASES[o['case_type']]['short']} · Schritt {o['step']}: {o['status']}",
                          "prio": "dringend" if o["priority"] == "dringend" else ("Entscheidung" if need else "läuft"),
                          "systems": systems_for(con, o["step"]), "action_needed": need})
    if role in ("service", "lead"):
        for t in db.rows(con, "SELECT * FROM tickets WHERE status='offen'"):
            items.append({"type": "ticket", "id": t["id"], "title": f"{t['id']} {t['subject']}", "sub": t["customer"],
                          "prio": "Ticket", "systems": ["Zendesk", "Snowflake"], "action_needed": True})
        for l in db.rows(con, "SELECT l.*, c.name FROM leads l JOIN customers c ON c.id=l.customer_id WHERE l.status IN ('neu','Angebot')"):
            items.append({"type": "lead", "id": l["id"], "title": f"{l['id']} {l['name']}", "sub": f"{CASES[l['case_type']]['short']} · {l['status']}",
                          "prio": "Vertrieb", "systems": [tr.PROCESSES['vertrieb']['legacy'] if tr.mode(con, 'vertrieb') != 'stegarc' else 'STEGARC'],
                          "action_needed": True})
    if role == "lead":
        for r in db.rows(con, "SELECT * FROM recon WHERE diff=1 AND resolved=0"):
            items.append({"type": "recon", "id": str(r["id"]), "title": f"Abweichung {tr.PROCESSES[r['process']]['label']}",
                          "sub": f"{r['order_id'] or ''} {r['note']}", "prio": "Parallelbetrieb", "systems": ["SAP", "STEGARC"],
                          "action_needed": True})
    return sorted(items, key=lambda i: (i["prio"] != "dringend", not i["action_needed"]))


def systems_for(con, step):
    proc = wf.STEPS[step - 1][2]
    if proc == "app":
        return ["STEGARC App"]
    m = tr.mode(con, proc)
    leg = tr.PROCESSES[proc]["legacy"]
    return {"sap": [leg], "parallel": [leg, "STEGARC"], "stegarc": ["STEGARC"]}[m]


@route("GET", "/api/tickets/{tid}")
def ticket(con, tid, **_):
    t = db.row(con, "SELECT * FROM tickets WHERE id=?", tid)
    if not t:
        raise HTTPError(404, "Ticket nicht gefunden")
    t["related_orders"] = db.rows(con, """SELECT o.id, o.status, o.step FROM orders o JOIN customers c ON c.id=o.customer_id
                                          WHERE c.name=?""", t["customer"])
    return t


@route("POST", "/api/copilot/{kind}/{oid}")
def copilot(con, kind, oid, **_):
    if kind == "order":
        o = order_view(con, oid)
        facts = {"Auftrag": o["id"], "Business Case": o["case"]["title"], "Kunde": o["customer"]["name"],
                 "Objekt": f"{o['property']['street']}, {o['property']['city']}", "Schritt": f"{o['step']} {o['step_name']}",
                 "Status": o["status"], "Letzte Ereignisse": [e["text"] for e in o["events"][-4:]]}
        hint = next_hint(o)
    else:
        t = ticket(con, oid)
        facts = {"Ticket": t["id"], "Kunde": t["customer"], "Anliegen": t["body"],
                 "Aufträge": [f"{r['id']} Schritt {r['step']}: {r['status']}" for r in t["related_orders"]] or ["keine"]}
        hint = ("Termin aus dem Auftrag nennen und Bestätigungslink schicken." if t["related_orders"]
                else "Auftrag anlegen oder Rückruf vereinbaren.")
    text = llm.complete("Du bist Assistent bei einem Messdienstleister. Fasse in 3 Sätzen zusammen und schlage den "
                        "nächsten Schritt vor. Nur aus den Fakten.", json.dumps(facts, ensure_ascii=False)) if llm.available() else None
    return {"facts": facts, "hint": hint, "text": text, "source": "Sprachmodell" if text else "regelbasiert"}


def next_hint(o):
    if o["done_at"]:
        return "Abgeschlossen. Folgeprozesse sind geplant."
    s, st = o["step"], o["status"] or ""
    if s == 4:
        c = next((c for c in o["checks"] if c["result"] not in ("ok", "freigegeben")), None)
        return f"Prüfung „{c['label']}“ entscheiden: {c['note']}" if c else "Prüfungen laufen."
    if s == 6 and not o["partner_id"]:
        best = next((x for x in o.get("partner_proposals", []) if x["eligible"]), None)
        return f"Servicepartner {best['partner']['name']} zuweisen (Score {best['score']})." if best else "Kein zulässiger Servicepartner frei."
    if s == 6:
        return "Termin bestätigen lassen (Link an die Verwaltung oder telefonisch)."
    if s == 7:
        return "Folgetermin vereinbaren." if st == "Folgetermin nötig" else "Montage in der App erfassen."
    if s == 9:
        return "Nacharbeit: Gateway nachrüsten oder Geräte neu anlernen."
    if s == 11:
        return "Zahlungseingang abwarten, bei Verzug Mahnlauf."
    return ""


# ---------- Ablöse-Cockpit ----------
@route("GET", "/api/transition")
def transition_view(con, **_):
    return tr.summary(con)


@route("POST", "/api/transition/phase/{name}")
def transition_phase(con, name, user, **_):
    tr.apply_phase(con, name, user)
    return tr.summary(con)


@route("POST", "/api/transition/process/{process}")
def transition_set(con, process, body, user, **_):
    tr.set_mode(con, process, body.get("mode"), user)
    return tr.summary(con)


@route("POST", "/api/transition/recon/{rid}/resolve")
def transition_resolve(con, rid, body, user, **_):
    tr.resolve(con, int(rid), user, body.get("note", ""))
    return tr.summary(con)


# ---------- Protokoll ----------
PATHS = {"SAP": "SAP über freigegebene Schnittstelle (OData)", "Dynamics 365": "Dynamics 365 über Web-API",
         "STEGARC": "STEGARC-Engine", "STEGARC App": "STEGARC App → Engine", "Portal": "Minol direct über Konnektor",
         "Minol Connect": "Minol Connect (LoRaWAN) über Konnektor", "Snowflake": "Snowflake-Konnektor"}


@route("GET", "/api/ledger")
def ledger(con, query, **_):
    limit = int(query.get("limit", 300))
    rows = db.rows(con, "SELECT id, ts, order_id, step, actor, kind, text, system FROM events ORDER BY id DESC LIMIT ?", limit)
    for r in rows:
        r["path"] = PATHS.get(r["system"], r["system"])
    by_sys = db.rows(con, "SELECT system, COUNT(*) AS n FROM events GROUP BY system ORDER BY n DESC")
    per_order = db.rows(con, """SELECT o.id, o.case_type, o.done_at, SUM(e.system IN ('SAP','Dynamics 365')) AS sap,
                                SUM(e.system LIKE 'STEGARC%') AS stegarc FROM orders o LEFT JOIN events e ON e.order_id=o.id
                                GROUP BY o.id ORDER BY o.created_at""")
    return {"rows": rows, "by_system": by_sys, "per_order": per_order, "paths": PATHS}


# ---------- Abrechnungskette: Messdaten, Verbrauchsinformation, Heizkostenabrechnung ----------
@route("GET", "/api/abrechnung")
def abr_overview(con, **_):
    return ab.overview(con)


@route("GET", "/api/abrechnung/{pid}")
def abr_detail(con, pid, **_):
    return ab.detail(con, pid)


@route("POST", "/api/abrechnung/{pid}/schaetzen")
def abr_estimate(con, pid, user, **_):
    return {"done": ab.estimate(con, pid, user)}


@route("POST", "/api/abrechnung/{pid}/bestaetigen")
def abr_accept(con, pid, body, user, **_):
    ab.accept(con, pid, body.get("unit", ""), user)
    return {"ok": True}


@route("POST", "/api/abrechnung/{pid}/kosten")
def abr_costs(con, pid, body, user, **_):
    return ab.set_costs(con, pid, body, user)


@route("POST", "/api/abrechnung/{pid}/berechnen")
def abr_calc(con, pid, user, **_):
    return ab.calculate(con, pid, user)


@route("POST", "/api/abrechnung/{pid}/freigeben")
def abr_release(con, pid, user, **_):
    return {"invoice": ab.release(con, pid, user)}


@route("POST", "/api/uvi/{pid}/senden")
def uvi_send(con, pid, user, **_):
    return {"sent": ab.send_uvi(con, pid, None, user)}


@route("POST", "/api/uvi/senden")
def uvi_send_all(con, user, **_):
    return {"sent": ab.send_all_uvi(con, user)}


# ---------- Einkauf ----------
@route("GET", "/api/einkauf")
def purchasing(con, **_):
    return ab.purchasing(con)


@route("POST", "/api/einkauf/bestellen")
def purchase(con, body, user, **_):
    if body.get("all"):
        return {"orders": ab.order_all(con, user)}
    return {"orders": [ab.order(con, body.get("warehouse"), body.get("material"), user)]}


@route("POST", "/api/einkauf/{po}/wareneingang")
def goods_receipt(con, po, user, **_):
    return {"doc": ab.receive(con, po, user)}


# ---------- Hauptbuch ----------
@route("GET", "/api/hauptbuch")
def general_ledger(con, **_):
    return {"journal": fibu.journal(con), "balance": fibu.trial_balance(con), "mode": tr.mode(con, "finanzen"),
            "accounts": fibu.ACCOUNTS, "sap_fi": db.row(con, "SELECT COUNT(*) AS n FROM sap_fi")["n"]}


# ---------- Betrieb und Monitoring ----------
@route("GET", "/api/monitor")
def monitoring(con, **_):
    return {"infra": monitor.infrastructure(con), "process": monitor.processes(con), "snowflake": monitor.snowflake(con),
            "today": db.today().isoformat()}


@route("POST", "/api/snowflake/sync")
def sf_sync(con, **_):
    return monitor.snowflake_sync(con)


# ---------- Stammdaten ----------
@route("GET", "/api/stamm")
def stamm(con, **_):
    return {"catalog": db.rows(con, "SELECT * FROM catalog"),
            "stock": db.rows(con, "SELECT s.*, w.name FROM stock s JOIN warehouses w ON w.id=s.warehouse_id ORDER BY w.id, material"),
            "partners": db.rows(con, "SELECT * FROM partners"), "customers": db.rows(con, "SELECT * FROM customers"),
            "properties": db.rows(con, "SELECT * FROM properties"),
            "installed": db.rows(con, "SELECT property_id, kind, COUNT(*) AS n, MIN(calib_until) AS next_calib FROM installed_base GROUP BY property_id, kind"),
            "followups": db.rows(con, "SELECT * FROM followups ORDER BY due LIMIT 50")}


# ---------- Z-Code ----------
@route("POST", "/api/zcode/analyze")
def z_analyze(con, body, **_):
    src = body.get("source", "")
    if len(src) > 200_000:
        raise HTTPError(413, "Quelltext zu groß")
    return zcode.analyze(src, body.get("name"), body.get("use_llm", True))


@route("GET", "/api/twin")
def twin_view(con, **_):
    return twin.twin(con)


@route("GET", "/api/mining")
def mining_view(con, **_):
    return twin.mining(con)


@route("GET", "/api/rootcause")
def rootcause_view(con, **_):
    return twin.rootcause(con)


@route("GET", "/api/whatif")
def whatif_view(con, query, **_):
    return twin.whatif(con, query or {})


@route("GET", "/api/wissen")
def wissen_info(con, query, **_):
    if query.get("q"):
        return wissen.answer(query["q"], query.get("lang", "de"))
    return wissen.overview(con)


@route("GET", "/api/agents")
def agents_info(con, **_):
    return agents.overview(con)


@route("GET", "/api/sapwissen")
def sapwissen_info(con, **_):
    return sapwissen.overview(con)


@route("POST", "/api/sapwissen/{process}")
def sapwissen_step(con, process, **_):
    sapwissen.advance(con, process)
    return sapwissen.overview(con)


@route("GET", "/api/customers")
def customers(con, **_):
    return db.rows(con, """SELECT c.id, c.name, c.kind, c.existing, c.payment,
                           (SELECT COUNT(*) FROM orders o WHERE o.customer_id=c.id) AS orders,
                           (SELECT COUNT(*) FROM properties p WHERE p.customer_id=c.id) AS properties FROM customers c ORDER BY c.name""")


@route("GET", "/api/customers/{cid}")
def customer360(con, cid, **_):
    c = db.row(con, "SELECT * FROM customers WHERE id=?", cid)
    if not c:
        raise HTTPError(404, "Kunde nicht gefunden")
    props = db.rows(con, "SELECT * FROM properties WHERE customer_id=?", cid)
    pids = [p["id"] for p in props] or [""]
    q = ",".join("?" * len(pids))
    return {
        "customer": c, "properties": props,
        "orders": db.rows(con, "SELECT id, case_type, step, status, priority, appointment, done_at, property_id FROM orders WHERE customer_id=? ORDER BY created_at DESC", cid),
        "invoices": db.rows(con, "SELECT id, order_id, kind, gross, paid, due, status, dunning FROM invoices WHERE customer_id=? ORDER BY issued DESC", cid),
        "tickets": db.rows(con, "SELECT id, subject, status, created_at FROM tickets WHERE customer=?", c["name"]),
        "leads": db.rows(con, "SELECT id, case_type, status, created_at FROM leads WHERE customer_id=?", cid),
        "installed": db.rows(con, f"SELECT property_id, kind, COUNT(*) AS n, MIN(calib_until) AS next_calib FROM installed_base WHERE property_id IN ({q}) GROUP BY property_id, kind", *pids),
        "events": db.rows(con, """SELECT e.ts, e.order_id, e.text, e.system FROM events e JOIN orders o ON o.id=e.order_id
                                  WHERE o.customer_id=? ORDER BY e.id DESC LIMIT 12""", cid),
    }


@route("GET", "/api/zcode/sample")
def z_sample(con, **_):
    return {"source": zcode.SAMPLE}


# ---------- SAP-Sicht (simuliert) ----------
@route("GET", "/api/sap")
def sap_view(con, **_):
    return {"sales_orders": db.rows(con, "SELECT * FROM sap_sales_orders"), "service_orders": db.rows(con, "SELECT * FROM sap_service_orders"),
            "fi": db.rows(con, "SELECT * FROM sap_fi ORDER BY created_at DESC LIMIT 50"), "billing": db.rows(con, "SELECT * FROM sap_billing")}


