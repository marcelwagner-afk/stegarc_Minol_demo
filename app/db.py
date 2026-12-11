"""SQLite-Datenhaltung der STEGARC-Engine für den Mandanten Brunata Minol.

Eine Datei, keine ORM-Abhängigkeit. SAP-Tabellen (sap_*) und Snowflake-Ziel (sf_*)
liegen als Simulation in derselben Datenbank, damit die Demo ohne Fremdsysteme läuft.
Alle Stammdaten sind synthetisch; Preise sind Beispielpreise.
"""
import json
import os
import sqlite3
import threading
from contextlib import contextmanager
from datetime import date, datetime, timedelta

DB_PATH = os.environ.get("MINOL_DB", os.path.join(os.path.dirname(__file__), "..", "data", "minol.db"))
_lock = threading.RLock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings(k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS catalog(code TEXT PRIMARY KEY, name TEXT, kind TEXT, price_buy REAL, rent_year REAL,
  install REAL, service_year REAL, calib_years INTEGER, needs_radio INTEGER);
CREATE TABLE IF NOT EXISTS warehouses(id TEXT PRIMARY KEY, name TEXT, plz_prefix TEXT);
CREATE TABLE IF NOT EXISTS stock(warehouse_id TEXT, material TEXT, qty INTEGER, PRIMARY KEY(warehouse_id, material));
CREATE TABLE IF NOT EXISTS partners(id TEXT PRIMARY KEY, name TEXT, regions TEXT, capacity_week INTEGER,
  quality REAL, commercial INTEGER, rwm_cert INTEGER, open_jobs INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS technicians(id TEXT PRIMARY KEY, partner_id TEXT, name TEXT);
CREATE TABLE IF NOT EXISTS customers(id TEXT PRIMARY KEY, name TEXT, kind TEXT, existing INTEGER, credit_score INTEGER,
  payment TEXT, einvoice INTEGER, email TEXT);
CREATE TABLE IF NOT EXISTS properties(id TEXT PRIMARY KEY, customer_id TEXT, street TEXT, plz TEXT, city TEXT, kind TEXT,
  units INTEGER, heating TEXT, radio_coverage INTEGER, has_gateway INTEGER, contact TEXT, access_note TEXT,
  radiators_known INTEGER);
CREATE TABLE IF NOT EXISTS leads(id TEXT PRIMARY KEY, case_type TEXT, customer_id TEXT, property_id TEXT, items TEXT,
  billing TEXT, maintenance INTEGER, source TEXT, status TEXT, created_at TEXT, note TEXT);
CREATE TABLE IF NOT EXISTS quotes(id TEXT PRIMARY KEY, lead_id TEXT, lines TEXT, net REAL, status TEXT,
  link TEXT, created_at TEXT, system TEXT);
CREATE TABLE IF NOT EXISTS orders(id TEXT PRIMARY KEY, lead_id TEXT, quote_id TEXT, case_type TEXT, customer_id TEXT,
  property_id TEXT, items TEXT, billing TEXT, maintenance INTEGER, step INTEGER, status TEXT, priority TEXT,
  sap_sales_order TEXT, st_sales_order TEXT, sap_service_order TEXT, st_service_order TEXT,
  warehouse_id TEXT, partner_id TEXT, technician_id TEXT, appointment TEXT, appointment_confirmed INTEGER DEFAULT 0,
  confirm_token TEXT, visits INTEGER DEFAULT 0, signature TEXT, blocked_reason TEXT, systems TEXT,
  created_at TEXT, updated_at TEXT, done_at TEXT);
CREATE TABLE IF NOT EXISTS checks(id INTEGER PRIMARY KEY AUTOINCREMENT, order_id TEXT, code TEXT, label TEXT,
  result TEXT, note TEXT, decided_by TEXT, ts TEXT, system TEXT);
CREATE TABLE IF NOT EXISTS units(id INTEGER PRIMARY KEY AUTOINCREMENT, order_id TEXT, name TEXT, plan TEXT,
  status TEXT, attempts INTEGER DEFAULT 0, note TEXT);
CREATE TABLE IF NOT EXISTS devices(id INTEGER PRIMARY KEY AUTOINCREMENT, order_id TEXT, unit TEXT, kind TEXT,
  serial TEXT, status TEXT, old_serial TEXT, radio_ok INTEGER, extra INTEGER DEFAULT 0, scanned_at TEXT,
  calib_until TEXT, UNIQUE(order_id, serial));
CREATE TABLE IF NOT EXISTS installed_base(serial TEXT PRIMARY KEY, property_id TEXT, unit TEXT, kind TEXT,
  installed TEXT, calib_until TEXT, contract TEXT);
CREATE TABLE IF NOT EXISTS photos(id INTEGER PRIMARY KEY AUTOINCREMENT, order_id TEXT, unit TEXT, name TEXT, data TEXT, taken_at TEXT);
CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY AUTOINCREMENT, order_id TEXT, ts TEXT, step INTEGER,
  actor TEXT, kind TEXT, text TEXT, system TEXT);
CREATE TABLE IF NOT EXISTS contracts(id TEXT PRIMARY KEY, order_id TEXT, customer_id TEXT, kind TEXT, annual REAL,
  start TEXT, term_years INTEGER, status TEXT);
CREATE TABLE IF NOT EXISTS invoices(id TEXT PRIMARY KEY, order_id TEXT, customer_id TEXT, kind TEXT, lines TEXT,
  net REAL, vat REAL, gross REAL, paid REAL DEFAULT 0, issued TEXT, due TEXT, status TEXT, dunning INTEGER DEFAULT 0,
  method TEXT, einvoice TEXT, system TEXT, fi_doc TEXT);
CREATE TABLE IF NOT EXISTS payments(id INTEGER PRIMARY KEY AUTOINCREMENT, invoice_id TEXT, amount REAL, method TEXT,
  ts TEXT, note TEXT);
CREATE TABLE IF NOT EXISTS credit_notes(id TEXT PRIMARY KEY, order_id TEXT, partner_id TEXT, lines TEXT, net REAL, ts TEXT);
CREATE TABLE IF NOT EXISTS followups(id INTEGER PRIMARY KEY AUTOINCREMENT, order_id TEXT, property_id TEXT, kind TEXT,
  due TEXT, note TEXT, system TEXT);
CREATE TABLE IF NOT EXISTS tickets(id TEXT PRIMARY KEY, customer TEXT, subject TEXT, body TEXT, status TEXT, order_id TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS sync_log(client_id TEXT PRIMARY KEY, ts TEXT, result TEXT);
CREATE TABLE IF NOT EXISTS sap_sales_orders(id TEXT PRIMARY KEY, customer TEXT, items TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS sap_service_orders(id TEXT PRIMARY KEY, sales_order TEXT, status TEXT, created_at TEXT, confirmed_at TEXT);
CREATE TABLE IF NOT EXISTS sap_confirmations(id INTEGER PRIMARY KEY AUTOINCREMENT, service_order TEXT, payload TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS sap_stock_transfers(id INTEGER PRIMARY KEY AUTOINCREMENT, material TEXT, qty INTEGER, from_wh TEXT, to_wh TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS sap_billing(id TEXT PRIMARY KEY, order_id TEXT, sales_order TEXT, devices INTEGER, created_at TEXT);
CREATE TABLE IF NOT EXISTS sap_fi(id TEXT PRIMARY KEY, kind TEXT, ref TEXT, amount REAL, created_at TEXT);
CREATE TABLE IF NOT EXISTS sf_sync(id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, tables TEXT, rows INTEGER, ms INTEGER);
CREATE TABLE IF NOT EXISTS health(ts TEXT, system TEXT, latency_ms INTEGER, ok INTEGER);
"""


def now() -> str:
    return (datetime.now() + timedelta(days=clock_offset())).isoformat(timespec="seconds")


def today() -> date:
    return (datetime.now() + timedelta(days=clock_offset())).date()


_offset_cache = {"v": 0}


def clock_offset() -> int:
    return _offset_cache["v"]


def connect() -> sqlite3.Connection:
    os.makedirs(os.path.dirname(os.path.abspath(DB_PATH)), exist_ok=True)
    con = sqlite3.connect(DB_PATH, check_same_thread=False)
    con.row_factory = sqlite3.Row
    if not os.environ.get("MINOL_NO_WAL"):
        con.execute("PRAGMA journal_mode=WAL")
    return con



@contextmanager
def tx():
    with _lock:
        con = connect()
        try:
            yield con
            con.commit()
        except Exception:
            con.rollback()
            raise
        finally:
            con.close()


def rows(con, sql, *args):
    return [dict(r) for r in con.execute(sql, args).fetchall()]


def row(con, sql, *args):
    r = con.execute(sql, args).fetchone()
    return dict(r) if r else None


def set_offset(con, days):
    _offset_cache["v"] = int(days)
    con.execute("INSERT OR REPLACE INTO settings VALUES('clock_offset',?)", (str(int(days)),))


def init(reset: bool = False):
    if reset and os.path.exists(DB_PATH):
        for suf in ("", "-wal", "-shm"):
            if os.path.exists(DB_PATH + suf):
                os.remove(DB_PATH + suf)
    _offset_cache["v"] = 0
    with tx() as con:
        con.executescript(SCHEMA)
        r = row(con, "SELECT v FROM settings WHERE k='clock_offset'")
        _offset_cache["v"] = int(r["v"]) if r else 0
        if not row(con, "SELECT 1 AS x FROM catalog LIMIT 1"):
            seed(con)
        from . import transition, fibu, abrechnung
        transition.init(con)
        fibu.init(con)
        abrechnung.init(con)


# Beispielpreise (netto, €). Minol veröffentlicht keine Preise.
CATALOG = [
    # code, name, kind, Kauf, Miete/Jahr, Montage, Service/Jahr, Eichfrist, Funk
    ("HKV", "Funk-Heizkostenverteiler Minometer M8 B.One", "geraet", 39.0, 4.9, 14.0, 1.2, None, 1),
    ("WMZ", "Funk-Wärmezähler Minocal C5 B.One", "geraet", 189.0, 24.0, 65.0, 6.0, 5, 1),
    ("WZK", "Funk-Wasserzähler kalt Minomess micro B.One", "geraet", 49.0, 7.5, 29.0, 2.0, 6, 1),
    ("WZW", "Funk-Wasserzähler warm Minomess micro B.One", "geraet", 52.0, 8.0, 29.0, 2.0, 5, 1),
    ("RWM", "Funk-Rauchwarnmelder Minoprotect 4 radio", "geraet", 45.0, 6.5, 18.0, 4.5, None, 1),
    ("GW", "Minol Connect Gateway (LoRaWAN)", "geraet", 290.0, 39.0, 80.0, 12.0, None, 0),
    ("FF", "Fernfühler für Heizkostenverteiler", "zubehoer", 18.0, 2.0, 10.0, 0.0, None, 0),
    ("FT", "Folgetermin wegen Nichtantreffen", "leistung", 35.0, 0, 0, 0, None, 0),
    ("RB", "Rückbau und Entsorgung Altgerät", "leistung", 4.0, 0, 0, 0, None, 0),
]
CUSTOMERS = [
    ("K-1001", "Hausverwaltung Beispiel GmbH", "Verwaltung", 1, 720, "Überweisung", 1, "verwaltung@beispiel.test"),
    ("K-1002", "Wohnbau Muster eG", "Wohnungsunternehmen", 0, 610, "Lastschrift", 1, "einkauf@wohnbau-muster.test"),
    ("K-1003", "Immobilien Muster AG", "Gewerbe", 1, 540, "Überweisung", 1, "facility@muster-ag.test"),
    ("K-1004", "WEG Lindenhof", "WEG", 1, 700, "Lastschrift", 0, "beirat@lindenhof.test"),
    ("K-1005", "Privatvermieter Test", "Privat", 0, 380, "Überweisung", 0, "vermieter@test.test"),
]
PROPERTIES = [
    # id, Kunde, Straße, PLZ, Ort, Art, Einheiten, Heizung, Funkabdeckung, Gateway vorhanden, Kontakt, Zugang, Heizkörper bekannt
    ("O-1001", "K-1001", "Musterweg 12", "73728", "Esslingen", "MFH", 14, "Heizkörper", 0, 0, "Hausmeister Herr Test", "Hausmeister ab 8:30", 1),
    ("O-1002", "K-1002", "Mainufer 21", "60311", "Frankfurt", "Neubau MFH", 22, "Fußbodenheizung", 1, 0, "Bauleitung", "Schlüsseltresor", 1),
    ("O-1003", "K-1003", "Am Anger 4", "70173", "Stuttgart", "Gewerbe und Wohnen", 10, "Heizkörper", 1, 1, "Empfang", "Anmeldung am Empfang", 1),
    ("O-1004", "K-1004", "Lindenhof 3", "71034", "Böblingen", "MFH", 6, "Heizkörper", 1, 1, "Beirat", "", 1),
    ("O-1005", "K-1005", "Gartenstraße 8", "71065", "Sindelfingen", "MFH", 4, "Heizkörper", 1, 0, "Eigentümer", "", 0),
]


def seed(con):
    con.executemany("INSERT INTO catalog VALUES(?,?,?,?,?,?,?,?,?)", CATALOG)
    con.executemany("INSERT INTO warehouses VALUES(?,?,?)", [
        ("WH-SUED", "Lager Süd (Leinfelden)", "70"), ("WH-MITTE", "Lager Mitte (Frankfurt)", "60"),
        ("WH-WEST", "Lager West (Köln)", "50")])
    stock = {"WH-SUED": {"HKV": 600, "WMZ": 30, "WZK": 120, "WZW": 120, "RWM": 12, "GW": 6, "FF": 40},
             "WH-MITTE": {"HKV": 400, "WMZ": 80, "WZK": 150, "WZW": 150, "RWM": 400, "GW": 12, "FF": 40},
             "WH-WEST": {"HKV": 300, "WMZ": 40, "WZK": 90, "WZW": 90, "RWM": 200, "GW": 8, "FF": 20}}
    con.executemany("INSERT INTO stock VALUES(?,?,?)", [(w, m, q) for w, ms in stock.items() for m, q in ms.items()])
    con.executemany("INSERT INTO partners VALUES(?,?,?,?,?,?,?,?)", [
        ("P-01", "Haustechnik Beispiel GmbH", "70,71,73", 12, 0.97, 1, 0, 11),
        ("P-02", "Elektro Muster KG", "70,72", 8, 0.88, 0, 1, 7),
        ("P-03", "Messtechnik Service Süd", "71,73,74,75", 15, 0.93, 1, 1, 3),
        ("P-04", "Rhein-Main Montage GmbH", "60,61,63,65", 10, 0.95, 1, 1, 2),
        ("P-05", "Westmontage Beispiel", "50,51,53", 9, 0.91, 0, 1, 3)])
    con.executemany("INSERT INTO technicians VALUES(?,?,?)", [
        ("T-11", "P-01", "Jonas Beispiel"), ("T-12", "P-01", "Mara Muster"), ("T-21", "P-02", "Kai Test"),
        ("T-31", "P-03", "Lena Probe"), ("T-41", "P-04", "Ömer Demo"), ("T-51", "P-05", "Sven Muster")])
    con.executemany("INSERT INTO customers VALUES(?,?,?,?,?,?,?,?)", CUSTOMERS)
    con.executemany("INSERT INTO properties VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)", PROPERTIES)
    # Gerätestamm Lindenhof: Wasserzähler mit ablaufender Eichfrist (Auslöser für Business Case 4)
    base = []
    for i in range(1, 7):
        base.append((f"WZK-ALT-{4000 + i}", "O-1004", f"W{i:02d}", "WZK", "2020-11-15", "2026-12-31", "Wartungsvertrag"))
        base.append((f"WZW-ALT-{5000 + i}", "O-1004", f"W{i:02d}", "WZW", "2021-11-15", "2026-12-31", "Wartungsvertrag"))
    con.executemany("INSERT INTO installed_base VALUES(?,?,?,?,?,?,?)", base)
    con.executemany("INSERT INTO tickets VALUES(?,?,?,?,?,?,?)", [
        ("TK-77412", "Hausverwaltung Beispiel GmbH", "Wann kommt die Funkumrüstung?",
         "Die Frist läuft am 31.12. ab. Bitte Termin für den Musterweg 12 bestätigen.", "offen", None, now()),
        ("TK-77420", "WEG Lindenhof", "Termin Zählertausch verschieben", "Mieter Whg. 2 ist am Termin verreist.", "offen", None, now())])
    seed_leads(con)


def seed_leads(con):
    """Vier Anfragen, je eine pro Business Case."""
    from .cases import CASES
    for cid, c in CASES.items():
        if c.get("seed_lead"):
            con.execute("INSERT INTO leads VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                        (c["seed_lead"], cid, c["customer"], c["property"], json.dumps(c["items"]), c["billing"],
                         int(c["maintenance"]), c["source"], "neu", now(), c["title"]))
