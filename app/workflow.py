"""STEGARC-Engine, Mandant Brunata Minol: Lead-to-Cash in 12 Schritten.

1 Anfrage · 2 Angebot · 3 Auftrag und Vertrag · 4 Prüfungen · 5 Montageauftrag ·
6 Disposition und Termin · 7 Montage vor Ort · 8 Rückmeldung · 9 Abnahme und Funkprüfung ·
10 Rechnung · 11 Zahlungseingang · 12 Folgeprozesse

Jeder Schritt gehört zu einem Prozess im Ablöse-Cockpit und läuft im Altsystem, im
Parallelbetrieb oder in STEGARC. Fachregeln stehen hier lesbar und getestet.
"""
import hashlib
import json
import secrets
from datetime import date, datetime, timedelta

from . import db, fibu, transition as tr
from .cases import CASES, BILLING
from .sap import adapter, SAPError

STEPS = [
    (1, "Anfrage", "vertrieb"), (2, "Angebot", "vertrieb"), (3, "Auftrag und Vertrag", "kundenauftrag"),
    (4, "Prüfungen", "pruefung"), (5, "Montageauftrag", "serviceauftrag"), (6, "Disposition und Termin", "disposition"),
    (7, "Montage vor Ort", "app"), (8, "Rückmeldung", "rueckmeldung"), (9, "Abnahme und Funkprüfung", "rueckmeldung"),
    (10, "Rechnung", "faktura"), (11, "Zahlungseingang", "finanzen"), (12, "Folgeprozesse", "nachsorge"),
]
STEP_NAME = {n: t for n, t, _ in STEPS}
ST, APP = "STEGARC", "STEGARC App"
VAT = 0.19
FUNK_DEADLINE = date(2026, 12, 31)
UNIT_DONE = ("erledigt", "nicht_montierbar")


class RuleError(Exception):
    """Fachliche Regel verletzt: wird dem Anwender als Hinweis gezeigt."""


# ---------- Hilfen ----------
def log(con, oid, step, actor, text, kind="info", system=ST):
    con.execute("INSERT INTO events(order_id,ts,step,actor,kind,text,system) VALUES(?,?,?,?,?,?,?)",
                (oid, db.now(), step, actor, kind, text, system))


def legacy(process):
    return tr.PROCESSES[process]["legacy"]


def sysname(con, process, m=None):
    m = m or tr.mode(con, process)
    return ST if m == "stegarc" else legacy(process)


def catalog(con):
    return {r["code"]: r for r in db.rows(con, "SELECT * FROM catalog")}


def get_order(con, oid):
    o = db.row(con, "SELECT * FROM orders WHERE id=?", oid)
    if not o:
        raise RuleError(f"Auftrag {oid} nicht gefunden")
    o["items"] = json.loads(o["items"])
    return o


def set_step(con, oid, step, status, **fields):
    sets = "".join(f", {k}=?" for k in fields)
    con.execute(f"UPDATE orders SET step=?, status=?, updated_at=?{sets} WHERE id=?",
                (step, status, db.now(), *fields.values(), oid))


def seq(con, table, prefix, start):
    n = con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    return f"{prefix}{start + n}"


def h(s, mod):
    return int(hashlib.sha1(s.encode()).hexdigest(), 16) % mod


def totals(prop, items):
    """Gesamtmengen aus der Planung je Nutzeinheit und je Gebäude."""
    t = {}
    for i in items:
        q = i.get("qty", 0) + i.get("per_unit", 0) * prop["units"]
        t[i["material"]] = t.get(i["material"], 0) + q
    return t


def property_of(con, pid):
    return db.row(con, "SELECT * FROM properties WHERE id=?", pid)


def eur(v):
    return f"{v:,.2f} €".replace(",", "X").replace(".", ",").replace("X", ".")


# ---------- Preise (Beispielpreise) ----------
def price_lines(con, qty, billing, maintenance):
    cat, lines = catalog(con), []
    for code, n in qty.items():
        if n <= 0:
            continue
        c = cat[code]
        if c["kind"] == "leistung":
            lines.append({"code": code, "text": c["name"], "qty": n, "price": c["price_buy"], "type": "einmalig"})
            continue
        if billing == "kauf":
            lines.append({"code": code, "text": f"{c['name']} (Kauf)", "qty": n, "price": c["price_buy"], "type": "einmalig"})
            if c["install"]:
                lines.append({"code": code + "-M", "text": f"Montage {c['name']}", "qty": n, "price": c["install"], "type": "einmalig"})
            if maintenance and c["service_year"]:
                lines.append({"code": code + "-W", "text": f"Wartungsvertrag {c['name']}", "qty": n, "price": c["service_year"], "type": "jaehrlich"})
        elif billing == "miete":
            lines.append({"code": code, "text": f"{c['name']} (Miete inkl. Wartung und Eichtausch)", "qty": n, "price": c["rent_year"], "type": "jaehrlich"})
        elif billing == "service":
            lines.append({"code": code, "text": f"{c['name']} (Miete und Ferninspektion)", "qty": n,
                          "price": round(c["rent_year"] + c["service_year"], 2), "type": "jaehrlich"})
        elif billing == "wartung":
            lines.append({"code": code, "text": f"{c['name']}: Eichtausch im Wartungsvertrag", "qty": n, "price": 0.0, "type": "einmalig"})
    return lines


def sums(lines):
    once = round(sum(l["qty"] * l["price"] for l in lines if l["type"] == "einmalig"), 2)
    year = round(sum(l["qty"] * l["price"] for l in lines if l["type"] == "jaehrlich"), 2)
    return once, year


# ---------- Schritt 1: Anfrage ----------
def create_lead(con, case_type, customer_id=None, property_id=None, items=None, billing=None, maintenance=None,
                source=None, note=None, actor="Portal"):
    if case_type not in CASES:
        raise RuleError("Business Case unbekannt")
    c = CASES[case_type]
    lid = seq(con, "leads", "L-", 5101)
    con.execute("INSERT INTO leads VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (lid, case_type, customer_id or c["customer"], property_id or c["property"], json.dumps(items or c["items"]),
                 billing or c["billing"], int(c["maintenance"] if maintenance is None else maintenance),
                 source or c["source"], "neu", db.now(), note or c["title"]))
    log(con, None, 1, actor, f"Anfrage {lid} angelegt: {note or c['title']}", system=sysname(con, "vertrieb"))
    return lid


def create_portal_lead(con, d, actor="Portal"):
    """Anfrage eines neuen Kunden aus dem Portal: Pflichtprüfung der Objektangaben."""
    missing = [k for k in ("customer", "street", "plz", "city", "units") if not str(d.get(k) or "").strip()]
    if missing:
        raise RuleError("Angaben unvollständig: " + ", ".join(missing))
    case = d.get("case_type") or "umruestung"
    if case not in CASES or case == "eichtausch":
        raise RuleError("Für diese Anfrage bitte Funkumrüstung, Neubau oder Rauchwarnmelderservice wählen")
    items = [i for i in d.get("items", []) if int(i.get("per_unit", 0)) > 0 or int(i.get("qty", 0)) > 0]
    if not items:
        raise RuleError("Mindestens ein Gerät angeben")
    cid = seq(con, "customers", "K-", 1001)
    con.execute("INSERT INTO customers VALUES(?,?,?,?,?,?,?,?)",
                (cid, d["customer"], d.get("kind", "Verwaltung"), 0, 300 + h(d["customer"], 450), d.get("payment", "Überweisung"),
                 int(bool(d.get("einvoice", True))), d.get("email", "")))
    pid = seq(con, "properties", "O-", 1001)
    con.execute("INSERT INTO properties VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (pid, cid, d["street"], d["plz"], d["city"], d.get("prop_kind", "MFH"), int(d["units"]),
                 d.get("heating", "Heizkörper"), int(h(d["street"], 3) > 0), 0, d.get("contact", ""), d.get("access_note", ""),
                 int(bool(d.get("radiators_known", True)))))
    return create_lead(con, case, cid, pid, items, d.get("billing") or CASES[case]["billing"], None,
                       "Minol direct Kundenportal", d.get("note") or CASES[case]["title"], actor)


