"""Betrieb und Monitoring: IT-Infrastruktur, Prozesse, Snowflake.

Werte der Engine (Ereignisse, Aufträge, Geräte, Rechnungen) sind echt. Zustand und Latenz der
Fremdsysteme sind simuliert, deterministisch aus der Ereignislast abgeleitet, und so gekennzeichnet.
Snowflake ist als Ziel simuliert: STEGARC exportiert Tabellen und Sichten, wie es ein Konnektor täte.
"""
import json
import time
from datetime import date, datetime, timedelta

from . import db, transition as tr

SYSTEMS = [
    # name, Rolle, Art, Grundlatenz ms, simuliert
    ("STEGARC-Engine", "Prozesse, Regeln, Belege", "live", 18, False),
    ("STEGARC App-Sync", "Offline-Warteschlange der Servicepartner", "live", 40, False),
    ("SAP S/4HANA", "Kundenauftrag, Material, FI", "sap", 180, True),
    ("S/4HANA Service", "Serviceauftrag, Rückmeldung", "sap", 210, True),
    ("Dynamics 365", "Anfragen, Angebote", "crm", 140, True),
    ("Zendesk", "Kundenservice-Tickets", "crm", 120, True),
    ("Minol Connect", "LoRaWAN-Gateways, Gerätetelegramme", "iot", 95, True),
    ("Snowflake", "Datenplattform, Auswertungen", "data", 260, True),
]
EVENT_SYSTEM = {"STEGARC-Engine": ("STEGARC",), "STEGARC App-Sync": ("STEGARC App",), "SAP S/4HANA": ("SAP",),
                "S/4HANA Service": ("SAP",), "Dynamics 365": ("Dynamics 365", "Portal"), "Minol Connect": ("Minol Connect",)}

SF_TABLES = {
    "STEGARC.MINOL.EVENTS": "SELECT id, order_id, ts, step, actor, kind, system FROM events",
    "STEGARC.MINOL.ORDERS": "SELECT id, case_type, customer_id, property_id, billing, step, status, priority, created_at, done_at FROM orders",
    "STEGARC.MINOL.DEVICES": "SELECT order_id, unit, kind, serial, status, radio_ok, extra, calib_until FROM devices",
    "STEGARC.MINOL.INVOICES": "SELECT id, order_id, customer_id, net, gross, paid, status, dunning, due FROM invoices",
    "STEGARC.MINOL.CHECKS": "SELECT order_id, code, result, system FROM checks",
}
SF_VIEWS = {
    "V_DURCHLAUF_JE_SCHRITT": "SELECT step, COUNT(*) AS aktiv, AVG(DATEDIFF('hour', created_at, CURRENT_TIMESTAMP)) AS alter_h FROM ORDERS WHERE done_at IS NULL GROUP BY step",
    "V_FUNKQUOTE": "SELECT order_id, AVG(IFF(radio_ok,1,0)) AS quote FROM DEVICES WHERE status='montiert' GROUP BY order_id",
    "V_OFFENE_POSTEN": "SELECT customer_id, SUM(gross-paid) AS offen, MAX(dunning) AS mahnstufe FROM INVOICES WHERE status<>'bezahlt' GROUP BY customer_id",
    "V_SAP_ZUGRIFFE_JE_AUFTRAG": "SELECT order_id, COUNT_IF(system='SAP') AS sap, COUNT_IF(system LIKE 'STEGARC%') AS stegarc FROM EVENTS GROUP BY order_id",
}


def _load(con, names, minutes=60):
    since = (datetime.fromisoformat(db.now()) - timedelta(minutes=minutes)).isoformat(timespec="seconds")
    q = ",".join("?" * len(names))
    return con.execute(f"SELECT COUNT(*) FROM events WHERE ts>=? AND system IN ({q})", (since, *names)).fetchone()[0]


