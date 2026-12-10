"""Digitaler Zwilling Minol: Modell und Ausführung aus denselben Daten.

Alles hier wird aus den Vorgängen der Engine berechnet (Aufträge, Ereignisse, Einheiten,
Geräte, Prüfungen, Partner). Nichts ist hinterlegt oder geschätzt; Annahmen gibt es nur in
der Was-wäre-wenn-Rechnung, und dort sind sie als Eingaben sichtbar.
"""
from collections import Counter, defaultdict
from datetime import date, datetime

from . import agents as ag
from . import db, monitor
from . import transition as tr
from . import workflow as wf

DEADLINE = date(2026, 12, 31)          # Funkpflicht nach Heizkostenverordnung


def _ts(s):
    try:
        return datetime.fromisoformat(s)
    except (TypeError, ValueError):
        return None


def _hours(a, b):
    if not a or not b:
        return None
    return round((b - a).total_seconds() / 3600, 1)


# ---------------------------------------------------------------- Zwilling
def twin(con):
    modes = tr.modes(con)
    proc_of = {}
    for p, v in tr.PROCESSES.items():
        for s in v["steps"]:
            proc_of[s] = p
    agent_of = defaultdict(list)
    for aid, name, steps, *_ in ag.AGENTS:
        for s in steps:
            agent_of[s].append(name)
    orders = db.rows(con, "SELECT * FROM orders")
    open_ = [o for o in orders if not o["done_at"]]
    alerts = monitor.processes(con)["alerts"]
    alert_steps = Counter()
    for a in alerts:
        o = next((x for x in orders if x["id"] == a.get("order")), None)
        if o:
            alert_steps[o["step"]] += 1
    # Verweildauer je Schritt aus den Ereignissen
    dwell = defaultdict(list)
    for o in orders:
        ev = db.rows(con, "SELECT ts, step FROM events WHERE order_id=? ORDER BY id", o["id"])
        for a, b in zip(ev, ev[1:]):
            if a["step"] != b["step"]:
                h = _hours(_ts(a["ts"]), _ts(b["ts"]))
                if h is not None:
                    dwell[a["step"]].append(h)
    roles = {1: "Vertrieb", 2: "Vertrieb", 3: "Innendienst", 4: "Innendienst", 5: "Disposition", 6: "Disposition",
             7: "Servicepartner", 8: "Innendienst", 9: "Innendienst", 10: "Finanzen", 11: "Finanzen", 12: "Kundenservice"}
    steps = []
    for n, label, _ in wf.STEPS:
        p = proc_of.get(n)
        mode = "app" if n == 7 else (modes.get(p) if p else "sap")
        legacy = tr.PROCESSES[p]["legacy"] if p else "–"
        d = dwell.get(n, [])
        steps.append({"n": n, "label": label, "process": p, "mode": mode, "legacy": legacy, "role": roles.get(n, ""),
                      "agents": agent_of.get(n, []), "open": sum(1 for o in open_ if o["step"] == n),
                      "alerts": alert_steps.get(n, 0), "dwell_h": round(sum(d) / len(d), 1) if d else None})
    partners = db.rows(con, "SELECT * FROM partners")
    res = [{"name": p["name"], "util": round(p["open_jobs"] / p["capacity_week"], 2) if p["capacity_week"] else None,
            "cap": p["capacity_week"], "rwm": bool(p["rwm_cert"]), "quality": p["quality"]} for p in partners]
    systems = [{"name": s["name"], "status": s["status"], "simulated": s.get("simulated", False)} for s in monitor.infrastructure(con)]
    return {"steps": steps, "partners": res, "systems": systems, "agents": len(ag.AGENTS),
            "orders": len(orders), "open": len(open_), "events": con.execute("SELECT COUNT(*) FROM events").fetchone()[0],
            "alerts": len(alerts)}