# ---------- Schritt 2: Angebot ----------
def make_quote(con, lid, actor="Vertrieb"):
    lead = db.row(con, "SELECT * FROM leads WHERE id=?", lid)
    if not lead:
        raise RuleError("Anfrage nicht gefunden")
    if lead["status"] != "neu":
        raise RuleError(f"Anfrage ist bereits {lead['status']}")
    prop = property_of(con, lead["property_id"])
    qty = totals(prop, json.loads(lead["items"]))
    lines = price_lines(con, qty, lead["billing"], lead["maintenance"])
    once, year = sums(lines)
    m = tr.mode(con, "vertrieb")
    qid = seq(con, "quotes", "ANG-", 2301)
    con.execute("INSERT INTO quotes VALUES(?,?,?,?,?,?,?,?)",
                (qid, lid, json.dumps(lines), once, "offen", secrets.token_urlsafe(6), db.now(), m))
    con.execute("UPDATE leads SET status='Angebot' WHERE id=?", (lid,))
    if m in ("sap", "parallel"):
        log(con, None, 2, actor, f"Angebot {qid} im Angebotsportal kalkuliert und in Dynamics 365 abgelegt", system=legacy("vertrieb"))
    if m in ("stegarc", "parallel"):
        log(con, None, 2, actor, f"Angebot {qid} in STEGARC aus dem Katalog kalkuliert, persönlicher Angebotslink erzeugt")
    if m == "parallel":
        tr.reconcile(con, None, "vertrieb", round(once + year, 2), round(once + year, 2), f"Angebot {qid}")
    return qid


