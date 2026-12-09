"""SQLite-Datenhaltung der Minol-Montageplattform.

Eine Datei, keine ORM-Abhängigkeit. Die SAP-Mock-Tabellen (sap_*) liegen in
derselben Datenbank, damit der Prototyp ohne SAP-System läuft.
"""
import json
import os
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime

DB_PATH = os.environ.get("MINOL_DB", os.path.join(os.path.dirname(__file__), "..", "data", "minol.db"))
_lock = threading.RLock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS warehouses(id TEXT PRIMARY KEY, name TEXT, plz_prefix TEXT);
CREATE TABLE IF NOT EXISTS stock(warehouse_id TEXT, material TEXT, qty INTEGER, PRIMARY KEY(warehouse_id, material));
CREATE TABLE IF NOT EXISTS partners(id TEXT PRIMARY KEY, name TEXT, regions TEXT, capacity_week INTEGER,
  quality REAL, commercial INTEGER, open_jobs INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS technicians(id TEXT PRIMARY KEY, partner_id TEXT, name TEXT);
CREATE TABLE IF NOT EXISTS properties(id TEXT PRIMARY KEY, street TEXT, plz TEXT, city TEXT, kind TEXT,
  units INTEGER, contact TEXT, access_note TEXT);
CREATE TABLE IF NOT EXISTS quotes(id TEXT PRIMARY KEY, property_id TEXT, customer TEXT, items TEXT,
  status TEXT, created_at TEXT, service TEXT);
CREATE TABLE IF NOT EXISTS orders(id TEXT PRIMARY KEY, quote_id TEXT, property_id TEXT, customer TEXT,
  items TEXT, step INTEGER, status TEXT, sap_sales_order TEXT, sap_service_order TEXT,
  warehouse_id TEXT, transfer_from TEXT, partner_id TEXT, technician_id TEXT, appointment TEXT,
  appointment_confirmed INTEGER DEFAULT 0, signature TEXT, blocked_reason TEXT,
  created_at TEXT, updated_at TEXT, done_at TEXT, service TEXT,
  systems TEXT, st_sales_order TEXT, st_service_order TEXT);
CREATE TABLE IF NOT EXISTS devices(id INTEGER PRIMARY KEY AUTOINCREMENT, order_id TEXT, kind TEXT,
  serial TEXT, unit TEXT, scanned_at TEXT, UNIQUE(order_id, serial));
CREATE TABLE IF NOT EXISTS photos(id INTEGER PRIMARY KEY AUTOINCREMENT, order_id TEXT, unit TEXT,
  name TEXT, data TEXT, taken_at TEXT);
CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY AUTOINCREMENT, order_id TEXT, ts TEXT,
  step INTEGER, actor TEXT, kind TEXT, text TEXT, system TEXT);