# ---------------------------------------------------------------- Process Mining nach Objekten
def mining(con):
    orders = db.rows(con, "SELECT * FROM orders ORDER BY id")
    variants = Counter()
    lead = []
    trans = Counter()
    trans_h = defaultdict(list)
    per_order = []
    for o in orders:
        ev = db.rows(con, "SELECT ts, step, system FROM events WHERE order_id=? ORDER BY id", o["id"])
        seq = []
        for e in ev:
            if e["step"] and (not seq or seq[-1] != e["step"]):
                seq.append(e["step"])
        variants[tuple(seq)] += 1
        for a, b in zip(seq, seq[1:]):
            trans[(a, b)] += 1
        last = {}
        for e in ev:
            if e["step"] not in last:
                last[e["step"]] = _ts(e["ts"])
        for a, b in zip(seq, seq[1:]):
            h = _hours(last.get(a), last.get(b))
            if h is not None:
                trans_h[(a, b)].append(h)
        t0, t1 = (_ts(ev[0]["ts"]), _ts(ev[-1]["ts"])) if ev else (None, None)
        h = _hours(t0, t1)
        if h is not None:
            lead.append(h)
        loops = sum(1 for a, b in zip(seq, seq[1:]) if b < a)
        per_order.append({"id": o["id"], "case": o["case_type"], "steps": len(seq), "events": len(ev), "loops": loops,
                          "hours": h, "done": bool(o["done_at"]), "variant": " → ".join(str(s) for s in seq)})
    def cnt(sql):
        return con.execute(sql).fetchone()[0]
    objects = [
        {"type": "Auftrag", "count": len(orders), "rel": "Kern"},
        {"type": "Einheit", "count": cnt("SELECT COUNT(*) FROM units"), "rel": "je Auftrag"},
        {"type": "Gerät", "count": cnt("SELECT COUNT(*) FROM devices"), "rel": "je Einheit"},
        {"type": "Prüfung", "count": cnt("SELECT COUNT(*) FROM checks"), "rel": "je Auftrag"},
        {"type": "Rechnung", "count": cnt("SELECT COUNT(*) FROM invoices"), "rel": "je Auftrag"},
        {"type": "Gutschrift", "count": cnt("SELECT COUNT(*) FROM credit_notes"), "rel": "je Auftrag und Partner"},
        {"type": "Zahlung", "count": cnt("SELECT COUNT(*) FROM payments"), "rel": "je Rechnung"},
    ]
    systems = Counter(r["system"] or "–" for r in db.rows(con, "SELECT system FROM events"))
    names = {n: l for n, l, _ in wf.STEPS}
    return {"objects": objects,
            "variants": [{"path": " → ".join(names.get(s, str(s)) for s in k), "steps": list(k), "count": v}
                         for k, v in variants.most_common(6)],
            "transitions": [{"from": a, "to": b, "from_l": names.get(a, a), "to_l": names.get(b, b), "count": c,
                             "avg_h": round(sum(trans_h[(a, b)]) / len(trans_h[(a, b)]), 1) if trans_h[(a, b)] else None,
                             "back": b < a}
                            for (a, b), c in sorted(trans.items())],
            "orders": per_order, "lead_avg_h": round(sum(lead) / len(lead), 1) if lead else None,
            "systems": [{"system": k, "events": v} for k, v in systems.most_common()],
            "events": sum(systems.values())}