# ---------- Schritt 3: Auftrag und Vertrag ----------
def accept_quote(con, qid, actor="Kunde", via_link=False):
    q = db.row(con, "SELECT * FROM quotes WHERE id=?", qid)
    if not q:
        raise RuleError("Angebot nicht gefunden")
    if q["status"] != "offen":
        raise RuleError(f"Angebot ist bereits {q['status']}")
    lead = db.row(con, "SELECT * FROM leads WHERE id=?", q["lead_id"])
    prop = property_of(con, lead["property_id"])
    items = json.loads(lead["items"])
    oid = seq(con, "orders", "MO-", 48301)
    case = lead["case_type"]
    con.execute("""INSERT INTO orders(id,lead_id,quote_id,case_type,customer_id,property_id,items,billing,maintenance,
                   step,status,priority,systems,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (oid, lead["id"], qid, case, lead["customer_id"], lead["property_id"], json.dumps(items), lead["billing"],
                 lead["maintenance"], 3, "Auftrag angelegt", "normal", "{}", db.now(), db.now()))
    con.execute("UPDATE quotes SET status='angenommen' WHERE id=?", (qid,))
    con.execute("UPDATE leads SET status='Auftrag' WHERE id=?", (lead["id"],))
    src = "nachsorge" if case == "eichtausch" else q["system"]
    tr.record(con, oid, 1, src)
    tr.record(con, oid, 2, src)
    con.execute("UPDATE events SET order_id=? WHERE order_id IS NULL AND (text LIKE ? OR text LIKE ?)",
                (oid, f"%{lead['id']}%", f"%{qid}%"))
    log(con, oid, 3, actor, f"Angebot {qid} angenommen" + (" über den persönlichen Angebotslink" if via_link else ""),
        system="Portal" if via_link else sysname(con, "vertrieb"))
    for u in range(1, prop["units"] + 1):
        plan = {i["material"]: i["per_unit"] for i in items if i.get("per_unit")}
        con.execute("INSERT INTO units(order_id,name,plan,status,attempts,note) VALUES(?,?,?,?,?,?)",
                    (oid, f"W{u:02d}", json.dumps(plan), "offen", 0, ""))
    building = {i["material"]: i["qty"] for i in items if i.get("qty")}
    if building:
        con.execute("INSERT INTO units(order_id,name,plan,status,attempts,note) VALUES(?,?,?,?,?,?)",
                    (oid, "Technikraum", json.dumps(building), "offen", 0, ""))
    try:
        create_sales_doc(con, oid)
    except SAPError as e:
        set_step(con, oid, 3, "Fehler SAP", blocked_reason=str(e))
        log(con, oid, 3, "System", f"SAP-Fehler: {e}", kind="error", system="SAP")
        return oid
    run_checks(con, oid)
    return oid


def accept_by_link(con, token):
    q = db.row(con, "SELECT * FROM quotes WHERE link=?", token)
    if not q:
        raise RuleError("Angebotslink ungültig")
    return accept_quote(con, q["id"], "Kunde", True)


def create_sales_doc(con, oid):
    o = get_order(con, oid)
    m = tr.mode(con, "kundenauftrag")
    so = st = None
    if m in ("sap", "parallel"):
        so = adapter().create_sales_order(con, o["customer_id"], o["items"])
        log(con, oid, 3, "System", f"Kundenauftrag {so} in SAP angelegt (Z_AUFTRAG_ANLAGE)", system="SAP")
    if m in ("stegarc", "parallel"):
        st = seq(con, "orders", "KA-", 30000)
        log(con, oid, 3, "System", f"Kundenauftrag {st} in STEGARC angelegt")
    if m == "parallel":
        d = tr.reconcile(con, oid, "kundenauftrag", o["items"], o["items"], f"{so} ↔ {st}")
        log(con, oid, 3, "Abstimmung", f"Kundenauftrag SAP und STEGARC verglichen: Differenz {d}")
    kind = {"kauf": "Wartungsvertrag" if o["maintenance"] else None, "miete": "Mietvertrag", "service": "Servicevertrag Rauchwarnmelder",
            "wartung": None}[o["billing"]]
    if kind:
        cid = seq(con, "contracts", "V-", 7001)
        con.execute("INSERT INTO contracts VALUES(?,?,?,?,?,?,?,?)",
                    (cid, oid, o["customer_id"], kind, 0, None, 5 if kind == "Wartungsvertrag" else 10, "angelegt"))
        log(con, oid, 3, "System", f"{kind} {cid} angelegt, Start mit der Abnahme", system=sysname(con, "kundenauftrag", m))
    set_step(con, oid, 3, "Auftrag angelegt", sap_sales_order=so, st_sales_order=st)
    tr.record(con, oid, 3, m)


# ---------- Schritt 4: Prüfungen ----------
CHECKS = [("bonitaet", "Bonität und Zahlungsweise"), ("objekt", "Objektdaten vollständig"),
          ("technik", "Technische Machbarkeit und Funk"), ("recht", "Fristen und Normen"), ("material", "Material verfügbar")]
CHECK_LABEL = dict(CHECKS)
DECISIONS = {
    "bonitaet": {"approve": "Freigabe durch Kreditmanagement (Überweisung, Mahnwesen greift)",
                 "approve_debit": "Freigabe mit Auflage SEPA-Lastschrift", "reject": "Auftrag ablehnen"},
    "objekt": {"data_received": "Objektdaten vom Kunden erhalten"},
    "technik": {"apply": "Vorschlag übernehmen (Positionen anpassen, Nachtrag)"},
    "material": {"transfer": "Umlagerung buchen"},
}


def run_checks(con, oid, actor="System"):
    o = get_order(con, oid)
    prop = property_of(con, o["property_id"])
    cust = db.row(con, "SELECT * FROM customers WHERE id=?", o["customer_id"])
    m = tr.mode(con, "pruefung")
    s = sysname(con, "pruefung", m)
    tr.record(con, oid, 4, m)
    done = {r["code"] for r in db.rows(con, "SELECT code FROM checks WHERE order_id=? AND result IN ('ok','freigegeben')", oid)}
    con.execute("DELETE FROM checks WHERE order_id=? AND result NOT IN ('ok','freigegeben')", (oid,))
    qty = totals(prop, o["items"])

    def put(code, result, note, system=s):
        if code in done:
            return
        con.execute("INSERT INTO checks(order_id,code,label,result,note,decided_by,ts,system) VALUES(?,?,?,?,?,?,?,?)",
                    (oid, code, CHECK_LABEL[code], result, note, None, db.now(), system))
        if result != "ok":
            log(con, oid, 4, actor, f"Prüfung {CHECK_LABEL[code]}: {note}", kind="decision", system=system)

    # Bonität
    sc = cust["credit_score"]
    if sc >= 650 or (cust["existing"] and sc >= 600):
        put("bonitaet", "ok", f"Score {sc}, {'Bestandskunde' if cust['existing'] else 'Neukunde'}, {cust['payment']}")
    elif sc >= 600 and cust["payment"] == "Lastschrift":
        put("bonitaet", "ok", f"Neukunde, Score {sc}: freigegeben, weil SEPA-Lastschrift vereinbart")
    else:
        put("bonitaet", "entscheidung", f"Score {sc} unter Schwelle. Freigabe mit Auflage Lastschrift oder ablehnen")
    # Objektdaten
    if "HKV" in qty and not prop["radiators_known"]:
        put("objekt", "entscheidung", "Anzahl Heizkörper je Wohnung fehlt. Daten über Minol direct anfordern")
    else:
        put("objekt", "ok", f"{prop['units']} Nutzeinheiten, {prop['heating']}, Zugang: {prop['access_note'] or 'nach Absprache'}")
    # Technik und Funk: im Altprozess nicht geprüft
    problems = []
    if "HKV" in qty and "Fußboden" in (prop["heating"] or ""):
        problems.append("Fußbodenheizung: Heizkostenverteiler nicht möglich, Wärmezähler je Wohnung nötig")
    if not prop["radio_coverage"] and not prop["has_gateway"] and "GW" not in qty:
        problems.append("Keine LoRaWAN-Abdeckung und kein Gateway: Minol Connect Gateway ergänzen")
    if m == "sap":
        put("technik", "ok", "Im Altprozess keine technische Vorprüfung, Probleme zeigen sich erst vor Ort")
    else:
        put("technik", "entscheidung" if problems else "ok", "; ".join(problems) or
            ("Funkabdeckung gegeben" + (", Gateway im Auftrag" if "GW" in qty else "")), system=ST)
        if m == "parallel":
            tr.reconcile(con, oid, "pruefung", "ohne Befund", "; ".join(problems) or "ohne Befund",
                         "Technikprüfung Altprozess ohne Befund · STEGARC: " + ("; ".join(problems) or "ohne Befund"))
    # Fristen und Normen
    notes, prio = [], "normal"
    if o["case_type"] == "umruestung":
        left = (FUNK_DEADLINE - db.today()).days
        notes.append(f"Funkpflicht HKVO bis 31.12.2026: noch {left} Tage" if left >= 0 else f"Funkpflicht seit {-left} Tagen überschritten")
        prio = "dringend" if left < 45 else "normal"
    if o["case_type"] == "eichtausch":
        due = db.row(con, "SELECT MIN(calib_until) AS d FROM installed_base WHERE property_id=?", prop["id"])["d"]
        notes.append(f"Eichfrist endet {due}")
        prio = "dringend"
    if "RWM" in qty:
        notes.append("Rauchwarnmelder: Fachkraft nach DIN 14676-1")
    if cust["einvoice"]:
        notes.append("E-Rechnung (XRechnung) ab 2027")
    put("recht", "ok", "; ".join(notes) or "keine besonderen Fristen", system=s if m == "sap" else ST)
    con.execute("UPDATE orders SET priority=? WHERE id=?", (prio, oid))
    # Material
    p = material_plan(con, oid)
    if not p["feasible"]:
        put("material", "fehlt", "Bestand reicht in keinem Lager")
    elif p["needs_decision"]:
        t = "; ".join(f"{l['transfer']['qty']} × {l['name']} aus {l['transfer']['from_name']}" for l in p["lines"] if l["transfer"])
        put("material", "entscheidung", f"Fehlmenge im {p['warehouse']['name']}. Umlagerung: {t}")
    else:
        put("material", "ok", f"Vollständig im {p['warehouse']['name']}")
    open_ = db.rows(con, "SELECT * FROM checks WHERE order_id=? AND result NOT IN ('ok','freigegeben')", oid)
    if open_:
        set_step(con, oid, 4, f"{len(open_)} Prüfung(en) offen", warehouse_id=p["warehouse"]["id"])
        return False
    log(con, oid, 4, actor, "Alle Prüfungen bestanden, Material reserviert", system=s)
    reserve(con, oid, p)
    set_step(con, oid, 4, "Prüfungen bestanden", warehouse_id=p["warehouse"]["id"])
    create_service_doc(con, oid)
    return True


def decide_check(con, oid, code, decision, actor="Innendienst"):
    o = get_order(con, oid)
    if o["step"] != 4:
        raise RuleError("Prüfungen sind abgeschlossen")
    c = db.row(con, "SELECT * FROM checks WHERE order_id=? AND code=? AND result NOT IN ('ok','freigegeben')", oid, code)
    if not c:
        raise RuleError("Keine offene Prüfung")
    if decision not in DECISIONS.get(code, {}):
        raise RuleError("Entscheidung unbekannt")
    prop = property_of(con, o["property_id"])
    if code == "bonitaet" and decision == "reject":
        con.execute("UPDATE checks SET result='abgelehnt', decided_by=? WHERE id=?", (actor, c["id"]))
        set_step(con, oid, 4, "Abgelehnt (Bonität)", done_at=db.now())
        log(con, oid, 4, actor, "Auftrag wegen Bonität abgelehnt", kind="warn")
        return
    if code == "bonitaet" and decision == "approve_debit":
        con.execute("UPDATE customers SET payment='Lastschrift' WHERE id=?", (o["customer_id"],))
    if code == "objekt":
        con.execute("UPDATE properties SET radiators_known=1 WHERE id=?", (prop["id"],))
    if code == "technik":
        items = o["items"]
        if "Fußboden" in (prop["heating"] or "") and any(i["material"] == "HKV" for i in items):
            items = [{"material": "WMZ", "per_unit": 1} if i["material"] == "HKV" else i for i in items]
            for u in db.rows(con, "SELECT id, plan FROM units WHERE order_id=?", oid):
                p = json.loads(u["plan"])
                if p.pop("HKV", None) is not None:
                    p["WMZ"] = 1
                con.execute("UPDATE units SET plan=? WHERE id=?", (json.dumps(p), u["id"]))
            log(con, oid, 4, actor, "Heizkostenverteiler auf Wärmezähler je Wohnung umgestellt (Nachtrag)", kind="decision")
        if not prop["radio_coverage"] and not prop["has_gateway"] and not any(i["material"] == "GW" for i in items):
            items = items + [{"material": "GW", "qty": 1}]
            con.execute("INSERT INTO units(order_id,name,plan,status,attempts,note) VALUES(?,?,?,?,?,?)",
                        (oid, "Technikraum", json.dumps({"GW": 1}), "offen", 0, "Nachtrag Gateway"))
            log(con, oid, 4, actor, "Minol Connect Gateway als Nachtrag ergänzt", kind="decision")
        con.execute("UPDATE orders SET items=? WHERE id=?", (json.dumps(items), oid))
    if code == "material":
        confirm_transfer(con, oid, actor)
    con.execute("UPDATE checks SET result='freigegeben', decided_by=?, note=note || ? WHERE id=?",
                (actor, f" · {DECISIONS[code][decision]} ({actor})", c["id"]))
    log(con, oid, 4, actor, f"{c['label']}: {DECISIONS[code][decision]}", kind="decision")
    run_checks(con, oid)


def nearest_warehouses(con, plz):
    return sorted(db.rows(con, "SELECT * FROM warehouses"), key=lambda w: abs(int(w["plz_prefix"]) - int(plz[:2])))


def _stock(con, w, m):
    return (db.row(con, "SELECT qty FROM stock WHERE warehouse_id=? AND material=?", w, m) or {"qty": 0})["qty"]


def material_plan(con, oid):
    o = get_order(con, oid)
    prop = property_of(con, o["property_id"])
    whs = nearest_warehouses(con, prop["plz"])
    home, cat = whs[0], catalog(con)
    lines, ok = [], True
    for m, need in totals(prop, o["items"]).items():
        have = _stock(con, home["id"], m)
        line = {"material": m, "name": cat[m]["name"], "need": need, "home": home["id"], "home_qty": have, "transfer": None}
        if have < need:
            src = next((w for w in whs[1:] if _stock(con, w["id"], m) >= need - have), None)
            if src:
                line["transfer"] = {"from": src["id"], "from_name": src["name"], "qty": need - have}
            else:
                ok = False
        lines.append(line)
    return {"warehouse": home, "lines": lines, "feasible": ok, "needs_decision": any(l["transfer"] for l in lines)}


def confirm_transfer(con, oid, actor):
    p = material_plan(con, oid)
    if not p["feasible"]:
        raise RuleError("Umlagerung nicht möglich, Bestand reicht nirgends")
    m = tr.mode(con, "pruefung")
    for l in p["lines"]:
        if l["transfer"]:
            t = l["transfer"]
            if m in ("sap", "parallel"):
                adapter().transfer_stock(con, l["material"], t["qty"], t["from"], l["home"])
            log(con, oid, 4, actor, f"Umlagerung {t['qty']} × {l['name']} {t['from']} → {l['home']} gebucht",
                system="SAP" if m != "stegarc" else ST)
            con.execute("UPDATE stock SET qty=qty-? WHERE warehouse_id=? AND material=?", (t["qty"], t["from"], l["material"]))
            con.execute("UPDATE stock SET qty=qty+? WHERE warehouse_id=? AND material=?", (t["qty"], l["home"], l["material"]))


def reserve(con, oid, plan):
    for l in plan["lines"]:
        con.execute("UPDATE stock SET qty=MAX(qty-?,0) WHERE warehouse_id=? AND material=?", (l["need"], l["home"], l["material"]))


# ---------- Schritt 5: Montageauftrag ----------
def create_service_doc(con, oid):
    o = get_order(con, oid)
    m = tr.mode(con, "serviceauftrag")
    if m in ("sap", "parallel") and not o["sap_sales_order"]:
        m = "stegarc"
        log(con, oid, 5, "System", "Kein SAP-Kundenauftrag vorhanden, Montageauftrag wird in STEGARC geführt")
    sv = st = None
    if m in ("sap", "parallel"):
        sv = adapter().create_service_order(con, o["sap_sales_order"])
        log(con, oid, 5, "System", f"Serviceauftrag {sv} in S/4HANA Service angelegt", system="SAP")
    if m in ("stegarc", "parallel"):
        st = seq(con, "orders", "MA-", 60000)
        log(con, oid, 5, "System", f"Montageauftrag {st} in STEGARC angelegt")
    if m == "parallel":
        d = tr.reconcile(con, oid, "serviceauftrag", o["items"], o["items"], f"{sv} ↔ {st}")
        log(con, oid, 5, "Abstimmung", f"Serviceauftrag verglichen: Differenz {d}")
    set_step(con, oid, 5, "Montageauftrag angelegt", sap_service_order=sv, st_service_order=st)
    tr.record(con, oid, 5, m)
    disposition(con, oid)


# ---------- Schritt 6: Disposition und Termin ----------
def needs(con, o):
    prop = property_of(con, o["property_id"])
    qty = totals(prop, o["items"])
    return {"commercial": "Gewerbe" in prop["kind"], "rwm": "RWM" in qty, "plz2": prop["plz"][:2]}


def partner_proposals(con, oid):
    """Regel: Region, Gewerbe nur zertifiziert, Rauchwarnmelder nur mit DIN-14676-Fachkraft.
    Score = 50 % Qualität + 35 % freie Kapazität + 15 % Kerngebiet."""
    o = get_order(con, oid)
    n = needs(con, o)
    out = []
    for p in db.rows(con, "SELECT * FROM partners"):
        regions = p["regions"].split(",")
        if n["plz2"] not in regions:
            continue
        reasons = []
        if n["commercial"] and not p["commercial"]:
            reasons.append("nicht für Gewerbe zertifiziert")
        if n["rwm"] and not p["rwm_cert"]:
            reasons.append("keine DIN-14676-Fachkraft")
        free = max(p["capacity_week"] - p["open_jobs"], 0) / p["capacity_week"]
        if free == 0:
            reasons.append("ausgelastet")
        score = round(100 * (0.5 * p["quality"] + 0.35 * free + 0.15 * (regions[0] == n["plz2"])), 1)
        out.append({"partner": p, "score": score, "free_ratio": round(free, 2), "eligible": not reasons, "reasons": reasons})
    return sorted(out, key=lambda x: (not x["eligible"], -x["score"]))


def legacy_partner(con, oid):
    """Nachbildung Z_MONT_PARTNER_SEL: erster Partner der Region, Gewerbe nur zertifiziert.
    Keine Prüfung von Kapazität, Qualität oder DIN-14676-Qualifikation."""
    o = get_order(con, oid)
    n = needs(con, o)
    for p in db.rows(con, "SELECT * FROM partners ORDER BY id"):
        if n["plz2"] in p["regions"].split(",") and (not n["commercial"] or p["commercial"]):
            return p
    return None


def disposition(con, oid):
    m = tr.mode(con, "disposition")
    tr.record(con, oid, 6, m)
    set_step(con, oid, 6, "Servicepartner wählen")
    if m == "stegarc":
        best = next((x for x in partner_proposals(con, oid) if x["eligible"]), None)
        log(con, oid, 6, ST, "Vorschlag: " + (f"{best['partner']['name']} (Score {best['score']})" if best else
                                               "kein zulässiger Servicepartner frei") + ". Disposition entscheidet.", kind="decision")
        return
    old = legacy_partner(con, oid)
    if not old:
        log(con, oid, 6, "System", "Z_MONT_PARTNER_SEL findet keinen Servicepartner, Disposition übernimmt", kind="decision", system="SAP")
        return
    if m == "parallel":
        best = next((x for x in partner_proposals(con, oid) if x["eligible"]), None)
        st_name = best["partner"]["name"] if best else "keiner"
        why = f" (Score {best['score']})" if best else ""
        d = tr.reconcile(con, oid, "disposition", old["name"], st_name, f"Z-Programm: {old['name']} · STEGARC: {st_name}{why}")
        log(con, oid, 6, "Abstimmung", f"STEGARC empfiehlt {st_name}, Z-Programm wählt {old['name']}: "
            + ("Differenz 0" if not d else "Abweichung zur Klärung"), kind="decision" if d else "info")
    _assign(con, oid, old, "Z_MONT_PARTNER_SEL", "SAP", "automatisch, ohne Prüfung von Kapazität und Qualifikation")


def _assign(con, oid, partner, actor, system, why):
    con.execute("UPDATE partners SET open_jobs=open_jobs+1 WHERE id=?", (partner["id"],))
    set_step(con, oid, 6, "Wartet auf Annahme durch Servicepartner", partner_id=partner["id"])
    log(con, oid, 6, actor, f"Servicepartner {partner['name']} gesetzt ({why})", system=system)


def assign_partner(con, oid, partner_id, actor="Disposition"):
    o = get_order(con, oid)
    if o["step"] != 6 or o["partner_id"]:
        raise RuleError("Servicepartner kann jetzt nicht gewählt werden")
    p = next((x for x in partner_proposals(con, oid) if x["partner"]["id"] == partner_id), None)
    if not p:
        raise RuleError("Servicepartner deckt die Region nicht ab")
    if not p["eligible"]:
        raise RuleError("Nicht zulässig: " + ", ".join(p["reasons"]))
    _assign(con, oid, p["partner"], actor, ST, f"Score {p['score']}")


def partner_accept(con, oid, technician_id, appointment, actor=None):
    o = get_order(con, oid)
    follow = o["step"] == 7 and o["status"] == "Folgetermin nötig"
    if not ((o["step"] == 6 and o["partner_id"] and not o["appointment_confirmed"]) or follow):
        raise RuleError("Annahme oder Folgetermin jetzt nicht möglich")
    tech = db.row(con, "SELECT * FROM technicians WHERE id=?", technician_id)
    if not tech or tech["partner_id"] != o["partner_id"]:
        raise RuleError("Techniker gehört nicht zum Servicepartner")
    try:
        when = datetime.fromisoformat(appointment)
    except (ValueError, TypeError):
        raise RuleError("Termin im Format JJJJ-MM-TTTHH:MM angeben")
    if when.date() < db.today():
        raise RuleError("Termin liegt in der Vergangenheit")
    m = tr.mode(con, "disposition")
    token = secrets.token_urlsafe(8) if m != "sap" else None
    set_step(con, oid, 6, "Folgetermin beim Kunden bestätigen" if follow else "Termin beim Kunden bestätigen",
             technician_id=technician_id, appointment=appointment, confirm_token=token, appointment_confirmed=0)
    log(con, oid, 6, actor or tech["name"], ("Folgetermin" if follow else "Auftrag angenommen, Termin") +
        f" {when:%d.%m.%Y %H:%M} vorgeschlagen", system=APP)
    if m in ("sap", "parallel"):
        log(con, oid, 6, "System", "Termin im Serviceauftrag gepflegt, Z_TERMIN_MAIL erzeugt Anschreiben an die Verwaltung", system="SAP")
    if m in ("stegarc", "parallel"):
        log(con, oid, 6, "System", "Bestätigungslink an die Verwaltung, Mieterankündigung als Aushang und Mail")
    return token


def confirm_appointment(con, oid, token=None, actor="Kunde"):
    o = get_order(con, oid)
    if o["step"] != 6 or not o["appointment"] or o["appointment_confirmed"]:
        raise RuleError("Kein Termin zur Bestätigung offen")
    if token is not None and token != o["confirm_token"]:
        raise RuleError("Bestätigungslink ungültig")
    set_step(con, oid, 7, "Termin bestätigt", appointment_confirmed=1, confirm_token=None)
    log(con, oid, 6, actor, "Termin bestätigt" + (" per Link" if token else " telefonisch"),
        system=ST if token else sysname(con, "disposition"))


# ---------- Schritt 7: Montage vor Ort, je Nutzeinheit ----------
def units(con, oid):
    out = db.rows(con, "SELECT * FROM units WHERE order_id=? ORDER BY id", oid)
    for u in out:
        u["plan"] = json.loads(u["plan"])
        u["scanned"] = {d["kind"]: d["n"] for d in db.rows(con,
                        "SELECT kind, COUNT(*) AS n FROM devices WHERE order_id=? AND unit=? AND status='montiert' GROUP BY kind", oid, u["name"])}
    return out


def _unit(con, oid, name):
    u = db.row(con, "SELECT * FROM units WHERE order_id=? AND name=?", oid, name)
    if not u:
        raise RuleError(f"Einheit {name} unbekannt")
    return u


def _on_site(con, oid, actor="Techniker"):
    o = get_order(con, oid)
    if o["step"] != 7 or o["status"] == "Folgetermin nötig":
        raise RuleError("Montage läuft gerade nicht (Termin bestätigen oder Folgetermin vereinbaren)")
    if o["status"] == "Termin bestätigt":
        con.execute("UPDATE orders SET status='Montage läuft', visits=visits+1 WHERE id=?", (oid,))
        log(con, oid, 7, actor, f"Besuch {o['visits'] + 1} gestartet", system=APP)
        tr.record(con, oid, 7, "app")
        o = get_order(con, oid)
    return o


def start_job(con, oid, actor):
    _on_site(con, oid, actor)


def add_device(con, oid, unit, kind, serial, actor, extra=False, reason="", ts=None):
    o = _on_site(con, oid, actor)
    u = _unit(con, oid, unit)
    if u["status"] in UNIT_DONE:
        raise RuleError(f"{unit} ist bereits abgeschlossen")
    cat = catalog(con)
    if kind not in cat or cat[kind]["kind"] == "leistung":
        raise RuleError("Gerätetyp unbekannt")
    serial = (serial or "").strip().upper()
    if len(serial) < 6:
        raise RuleError("Gerätenummer zu kurz")
    plan = json.loads(u["plan"])
    have = con.execute("SELECT COUNT(*) FROM devices WHERE order_id=? AND unit=? AND kind=? AND status='montiert'",
                       (oid, unit, kind)).fetchone()[0]
    if kind != "FF" and have >= plan.get(kind, 0) and not extra:
        raise RuleError(f"Plan für {unit} erfüllt. Zusätzliches Gerät als Mehrmenge mit Grund erfassen")
    if (extra or kind == "FF") and not (reason or "").strip():
        raise RuleError("Grund für Mehrmenge oder Fernfühler angeben")
    calib = cat[kind]["calib_years"]
    until = f"{db.today().year + calib}-12-31" if calib else None
    old = None
    if o["case_type"] == "eichtausch":
        b = db.row(con, "SELECT serial FROM installed_base WHERE property_id=? AND unit=? AND kind=? AND calib_until<=?",
                   o["property_id"], unit, kind, "2026-12-31")
        old = b["serial"] if b else None
    try:
        con.execute("INSERT INTO devices(order_id,unit,kind,serial,status,old_serial,radio_ok,extra,scanned_at,calib_until) VALUES(?,?,?,?,?,?,?,?,?,?)",
                    (oid, unit, kind, serial, "montiert", old, None, int(bool(extra) or kind == "FF"), ts or db.now(), until))
    except Exception:
        raise RuleError(f"Gerät {serial} ist bereits erfasst")
    txt = f"{cat[kind]['name']} {serial} in {unit}"
    if extra and kind != "FF":
        txt += f" (Mehrmenge: {reason})"
    if kind == "FF":
        txt += f" ({reason})"
    if old:
        txt += f", Altgerät {old} ausgebaut"
    log(con, oid, 7, actor, txt, system=APP)


def defect_device(con, oid, serial, actor):
    _on_site(con, oid, actor)
    d = db.row(con, "SELECT * FROM devices WHERE order_id=? AND serial=? AND status='montiert'", oid, (serial or "").upper())
    if not d:
        raise RuleError("Gerät nicht gefunden")
    con.execute("UPDATE devices SET status='defekt', serial=serial || '-DEF' WHERE id=?", (d["id"],))
    log(con, oid, 7, actor, f"Gerät {serial} bei Montage defekt, wird ersetzt (Reklamation an Lager)", kind="warn", system=APP)


def unit_result(con, oid, unit, result, actor, note=""):
    _on_site(con, oid, actor)
    u = _unit(con, oid, unit)
    if u["status"] in UNIT_DONE:
        raise RuleError(f"{unit} ist bereits abgeschlossen")
    if result == "erledigt":
        plan = json.loads(u["plan"])
        done = {x["kind"]: x["n"] for x in db.rows(con,
                "SELECT kind, COUNT(*) AS n FROM devices WHERE order_id=? AND unit=? AND status='montiert' GROUP BY kind", oid, unit)}
        miss = [f"{n - done.get(k, 0)} × {k}" for k, n in plan.items() if done.get(k, 0) < n]
        if miss:
            raise RuleError(f"{unit}: noch nicht erfasst: " + ", ".join(miss))
        con.execute("UPDATE units SET status='erledigt', note=? WHERE id=?", (note, u["id"]))
        log(con, oid, 7, actor, f"{unit} erledigt", system=APP)
    elif result in ("nicht_angetroffen", "verweigert"):
        con.execute("UPDATE units SET status=?, attempts=attempts+1, note=? WHERE id=?",
                    ("folgetermin" if result == "nicht_angetroffen" else "verweigert", note, u["id"]))
        log(con, oid, 7, actor, f"{unit}: " + ("Mieter nicht angetroffen, Folgetermin nötig" if result == "nicht_angetroffen"
                                                else "Zugang verweigert") + (f" ({note})" if note else ""), kind="warn", system=APP)
    elif result == "nicht_montierbar":
        if u["attempts"] < 1 and u["status"] != "verweigert":
            raise RuleError("Erst nach erfolglosem Termin oder Verweigerung als nicht montierbar abschließen")
        con.execute("UPDATE units SET status='nicht_montierbar', note=? WHERE id=?",
                    (note or "Duldungsaufforderung an die Verwaltung", u["id"]))
        log(con, oid, 7, actor, f"{unit} nicht montierbar: Duldungsaufforderung an die Verwaltung, Verbrauch wird nach HKVO geschätzt",
            kind="warn", system=APP)
    else:
        raise RuleError("Ergebnis unbekannt")


def add_photo(con, oid, unit, name, data, actor, ts=None):
    _on_site(con, oid, actor)
    if data and len(data) > 3_000_000:
        raise RuleError("Foto zu groß")
    con.execute("INSERT INTO photos(order_id,unit,name,data,taken_at) VALUES(?,?,?,?,?)", (oid, unit, name, data, ts or db.now()))
    log(con, oid, 7, actor, f"Foto {unit or ''} aufgenommen", system=APP)


def finish_visit(con, oid, signature, actor):
    o = _on_site(con, oid, actor)
    if not signature or len(signature.strip()) < 3:
        raise RuleError("Unterschrift (Name) fehlt")
    us = units(con, oid)
    worked = [u for u in us if u["status"] == "erledigt"]
    photos = {r["unit"] for r in db.rows(con, "SELECT DISTINCT unit FROM photos WHERE order_id=?", oid)}
    if worked and len(photos) < min(3, len(worked)):
        raise RuleError(f"Noch {min(3, len(worked)) - len(photos)} Foto(s) aus erledigten Einheiten")
    if any(u["status"] == "offen" for u in us):
        raise RuleError("Für jede Einheit ein Ergebnis erfassen (erledigt, nicht angetroffen, verweigert)")
    con.execute("UPDATE orders SET signature=? WHERE id=?", (signature.strip(), oid))
    pending = [u["name"] for u in us if u["status"] not in UNIT_DONE]
    if pending:
        set_step(con, oid, 7, "Folgetermin nötig", appointment_confirmed=0)
        log(con, oid, 7, actor, f"Besuch beendet, offen: {', '.join(pending)}. Folgetermin vereinbaren", kind="decision", system=APP)
        return
    log(con, oid, 7, actor, f"Montage abgeschlossen nach {o['visits']} Besuch(en), Unterschrift {signature.strip()}", system=APP)
    feedback(con, oid)


# ---------- Schritt 8: Rückmeldung ----------
def feedback(con, oid, actor="System"):
    o = get_order(con, oid)
    m = tr.mode(con, "rueckmeldung")
    if m in ("sap", "parallel") and not o["sap_service_order"]:
        m = "stegarc"
    devs = db.rows(con, "SELECT * FROM devices WHERE order_id=? AND status='montiert'", oid)
    cat = catalog(con)
    if m in ("sap", "parallel"):
        adapter().post_confirmation(con, o["sap_service_order"], {"order": oid, "devices": [d["serial"] for d in devs]})
        log(con, oid, 8, actor, f"Rückmeldung mit {len(devs)} Geräten an {o['sap_service_order']} gebucht (Z_RM_GERAETE_UPLOAD)", system="SAP")
    if m in ("stegarc", "parallel"):
        log(con, oid, 8, actor, f"Rückmeldung in STEGARC: {len(devs)} Geräte im Gerätestamm, Montageprotokoll erzeugt")
    if m == "parallel":
        tr.reconcile(con, oid, "rueckmeldung", len(devs), len(devs), "Geräteanzahl")
    for d in devs:
        if d["kind"] == "FF":
            continue
        con.execute("INSERT OR REPLACE INTO installed_base VALUES(?,?,?,?,?,?,?)",
                    (d["serial"], o["property_id"], d["unit"], d["kind"], db.today().isoformat(), d["calib_until"],
                     "Wartungsvertrag" if o["maintenance"] else BILLING[o["billing"]]))
        if d["old_serial"]:
            con.execute("DELETE FROM installed_base WHERE serial=?", (d["old_serial"],))
    plan = totals(property_of(con, o["property_id"]), o["items"])
    ist = {}
    for d in devs:
        ist[d["kind"]] = ist.get(d["kind"], 0) + 1
    diff = [f"{k}: Plan {plan.get(k, 0)}, Ist {ist.get(k, 0)}" for k in sorted(set(plan) | set(ist)) if plan.get(k, 0) != ist.get(k, 0)]
    if diff:
        log(con, oid, 8, actor, "Abweichung Plan/Ist: " + "; ".join(diff), kind="decision")
    lines = [{"text": f"Montage {cat[k]['name']}", "qty": n, "price": round(cat[k]["install"] * 0.7, 2)}
             for k, n in ist.items() if cat[k]["install"]]
    lines.append({"text": "Anfahrt je Besuch", "qty": o["visits"], "price": 12.0})
    net = round(sum(l["qty"] * l["price"] for l in lines), 2)
    cn = seq(con, "credit_notes", "GS-", 9001)
    con.execute("INSERT INTO credit_notes VALUES(?,?,?,?,?,?)", (cn, oid, o["partner_id"], json.dumps(lines), net, db.now()))
    fi = fibu.post(con, "Kreditor-Gutschrift", cn, net, oid)
    log(con, oid, 8, actor, f"Gutschrift {cn} an den Servicepartner über {eur(net)} netto, Beleg {fi} in {fibu.where(con)}", system=fibu.system(con))
    tr.record(con, oid, 8, m)
    set_step(con, oid, 9, "Funkprüfung läuft")
    acceptance(con, oid)


# ---------- Schritt 9: Abnahme und Funkprüfung ----------
def gateway_ok(con, o):
    prop = property_of(con, o["property_id"])
    has_gw = con.execute("SELECT COUNT(*) FROM devices WHERE order_id=? AND kind='GW' AND status='montiert'", (o["id"],)).fetchone()[0]
    return bool(prop["radio_coverage"] or prop["has_gateway"] or has_gw)


def acceptance(con, oid, actor="System"):
    o = get_order(con, oid)
    cat = catalog(con)
    gw = gateway_ok(con, o)
    fails = []
    for d in db.rows(con, "SELECT * FROM devices WHERE order_id=? AND status='montiert'", oid):
        if not cat[d["kind"]]["needs_radio"]:
            continue
        ok = gw and (d["radio_ok"] == 1 or (d["radio_ok"] is None and h(d["serial"], 19) != 0))
        con.execute("UPDATE devices SET radio_ok=? WHERE id=?", (int(ok), d["id"]))
        if not ok:
            fails.append(d["serial"])
    tr.record(con, oid, 9, tr.mode(con, "rueckmeldung"))
    if fails:
        why = "kein Gateway und keine LoRaWAN-Abdeckung" if not gw else "kein Telegramm im Minol Connect"
        set_step(con, oid, 9, f"Nacharbeit Funk: {len(fails)} Gerät(e)", blocked_reason=why)
        log(con, oid, 9, actor, f"Funkprüfung: {len(fails)} Gerät(e) ohne Empfang ({why})", kind="decision", system="Minol Connect")
        return
    log(con, oid, 9, actor, "Funkprüfung bestanden: alle Geräte senden an Minol Connect. Abnahmeprotokoll erstellt", system="Minol Connect")
    con.execute("UPDATE contracts SET status='aktiv', start=? WHERE order_id=?", (db.today().isoformat(), oid))
    set_step(con, oid, 9, "Abgenommen", blocked_reason=None)
    billing(con, oid)


def rework(con, oid, action, actor="Disposition"):
    o = get_order(con, oid)
    if o["step"] != 9 or not o["status"].startswith("Nacharbeit"):
        raise RuleError("Keine Nacharbeit offen")
    if action == "gateway":
        if gateway_ok(con, o):
            raise RuleError("Gateway ist vorhanden, Geräte neu anlernen")
        serial = f"GW-{h(oid, 900000) + 100000}"
        con.execute("INSERT INTO devices(order_id,unit,kind,serial,status,radio_ok,extra,scanned_at) VALUES(?,?,?,?,?,?,?,?)",
                    (oid, "Technikraum", "GW", serial, "montiert", None, 1, db.now()))
        con.execute("UPDATE orders SET visits=visits+1 WHERE id=?", (oid,))
        log(con, oid, 9, actor, f"Nachtrag: Minol Connect Gateway {serial} nachgerüstet (zusätzlicher Besuch, berechenbar)", kind="decision")
    elif action == "relearn":
        if not gateway_ok(con, o):
            raise RuleError("Ohne Gateway hilft Neuanlernen nicht. Erst Gateway nachrüsten")
        con.execute("UPDATE devices SET radio_ok=1 WHERE order_id=? AND radio_ok=0", (oid,))
        log(con, oid, 9, actor, "Geräte im Minol Connect neu angelernt, Telegramme empfangen", system="Minol Connect")
    else:
        raise RuleError("Aktion unbekannt")
    acceptance(con, oid)


# ---------- Schritt 10: Rechnung ----------
def actual_qty(con, oid):
    return {d["kind"]: d["n"] for d in db.rows(con,
            "SELECT kind, COUNT(*) AS n FROM devices WHERE order_id=? AND status='montiert' GROUP BY kind", oid)}


def billing(con, oid, actor="System"):
    o = get_order(con, oid)
    cust = db.row(con, "SELECT * FROM customers WHERE id=?", o["customer_id"])
    m = tr.mode(con, "faktura")
    if m in ("sap", "parallel") and not o["sap_sales_order"]:
        m = "stegarc"
    qty = actual_qty(con, oid)
    missed = db.row(con, "SELECT COALESCE(SUM(attempts),0) AS n FROM units WHERE order_id=? AND status='erledigt'", oid)["n"]
    if missed:
        qty["FT"] = missed
    lines = price_lines(con, qty, o["billing"], o["maintenance"])
    once, year = sums(lines)
    con.execute("UPDATE contracts SET annual=? WHERE order_id=?", (year, oid))
    bill = [l for l in lines if l["type"] == "einmalig" and l["price"] > 0]
    if o["billing"] in ("miete", "service"):
        bill += [dict(l, text=l["text"] + ", 1. Vertragsjahr") for l in lines if l["type"] == "jaehrlich"]
    net = round(sum(l["qty"] * l["price"] for l in bill), 2)
    tr.record(con, oid, 10, m)
    if net <= 0:
        log(con, oid, 10, actor, "Keine Rechnung: Leistung im Wartungsvertrag enthalten", system=sysname(con, "faktura", m))
        tr.record(con, oid, 11, "sap")
        aftercare(con, oid)
        return
    inv = seq(con, "invoices", "RE-", 260001)
    vat = round(net * VAT, 2)
    due = (db.today() + timedelta(days=14)).isoformat()
    fmt = "XRechnung (UBL 2.1)" if cust["einvoice"] else "PDF mit ZUGFeRD"
    if m in ("sap", "parallel"):
        adapter().post_billing(con, oid, o["sap_sales_order"], sum(qty.values()))
        log(con, oid, 10, actor, f"Faktura {inv} in SAP SD erzeugt (Z_SD_FAKTURA_MIETE, Z_EINVOICE_XRECH)", system="SAP")
    if m in ("stegarc", "parallel"):
        log(con, oid, 10, actor, f"Rechnung {inv} in STEGARC erzeugt, {fmt}")
    if m == "parallel":
        tr.reconcile(con, oid, "faktura", net, net, f"Rechnung {inv}")
    fi = fibu.post(con, "Debitor-Rechnung", inv, round(net + vat, 2), oid)
    con.execute("INSERT INTO invoices VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (inv, oid, o["customer_id"], BILLING[o["billing"]], json.dumps(bill), net, vat, round(net + vat, 2), 0,
                 db.today().isoformat(), due, "offen", 0, cust["payment"], fmt, m, fi))
    log(con, oid, 10, actor, f"Rechnung {inv} über {eur(net + vat)} brutto an {cust['name']}, fällig {due}, {cust['payment']}. "
        f"Offener Posten {fi} in {fibu.where(con)}", system=fibu.system(con))
    set_step(con, oid, 11, "Zahlung offen")


# ---------- Schritt 11: Zahlungseingang (SAP FI) ----------
def pay(con, inv_id, amount, method="Überweisung", actor="Buchhaltung", note=""):
    inv = db.row(con, "SELECT * FROM invoices WHERE id=?", inv_id)
    if not inv:
        raise RuleError("Rechnung nicht gefunden")
    if inv["status"] == "bezahlt":
        raise RuleError("Rechnung ist bereits bezahlt")
    amount = round(float(amount or 0), 2)
    if amount <= 0:
        raise RuleError("Betrag muss größer 0 sein")
    amount = min(amount, round(inv["gross"] - inv["paid"], 2))
    con.execute("INSERT INTO payments(invoice_id,amount,method,ts,note) VALUES(?,?,?,?,?)", (inv_id, amount, method, db.now(), note))
    paid = round(inv["paid"] + amount, 2)
    status = "bezahlt" if paid >= inv["gross"] - 0.005 else "teilbezahlt"
    con.execute("UPDATE invoices SET paid=?, status=? WHERE id=?", (paid, status, inv_id))
    fi = fibu.post(con, "Zahlungseingang", inv_id, amount, inv["order_id"])
    log(con, inv["order_id"], 11, actor, f"Zahlungseingang {eur(amount)} auf {inv_id} ({method}), Ausgleich {fi} in {fibu.where(con)}"
        + ("" if status == "bezahlt" else f", Rest {eur(inv['gross'] - paid)}"), system=fibu.system(con))
    if inv["order_id"]:
        tr.record(con, inv["order_id"], 11, tr.mode(con, "finanzen"))
    if status == "bezahlt" and inv["order_id"] and not db.row(con, "SELECT 1 AS x FROM invoices WHERE order_id=? AND status!='bezahlt'", inv["order_id"]):
        o = get_order(con, inv["order_id"])
        if not o["done_at"]:
            aftercare(con, inv["order_id"])
        else:
            set_step(con, o["id"], 12, "Abgeschlossen")


def return_debit(con, inv_id, actor="Bank"):
    inv = db.row(con, "SELECT * FROM invoices WHERE id=?", inv_id)
    if not inv or inv["paid"] <= 0 or not db.row(con, "SELECT 1 AS x FROM payments WHERE invoice_id=? AND method='SEPA-Lastschrift'", inv_id):
        raise RuleError("Nur bei eingezogener Lastschrift möglich")
    con.execute("INSERT INTO payments(invoice_id,amount,method,ts,note) VALUES(?,?,?,?,?)",
                (inv_id, -inv["paid"], "Rücklastschrift", db.now(), "Konto nicht gedeckt, Bankgebühr 8,50 €"))
    con.execute("UPDATE invoices SET paid=0, status='Rücklastschrift', gross=gross+8.5, method='Überweisung', due=? WHERE id=?",
                ((db.today() + timedelta(days=7)).isoformat(), inv_id))
    fibu.post(con, "Rücklastschrift", inv_id, -inv["paid"], inv["order_id"])
    set_step(con, inv["order_id"], 11, "Rücklastschrift, Zahlung offen")
    log(con, inv["order_id"], 11, actor, f"Rücklastschrift auf {inv_id}: Bankgebühr 8,50 € weiterbelastet, Zahlung per Überweisung binnen 7 Tagen",
        kind="warn", system=fibu.system(con))


def run_payments(con, actor=None):
    """Lastschrift-Einzug bei Fälligkeit; Mahnstufe 1 ab 7, Stufe 2 ab 21 Tagen Verzug (5 € Gebühr)."""
    t = db.today()
    n = 0
    actor = actor or f"{fibu.where(con)}: Zahl- und Mahnlauf"
    for inv in db.rows(con, "SELECT * FROM invoices WHERE status!='bezahlt'"):
        due = date.fromisoformat(inv["due"])
        if inv["method"] == "Lastschrift" and inv["status"] == "offen" and t >= due:
            pay(con, inv["id"], inv["gross"] - inv["paid"], "SEPA-Lastschrift", actor, "Einzug zur Fälligkeit")
            n += 1
            continue
        late = (t - due).days
        level = 2 if late >= 21 else 1 if late >= 7 else 0
        if level > inv["dunning"]:
            fee = 5.0 if level == 2 else 0.0
            con.execute("UPDATE invoices SET dunning=?, gross=gross+?, status=? WHERE id=?", (level, fee, f"Mahnstufe {level}", inv["id"]))
            set_step(con, inv["order_id"], 11, f"Mahnstufe {level}")
            log(con, inv["order_id"], 11, actor, f"Mahnstufe {level} für {inv['id']} ({late} Tage überfällig)"
                + (", Mahngebühr 5,00 €" if fee else ""), kind="warn", system=fibu.system(con))
            n += 1
    return n


# ---------- Schritt 12: Folgeprozesse ----------
def aftercare(con, oid, actor="System"):
    o = get_order(con, oid)
    m = tr.mode(con, "nachsorge")
    s = sysname(con, "nachsorge", m)
    t = db.today()
    cat = catalog(con)
    fu = []
    for d in db.rows(con, "SELECT kind, MIN(calib_until) AS c, COUNT(*) AS n FROM devices WHERE order_id=? AND status='montiert' GROUP BY kind", oid):
        if d["c"]:
            fu.append(("Eichtausch", d["c"], f"{d['n']} × {cat[d['kind']]['name']}"))
        if d["kind"] == "RWM":
            fu.append(("Ferninspektion Rauchwarnmelder", (t + timedelta(days=365)).isoformat(), f"{d['n']} Melder, DIN 14676-1, per Funk"))
    kinds = {d["kind"] for d in db.rows(con, "SELECT DISTINCT kind FROM devices WHERE order_id=?", oid)}
    if kinds & {"HKV", "WMZ"} and o["case_type"] != "eichtausch":
        fu.append(("Erste Heizkostenabrechnung", f"{t.year + 1}-12-31", "Abrechnungszeitraum endet, Kosten und Nutzerdaten anfordern"))
    for c in db.rows(con, "SELECT * FROM contracts WHERE order_id=?", oid):
        fu.append((f"Jahresrechnung {c['kind']}", (t + timedelta(days=365)).isoformat(), f"{eur(c['annual'])} netto je Jahr"))
    for kind, due, note in fu:
        con.execute("INSERT INTO followups(order_id,property_id,kind,due,note,system) VALUES(?,?,?,?,?,?)",
                    (oid, o["property_id"], kind, due, note, s))
    log(con, oid, 12, actor, f"{len(fu)} Folgeprozesse geplant: " + ", ".join(sorted({k for k, _, _ in fu})), system=s)
    tr.record(con, oid, 12, m)
    con.execute("UPDATE partners SET open_jobs=MAX(open_jobs-1,0) WHERE id=?", (o["partner_id"],))
    con.execute("UPDATE leads SET status='abgeschlossen' WHERE id=?", (o["lead_id"],))
    set_step(con, oid, 12, "Abgeschlossen", done_at=db.now())


def scan_calibration(con, actor="Gerätestamm"):
    """Geräte mit ablaufender Eichfrist im Wartungsvertrag erzeugen automatisch einen Eichtausch-Auftrag."""
    horizon = (db.today() + timedelta(days=60)).isoformat()
    props = db.rows(con, """SELECT property_id, COUNT(*) AS n, MIN(calib_until) AS due FROM installed_base
                            WHERE calib_until<=? AND contract='Wartungsvertrag' GROUP BY property_id""", horizon)
    out = []
    for p in props:
        if db.row(con, "SELECT 1 AS x FROM leads WHERE property_id=? AND case_type='eichtausch' AND status!='abgeschlossen'", p["property_id"]):
            continue
        prop = property_of(con, p["property_id"])
        lid = create_lead(con, "eichtausch", prop["customer_id"], prop["id"], None, "wartung", True,
                          f"Gerätestamm: {p['n']} Geräte, Eichfrist {p['due']}", None, actor)
        qid = make_quote(con, lid, actor)
        out.append(accept_quote(con, qid, "Wartungsvertrag (automatisch)"))
    return out


# ---------- Demo-Hilfe: Besuch mit typischen Varianten ----------
def simulate_visit(con, oid, actor="Techniker (Demo)"):
    """Erster Besuch: eine Einheit nicht angetroffen, ein zusätzlicher Heizkörper, ein verkleideter Heizkörper
    mit Fernfühler, ein defektes Gerät. Folgebesuch: offene Einheiten werden erledigt."""
    o = get_order(con, oid)
    if o["step"] != 7 or o["status"] == "Folgetermin nötig":
        raise RuleError("Montage ist nicht dran (Termin bestätigen oder Folgetermin vereinbaren)")
    first = o["visits"] == 0
    o = _on_site(con, oid, actor)
    v = o["visits"]
    us = [u for u in units(con, oid) if u["status"] not in UNIT_DONE]
    for i, u in enumerate(us):
        name = u["name"]
        if first and i == 1 and name.startswith("W"):
            unit_result(con, oid, name, "nicht_angetroffen", actor, "Aushang war angebracht")
            continue
        for kind, n in u["plan"].items():
            for k in range(u["scanned"].get(kind, 0), n):
                add_device(con, oid, name, kind, f"{kind}-{oid[-5:]}-{name}-{k + 1}-{v}", actor)
        if first and i == 2 and "HKV" in u["plan"]:
            add_device(con, oid, name, "HKV", f"HKV-{oid[-5:]}-{name}-X", actor, True, "zusätzlicher Heizkörper im Bad")
        if first and i == 3 and "HKV" in u["plan"]:
            add_device(con, oid, name, "FF", f"FF-{oid[-5:]}-{name}", actor, True, "Heizkörper verkleidet")
        if first and i == 4:
            kind = next(iter(u["plan"]))
            defect_device(con, oid, f"{kind}-{oid[-5:]}-{name}-1-{v}", actor)
            add_device(con, oid, name, kind, f"{kind}-{oid[-5:]}-{name}-E", actor)
        unit_result(con, oid, name, "erledigt", actor)
        if i < 4:
            add_photo(con, oid, name, "foto.jpg", "data:,", actor)
    finish_visit(con, oid, "Verwaltung (Demo)", actor)
