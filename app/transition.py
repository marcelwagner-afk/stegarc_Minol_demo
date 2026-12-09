"""Ablösung Prozess für Prozess: System of Record je Prozess.

Jeder Prozess läuft in genau einem Modus:
  sap       SAP ist führend, STEGARC ist Oberfläche (Experience Layer)
  parallel  SAP bleibt führend, STEGARC rechnet mit; jede Abweichung wird abgestimmt
  stegarc   STEGARC ist führend, SAP erhält nur noch, was es weiter braucht (Faktura, Finanzen)

Umschalten auf STEGARC geht nur aus dem Parallelbetrieb und nur ohne offene Abweichung.
Der Rückweg auf SAP ist jederzeit möglich, solange die Abhängigkeiten passen.
Begriffe und Regeln entsprechen dem Ablöse-Cockpit der STEGARC Suite.
"""
import json

from . import db

MODES = {"sap": "SAP führend", "parallel": "Parallelbetrieb", "stegarc": "STEGARC führend"}

# Reihenfolge = Prozesskette. z: Z-Objekte, die mit der Ablösung entfallen (synthetische Namen)
PROCESSES = {
    "kundenauftrag": {"label": "Kundenauftrag anlegen", "step": 2, "z": ["Z_AUFTRAG_ANLAGE", "Z_SD_PREISFINDUNG_MONT"]},
    "serviceauftrag": {"label": "Montageauftrag (Serviceauftrag)", "step": 3, "z": ["Z_SVO_AUS_KA", "Z_SVO_STATUS"]},
    "material": {"label": "Material und Umlagerung", "step": 4, "z": ["Z_MAT_UMLAGERUNG", "Z_HKV_ZUORDNUNG"]},
    "partnerwahl": {"label": "Servicepartner wählen", "step": 5, "z": ["Z_MONT_PARTNER_SEL", "Z_MONT_NOTIFY_PARTNER"]},
    "termin": {"label": "Annahme und Termin", "step": 6, "z": ["Z_TERMIN_MAIL"]},
    "rueckmeldung": {"label": "Rückmeldung und Gerätedaten", "step": 9, "z": ["Z_RM_GERAETE_UPLOAD", "Z_RWM_WARTUNG_TERM"]},
    "abrechnung": {"label": "Faktura und Finanzbuchhaltung", "step": 9, "z": [], "fixed": "sap"},
}
# Ein Prozess darf nur dann in SAP laufen, wenn sein Vorgänger dort einen Beleg erzeugt.
DEPENDS = {"serviceauftrag": "kundenauftrag", "rueckmeldung": "serviceauftrag"}

PHASES = {
    "heute": {"label": "Heute", "when": "2026", "text": "Alles in SAP, Logik in Z-Programmen, sieben Oberflächen.",
              "modes": {}},
    "layer": {"label": "Experience Layer", "when": "Q1 2027",
              "text": "Ein Arbeitsplatz auf STEGARC. SAP bleibt führend, die Partnerwahl läuft zur Probe parallel.",
              "modes": {"partnerwahl": "parallel"}},
    "entkoppeln": {"label": "Entkoppeln", "when": "2027",
                   "text": "Partnerwahl und Termin führt STEGARC. Die Rückmeldung läuft parallel.",
                   "modes": {"partnerwahl": "stegarc", "termin": "stegarc", "rueckmeldung": "parallel"}},
    "cleancore": {"label": "Clean Core", "when": "2028",
                  "text": "Montage komplett in STEGARC. SAP nahe am Standard, Material läuft parallel.",
                  "modes": {"partnerwahl": "stegarc", "termin": "stegarc", "rueckmeldung": "stegarc",
                            "serviceauftrag": "stegarc", "material": "parallel"}},
    "ziel": {"label": "Zielbild", "when": "ab 2029",
             "text": "Auftrag bis Rückmeldung in STEGARC. SAP führt Finanzen und Faktura.",
             "modes": {p: "stegarc" for p in ("kundenauftrag", "serviceauftrag", "material", "partnerwahl",
                                             "termin", "rueckmeldung")}},
}
DEFAULT_PHASE = "layer"


def init(con):
    con.executescript("""
    CREATE TABLE IF NOT EXISTS owners(process TEXT PRIMARY KEY, mode TEXT, changed_at TEXT, changed_by TEXT);
    CREATE TABLE IF NOT EXISTS transition_log(id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, process TEXT,
      old TEXT, new TEXT, actor TEXT, note TEXT);
    CREATE TABLE IF NOT EXISTS recon(id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, order_id TEXT, process TEXT,
      sap_value TEXT, stegarc_value TEXT, diff INTEGER, resolved INTEGER DEFAULT 0, note TEXT);
    CREATE TABLE IF NOT EXISTS settings(k TEXT PRIMARY KEY, v TEXT);
    """)
    if not db.row(con, "SELECT 1 AS x FROM owners LIMIT 1"):
        apply_phase(con, DEFAULT_PHASE, "Einrichtung")


def modes(con):
    m = {r["process"]: r["mode"] for r in db.rows(con, "SELECT process, mode FROM owners")}
    return {p: PROCESSES[p].get("fixed") or m.get(p, "sap") for p in PROCESSES}


def mode(con, process):
    return modes(con)[process]


def problems(m):
    out = []
    for child, parent in DEPENDS.items():
        if m[parent] == "stegarc" and m[child] != "stegarc":
            out.append(f"„{PROCESSES[child]['label']}“ braucht einen SAP-Beleg aus „{PROCESSES[parent]['label']}“. "
                       f"Erst „{PROCESSES[child]['label']}“ auf STEGARC umstellen.")
    return out