# ---------------------------------------------------------------- Ursachen am Engpass
def rootcause(con):
    open_ = [o for o in db.rows(con, "SELECT * FROM orders WHERE done_at IS NULL")]
    by_step = Counter(o["step"] for o in open_)
    step = max(by_step, key=lambda s: (by_step[s], s)) if by_step else None
    partners = {p["id"]: p for p in db.rows(con, "SELECT * FROM partners")}
    factors = []

    def add(key, label, ids, fix):
        factors.append({"key": key, "label": label, "orders": sorted(set(ids)), "count": len(set(ids)), "fix": fix})

    not_home = [u["order_id"] for u in db.rows(con, "SELECT order_id FROM units WHERE status='folgetermin'")]
    add("nicht_angetroffen", "Mieter nicht angetroffen", [i for i in not_home if any(o["id"] == i for o in open_)],
        "Aushang zwei Wochen vorher, Termin am frühen Abend (Erfahrungswissen Disposition)")
    gw = []
    for o in open_:
        pr = db.row(con, "SELECT * FROM properties WHERE id=?", o["property_id"])
        if pr and not pr["radio_coverage"] and not pr["has_gateway"]:
            gw.append(o["id"])
    radio = [d["order_id"] for d in db.rows(con, "SELECT order_id FROM devices WHERE radio_ok=0")]
    add("gateway", "Kein Gateway oder Gerät ohne Funkempfang", gw + [i for i in radio if any(o["id"] == i for o in open_)],
        "Gateway bei der Prüfung erkennen und gleich mit einplanen (STEGARC-Prüfung)")
    over = []
    for o in open_:
        p = partners.get(o["partner_id"])
        if p and p["capacity_week"] and p["open_jobs"] / p["capacity_week"] > 1:
            over.append(o["id"])
    add("auslastung", "Servicepartner über 100 % ausgelastet", over, "Partner tauschen: qualifiziert und mit freier Kapazität")
    unconf = [o["id"] for o in open_ if o["appointment"] and not o["appointment_confirmed"] and o["step"] in (6, 7)]
    add("termin", "Termin von der Verwaltung noch nicht bestätigt", unconf, "Bestätigungslink erinnern, telefonisch nachfassen")
    wait = [o["id"] for o in open_ if o["step"] == 6 and not o["appointment"]]
    add("annahme", "Wartet auf Annahme durch den Servicepartner", wait, "Annahme in der App anmahnen oder Partner tauschen")
    total = len(open_)
    for f in factors:
        f["share"] = round(f["count"] / total, 2) if total else 0
    factors.sort(key=lambda f: -f["count"])
    names = {n: l for n, l, _ in wf.STEPS}
    return {"step": step, "step_label": names.get(step), "in_step": by_step.get(step, 0), "open": total,
            "by_step": [{"n": n, "label": names[n], "count": by_step.get(n, 0)} for n, *_ in wf.STEPS], "factors": factors}


# ---------------------------------------------------------------- Was wäre wenn: Funkpflicht
def whatif(con, q):
    def f(k, d):
        try:
            return float(q.get(k, d))
        except (TypeError, ValueError):
            return d
    today = db.today()
    weeks = max((DEADLINE - today).days / 7, 0)
    # offene Wohnungen aus der Demo: Funkumrüstungen ohne Abschluss plus offene Anfragen
    demo_units = 0
    for o in db.rows(con, "SELECT * FROM orders WHERE case_type='umruestung' AND done_at IS NULL"):
        demo_units += con.execute("SELECT COUNT(*) FROM units WHERE order_id=? AND status NOT IN ('erledigt','nicht_montierbar')", (o["id"],)).fetchone()[0]
    for l in db.rows(con, "SELECT * FROM leads WHERE case_type='umruestung' AND status IN ('neu','Angebot')"):
        pr = db.row(con, "SELECT units FROM properties WHERE id=?", l["property_id"])
        demo_units += pr["units"] if pr else 0
    orders = db.rows(con, "SELECT id FROM orders")
    upj = round(sum(con.execute("SELECT COUNT(*) FROM units WHERE order_id=?", (o["id"],)).fetchone()[0] for o in orders) / len(orders), 1) if orders else 10
    cap_week = sum(p["capacity_week"] for p in db.rows(con, "SELECT capacity_week FROM partners"))
    units = f("units", demo_units)
    per_job = max(f("per_job", upj), 1)
    cap = f("cap", cap_week)

    def case(not_home, factor):
        jobs = units / per_job * (1 + not_home)
        capacity = cap * factor * weeks
        return {"not_home": not_home, "factor": factor, "jobs": round(jobs, 1), "capacity": round(capacity, 1),
                "ok": capacity >= jobs, "weeks_needed": round(jobs / (cap * factor), 1) if cap * factor else None,
                "buffer": round(capacity - jobs, 1)}
    best = case(f("nh_best", 0.10), f("cap_best", 1.0))
    worst = case(f("nh_worst", 0.25), f("cap_worst", 0.7))
    return {"deadline": DEADLINE.isoformat(), "today": today.isoformat(), "weeks": round(weeks, 1),
            "inputs": {"units": units, "per_job": per_job, "cap": cap, "demo_units": demo_units, "demo_per_job": upj, "demo_cap": cap_week},
            "best": best, "worst": worst}