def infrastructure(con):
    out = []
    for name, role, kind, base, sim in SYSTEMS:
        names = EVENT_SYSTEM.get(name, ())
        calls = _load(con, names) if names else 0
        errors = con.execute(f"SELECT COUNT(*) FROM events WHERE kind='error' AND system IN ({','.join('?' * len(names))})",
                             names).fetchone()[0] if names else 0
        lat = base + min(calls, 400) // 2
        status, note = "ok", ""
        if name == "Minol Connect":
            d = con.execute("SELECT COUNT(*), COALESCE(SUM(radio_ok=0),0) FROM devices WHERE status='montiert' AND radio_ok IS NOT NULL").fetchone()
            gws = con.execute("SELECT COUNT(*) FROM installed_base WHERE kind='GW'").fetchone()[0] + \
                con.execute("SELECT COUNT(*) FROM properties WHERE has_gateway=1").fetchone()[0]
            note = f"{gws} Gateways, {d[0]} neue Geräte geprüft, {d[1]} ohne Telegramm"
            status = "warnung" if d[1] else "ok"
        elif name == "STEGARC App-Sync":
            n = con.execute("SELECT COUNT(*) FROM sync_log").fetchone()[0]
            bad = con.execute("SELECT COUNT(*) FROM sync_log WHERE result LIKE '%\"ok\": false%'").fetchone()[0]
            note = f"{n} übertragene Aktionen, {bad} fachlich abgewiesen"
            status = "warnung" if bad else "ok"
        elif name == "Snowflake":
            s = db.row(con, "SELECT * FROM sf_sync ORDER BY id DESC LIMIT 1")
            pending = con.execute("SELECT COUNT(*) FROM events WHERE id > ?", (int(_setting(con, "sf_last_event", "0")),)).fetchone()[0]
            note = (f"letzte Synchronisierung {s['ts'][11:16]}, {pending} neue Ereignisse" if s else "noch nicht synchronisiert")
            status = "warnung" if pending > 50 or not s else "ok"
        elif name == "SAP S/4HANA" or name == "S/4HANA Service":
            note = f"{calls} Aufrufe in 60 Min., Weg: freigegebene OData-Schnittstelle"
            status = "fehler" if errors else ("warnung" if lat > 350 else "ok")
        else:
            note = f"{calls} Aktionen in 60 Min." if names else "Quelle, nicht angebunden"
        out.append({"name": name, "role": role, "kind": kind, "simulated": sim, "latency_ms": lat if names or sim else None,
                     "calls_60": calls, "errors": errors, "status": status, "note": note})
    return out


def _setting(con, k, d):
    r = db.row(con, "SELECT v FROM settings WHERE k=?", k)
    return r["v"] if r else d


def processes(con):
    from .workflow import STEPS, STEP_NAME, FUNK_DEADLINE
    t = db.today()
    now = datetime.fromisoformat(db.now())
    orders = db.rows(con, "SELECT * FROM orders WHERE done_at IS NULL")
    by_step = []
    for n, name, proc in STEPS:
        here = [o for o in orders if o["step"] == n]
        ages = [(now - datetime.fromisoformat(o["updated_at"])).total_seconds() / 3600 for o in here]
        by_step.append({"step": n, "name": name, "process": proc, "count": len(here),
                        "max_age_h": round(max(ages), 1) if ages else 0})
    alerts = []

    def alert(sev, title, text, oid=None):
        alerts.append({"severity": sev, "title": title, "text": text, "order": oid})

    for o in orders:
        age_h = (now - datetime.fromisoformat(o["updated_at"])).total_seconds() / 3600
        if o["case_type"] == "umruestung" and o["step"] < 9:
            left = (FUNK_DEADLINE - t).days
            if left < 30:
                alert("hoch" if left < 10 else "mittel", "Funkpflicht 31.12.2026",
                      f"{o['id']} steht in Schritt {o['step']} ({STEP_NAME[o['step']]}), " + (f"noch {left} Tage" if left >= 0 else f"Frist seit {-left} Tagen überschritten"), o["id"])
        if o["step"] == 4:
            alert("mittel", "Prüfung offen", f"{o['id']}: {o['status']}", o["id"])
        if o["step"] == 9 and (o["status"] or "").startswith("Nacharbeit"):
            alert("hoch", "Funkprüfung", f"{o['id']}: {o['status']} ({o['blocked_reason']})", o["id"])
        if o["step"] == 7 and o["status"] == "Folgetermin nötig":
            alert("mittel", "Folgetermin", f"{o['id']}: Einheiten offen, Termin vereinbaren", o["id"])
        if age_h > 48 and o["step"] in (6, 7):
            alert("mittel", "Hängt", f"{o['id']} seit {age_h / 24:.0f} Tagen in Schritt {o['step']}", o["id"])
    for inv in db.rows(con, "SELECT * FROM invoices WHERE status!='bezahlt'"):
        late = (t - date.fromisoformat(inv["due"])).days
        if late > 0:
            alert("hoch" if inv["dunning"] >= 2 else "mittel", "Zahlung überfällig",
                  f"{inv['id']} {late} Tage überfällig, offen {inv['gross'] - inv['paid']:.2f} €, {inv['status']}", inv["order_id"])
        if inv["status"] == "Rücklastschrift":
            alert("hoch", "Rücklastschrift", f"{inv['id']}: Lastschrift zurückgegeben", inv["order_id"])
    for r in db.rows(con, "SELECT * FROM recon WHERE diff=1 AND resolved=0"):
        alert("mittel", "Abweichung Parallelbetrieb", f"{tr.PROCESSES[r['process']]['label']}: {r['note']}", r["order_id"])
    fu = db.rows(con, "SELECT kind, COUNT(*) AS n, MIN(due) AS due FROM followups WHERE due<=? GROUP BY kind",
                 (t + timedelta(days=400)).isoformat())
    calib = db.rows(con, "SELECT property_id, COUNT(*) AS n, MIN(calib_until) AS due FROM installed_base WHERE calib_until<=? GROUP BY property_id",
                    (t + timedelta(days=60)).isoformat())
    for c in calib:
        if not db.row(con, "SELECT 1 AS x FROM orders WHERE property_id=? AND case_type='eichtausch' AND done_at IS NULL", c["property_id"]):
            alert("hoch", "Eichfrist", f"{c['n']} Geräte in {c['property_id']} laufen am {c['due']} ab, noch kein Auftrag")
    sev = {"hoch": 0, "mittel": 1, "niedrig": 2}
    alerts.sort(key=lambda a: sev[a["severity"]])
    inv = db.row(con, "SELECT COALESCE(SUM(gross-paid),0) AS open, COUNT(*) AS n FROM invoices WHERE status!='bezahlt'")
    devs = db.row(con, "SELECT COUNT(*) AS n, COALESCE(SUM(radio_ok=1),0) AS ok FROM devices WHERE status='montiert' AND radio_ok IS NOT NULL")
    done = db.rows(con, "SELECT created_at, done_at FROM orders WHERE done_at IS NOT NULL")
    cycle = [(datetime.fromisoformat(d["done_at"]) - datetime.fromisoformat(d["created_at"])).total_seconds() / 86400 for d in done]
    first_time = db.row(con, "SELECT COUNT(*) AS n, COALESCE(SUM(visits=1),0) AS one FROM orders WHERE step>=8")
    return {
        "by_step": by_step, "alerts": alerts, "followups": fu,
        "kpi": {
            "open_orders": len(orders), "done_orders": len(done),
            "avg_cycle_days": round(sum(cycle) / len(cycle), 1) if cycle else None,
            "first_visit_rate": round(first_time["one"] / first_time["n"], 2) if first_time["n"] else None,
            "radio_rate": round(devs["ok"] / devs["n"], 3) if devs["n"] else None,
            "open_items": round(inv["open"], 2), "open_invoices": inv["n"],
        },
    }