def _write(con, process, new, actor, note=""):
    old = db.row(con, "SELECT mode FROM owners WHERE process=?", process)
    con.execute("INSERT OR REPLACE INTO owners VALUES(?,?,?,?)", (process, new, db.now(), actor))
    if not old or old["mode"] != new:
        con.execute("INSERT INTO transition_log(ts,process,old,new,actor,note) VALUES(?,?,?,?,?,?)",
                    (db.now(), process, old["mode"] if old else None, new, actor, note))


def set_mode(con, process, new, actor):
    from .workflow import RuleError
    if process not in PROCESSES or PROCESSES[process].get("fixed"):
        raise RuleError("Dieser Prozess bleibt in SAP")
    if new not in MODES:
        raise RuleError("Modus unbekannt")
    cur = mode(con, process)
    if new == cur:
        return
    if new == "stegarc":
        if cur != "parallel":
            raise RuleError("Erst in den Parallelbetrieb, dann bei Differenz 0 umschalten")
        st = recon_stats(con, process)
        if st["cases"] == 0:
            raise RuleError("Noch kein Auftrag im Parallelbetrieb abgestimmt")
        if st["open"]:
            raise RuleError(f"{st['open']} offene Abweichung(en) im Parallelbetrieb. Erst klären, dann umschalten")
    m = modes(con)
    m[process] = new
    p = problems(m)
    if p:
        raise RuleError(p[0])
    note = {"stegarc": "Umschaltung bei Differenz 0", "parallel": "Parallelbetrieb gestartet",
            "sap": "Rückweg auf SAP"}[new]
    _write(con, process, new, actor, note)
    con.execute("INSERT OR REPLACE INTO settings VALUES('phase','individuell')")


def apply_phase(con, name, actor):
    from .workflow import RuleError
    if name not in PHASES:
        raise RuleError("Phase unbekannt")
    for p, meta in PROCESSES.items():
        if not meta.get("fixed"):
            _write(con, p, PHASES[name]["modes"].get(p, "sap"), actor, f"Szenario {PHASES[name]['label']}")
    con.execute("INSERT OR REPLACE INTO settings VALUES('phase',?)", (name,))


def current_phase(con):
    r = db.row(con, "SELECT v FROM settings WHERE k='phase'")
    return r["v"] if r else DEFAULT_PHASE


# ---------- je Auftrag: welches System hat welchen Schritt ausgeführt ----------
def record(con, oid, step, system):
    r = db.row(con, "SELECT systems FROM orders WHERE id=?", oid)
    s = json.loads(r["systems"] or "{}") if r else {}
    s[str(step)] = system
    con.execute("UPDATE orders SET systems=? WHERE id=?", (json.dumps(s), oid))


def reconcile(con, oid, process, sap_value, stegarc_value, note=""):
    diff = int(json.dumps(sap_value, sort_keys=True) != json.dumps(stegarc_value, sort_keys=True))
    con.execute("INSERT INTO recon(ts,order_id,process,sap_value,stegarc_value,diff,resolved,note) VALUES(?,?,?,?,?,?,?,?)",
                (db.now(), oid, process, json.dumps(sap_value, ensure_ascii=False),
                 json.dumps(stegarc_value, ensure_ascii=False), diff, 0, note))
    return diff


def resolve(con, rid, actor, note):
    from .workflow import RuleError
    r = db.row(con, "SELECT * FROM recon WHERE id=?", rid)
    if not r:
        raise RuleError("Abstimmung nicht gefunden")
    con.execute("UPDATE recon SET resolved=1, note=? WHERE id=?",
                ((r["note"] + " · " if r["note"] else "") + f"geklärt von {actor}: {note or 'STEGARC-Regel bestätigt'}", rid))


def recon_stats(con, process):
    rows = db.rows(con, "SELECT diff, resolved FROM recon WHERE process=?", process)
    return {"cases": len(rows), "diffs": sum(r["diff"] for r in rows),
            "open": sum(1 for r in rows if r["diff"] and not r["resolved"])}


def summary(con):
    m = modes(con)
    orders = db.rows(con, "SELECT id, systems, done_at FROM orders")
    out = []
    for p, meta in PROCESSES.items():
        runs = {"sap": 0, "parallel": 0, "stegarc": 0}
        for o in orders:
            s = json.loads(o["systems"] or "{}").get(str(meta["step"]))
            if s in runs and p != "abrechnung":
                runs[s] += 1
        out.append({"process": p, **meta, "mode": m[p], "runs": runs, "recon": recon_stats(con, p)})
    movable = [x for x in out if not x.get("fixed")]
    done = [o for o in orders if o["done_at"]]
    sap_calls = con.execute("SELECT COUNT(*) FROM events WHERE system='SAP'").fetchone()[0]
    return {
        "phase": current_phase(con), "phases": PHASES, "modes": MODES, "processes": out,
        "share_stegarc": round(sum(x["mode"] == "stegarc" for x in movable) / len(movable), 2),
        "z_retired": sorted(z for x in movable if x["mode"] == "stegarc" for z in x["z"]),
        "z_total": sorted(z for x in movable for z in x["z"]),
        "sap_calls": sap_calls,
        "sap_calls_per_order": round(sap_calls / len(orders), 1) if orders else None,
        "done_orders": len(done),
        "recon": db.rows(con, "SELECT * FROM recon ORDER BY id DESC LIMIT 30"),
        "log": db.rows(con, "SELECT * FROM transition_log ORDER BY id DESC LIMIT 30"),
        "problems": problems(m),
    }