CREATE TABLE IF NOT EXISTS tickets(id TEXT PRIMARY KEY, customer TEXT, subject TEXT, body TEXT,
  status TEXT, order_id TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS sync_log(client_id TEXT PRIMARY KEY, ts TEXT, result TEXT);
CREATE TABLE IF NOT EXISTS sap_sales_orders(id TEXT PRIMARY KEY, customer TEXT, items TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS sap_service_orders(id TEXT PRIMARY KEY, sales_order TEXT, status TEXT,
  created_at TEXT, confirmed_at TEXT);
CREATE TABLE IF NOT EXISTS sap_confirmations(id INTEGER PRIMARY KEY AUTOINCREMENT, service_order TEXT,
  payload TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS sap_billing(id TEXT PRIMARY KEY, order_id TEXT, sales_order TEXT, devices INTEGER, created_at TEXT);
CREATE TABLE IF NOT EXISTS sap_stock_transfers(id INTEGER PRIMARY KEY AUTOINCREMENT, material TEXT, qty INTEGER,
  from_wh TEXT, to_wh TEXT, created_at TEXT);
"""


def now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def connect() -> sqlite3.Connection:
    os.makedirs(os.path.dirname(os.path.abspath(DB_PATH)), exist_ok=True)
    con = sqlite3.connect(DB_PATH, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    return con


@contextmanager
def tx():
    """Serialisierte Transaktion: reicht für einen Prototyp mit wenigen Nutzern."""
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


def init(reset: bool = False):
    if reset and os.path.exists(DB_PATH):
        os.remove(DB_PATH)
    with tx() as con:
        con.executescript(SCHEMA)
        if not row(con, "SELECT 1 AS x FROM warehouses LIMIT 1"):
            seed(con)
        from . import transition
        transition.init(con)


def seed(con):
    """Synthetische Stammdaten. Keine echten Minol-Daten."""
    con.executemany("INSERT INTO warehouses VALUES(?,?,?)", [
        ("WH-SUED", "Lager Süd (Leinfelden)", "70"),
        ("WH-MITTE", "Lager Mitte (Frankfurt)", "60"),
        ("WH-WEST", "Lager West (Köln)", "50"),
    ])
    stock = {
        "WH-SUED": {"HKV": 400, "RWM": 4, "WZ": 120, "WMZ": 30, "GW": 12},
        "WH-MITTE": {"HKV": 250, "RWM": 300, "WZ": 80, "WMZ": 60, "GW": 20},
        "WH-WEST": {"HKV": 180, "RWM": 150, "WZ": 40, "WMZ": 25, "GW": 8},
    }
    con.executemany("INSERT INTO stock VALUES(?,?,?)",
                    [(w, m, q) for w, ms in stock.items() for m, q in ms.items()])
    con.executemany("INSERT INTO partners VALUES(?,?,?,?,?,?,?)", [
        ("P-01", "Haustechnik Beispiel GmbH", "70,71,73", 12, 0.97, 1, 11),
        ("P-02", "Elektro Muster KG", "70,72", 8, 0.88, 0, 7),
        ("P-03", "Messtechnik Service Süd", "71,73,74,75", 15, 0.93, 1, 3),
        ("P-04", "Rhein-Main Montage GmbH", "60,61,63,65", 10, 0.95, 1, 2),
        ("P-05", "Westmontage Beispiel", "50,51,53", 9, 0.91, 0, 3),
    ])
    con.executemany("INSERT INTO technicians VALUES(?,?,?)", [
        ("T-11", "P-01", "Jonas Beispiel"), ("T-12", "P-01", "Mara Muster"),
        ("T-21", "P-02", "Kai Test"), ("T-31", "P-03", "Lena Probe"),
        ("T-41", "P-04", "Ömer Demo"), ("T-51", "P-05", "Sven Muster"),
    ])
    con.executemany("INSERT INTO properties VALUES(?,?,?,?,?,?,?,?)", [
        ("O-1001", "Musterweg 12", "73728", "Esslingen", "MFH", 14, "Hausverwaltung Beispiel", "Hausmeister ab 8:30"),
        ("O-1002", "Am Anger 4", "70173", "Stuttgart", "Gewerbe", 2, "Immobilien Muster AG", "Anmeldung Empfang"),
        ("O-1003", "Lindenhof 3", "71034", "Böblingen", "MFH", 6, "WEG Lindenhof", ""),
        ("O-1004", "Mainufer 21", "60311", "Frankfurt", "MFH", 22, "Wohnbau Muster eG", "Schlüsseltresor"),
    ])
    con.executemany("INSERT INTO tickets VALUES(?,?,?,?,?,?,?)", [
        ("TK-77412", "Hausverwaltung Beispiel", "Abrechnung auffällig hoch",
         "Mieterin Whg. 4 meldet Verbrauch +38 % zum Vorjahr. Bitte prüfen.", "offen", None, now()),
        ("TK-77420", "WEG Lindenhof", "Termin Rauchwarnmelder verschieben",
         "Mieter Whg. 2 ist am Termin verreist.", "offen", None, now()),
    ])
    # Ein Angebot im Portal, das noch nicht angenommen ist
    con.execute("INSERT INTO quotes VALUES(?,?,?,?,?,?,?)",
                ("ANG-2207", "O-1001", "Hausverwaltung Beispiel",
                 json.dumps([{"material": "HKV", "qty": 14}, {"material": "RWM", "qty": 9}]), "offen", now(),
                 "Umrüstung auf Funk"))
    con.execute("INSERT INTO quotes VALUES(?,?,?,?,?,?,?)",
                ("ANG-2211", "O-1004", "Wohnbau Muster eG",
                 json.dumps([{"material": "RWM", "qty": 22}, {"material": "WZ", "qty": 22}, {"material": "GW", "qty": 1}]),
                 "offen", now(), "B.One Rauchwarnmelderservice"))