def snowflake(con):
    last = db.rows(con, "SELECT * FROM sf_sync ORDER BY id DESC LIMIT 10")
    sizes = {}
    for t, sql in SF_TABLES.items():
        sizes[t] = con.execute(f"SELECT COUNT(*) FROM ({sql})").fetchone()[0]
    return {"tables": [{"name": k, "rows": sizes[k], "source": v} for k, v in SF_TABLES.items()],
            "views": [{"name": k, "sql": v} for k, v in SF_VIEWS.items()], "syncs": last,
            "inbound": [{"name": "STEGARC.MINOL.VERBRAUCH_AUFFAELLIG", "text": "Verbrauchsauffälligkeiten aus Snowflake erzeugen Aufgaben im Kundenservice (Beispiel: TK-77412)"}],
            "connection": "Snowflake-Konnektor (simuliert): Schema STEGARC.MINOL, Rolle STEGARC_LOADER, Warehouse WH_STEGARC_XS"}


def snowflake_sync(con):
    t0 = time.time()
    rows = 0
    for t, sql in SF_TABLES.items():
        rows += con.execute(f"SELECT COUNT(*) FROM ({sql})").fetchone()[0]
    last = con.execute("SELECT COALESCE(MAX(id),0) FROM events").fetchone()[0]
    con.execute("INSERT OR REPLACE INTO settings VALUES('sf_last_event',?)", (str(last),))
    ms = int((time.time() - t0) * 1000) + 300 + rows // 50
    con.execute("INSERT INTO sf_sync(ts,tables,rows,ms) VALUES(?,?,?,?)", (db.now(), json.dumps(list(SF_TABLES)), rows, ms))
    con.execute("INSERT INTO events(order_id,ts,step,actor,kind,text,system) VALUES(?,?,?,?,?,?,?)",
                (None, db.now(), None, "Konnektor", "info", f"Export nach Snowflake: {len(SF_TABLES)} Tabellen, {rows} Zeilen", "Snowflake"))
    return snowflake(con)
