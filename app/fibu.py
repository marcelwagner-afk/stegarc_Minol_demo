"""Finanzbuchhaltung: SAP FI oder STEGARC-Hauptbuch, je nach Modus des Prozesses „finanzen“.

  sap       Beleg geht über den SAP-Adapter an SAP FI (heutiger Stand)
  parallel  SAP FI bucht weiter, das STEGARC-Hauptbuch bucht mit; jeder Beleg wird abgestimmt
  stegarc   doppelte Buchung im STEGARC-Hauptbuch, SAP erhält nichts mehr (Vollablösung)

Kontenrahmen: Auszug aus SKR04. Die Kontenfindung ist bewusst schmal und muss mit Minols
Kontenplan abgeglichen werden.
"""
from . import db, transition as tr
from .sap import adapter

VAT = 0.19
ACCOUNTS = {
    "1140": "Waren (Messgeräte)",
    "1200": "Forderungen aus Lieferungen und Leistungen",
    "1406": "Abziehbare Vorsteuer 19 %",
    "1800": "Bank",
    "3300": "Verbindlichkeiten aus Lieferungen und Leistungen",
    "3806": "Umsatzsteuer 19 %",
    "4400": "Erlöse 19 % USt",
    "5900": "Fremdleistungen (Servicepartner)",
    "9000": "Saldenvorträge (Übernahme aus SAP FI)",
}


def init(con):
    con.executescript("""
    CREATE TABLE IF NOT EXISTS gl(id INTEGER PRIMARY KEY AUTOINCREMENT, doc TEXT, ts TEXT, kind TEXT, ref TEXT,
      account TEXT, debit REAL, credit REAL);
    """)


def where(con):
    return "STEGARC-Hauptbuch" if tr.mode(con, "finanzen") == "stegarc" else "SAP FI"


def system(con):
    return "STEGARC" if tr.mode(con, "finanzen") == "stegarc" else "SAP"


def lines(kind, amount):
    """Buchungszeilen (Konto, Soll, Haben). Debitor-Rechnung: brutto; Gutschrift und Wareneingang: netto."""
    a = round(abs(float(amount)), 2)
    if kind == "Debitor-Rechnung":
        net = round(a / (1 + VAT), 2)
        return [("1200", a, 0.0), ("4400", 0.0, net), ("3806", 0.0, round(a - net, 2))]
    if kind == "Zahlungseingang":
        return [("1800", a, 0.0), ("1200", 0.0, a)]
    if kind == "Rücklastschrift":
        return [("1200", a, 0.0), ("1800", 0.0, a)]
    if kind in ("Kreditor-Gutschrift", "Wareneingang"):
        vat = round(a * VAT, 2)
        return [("5900" if kind == "Kreditor-Gutschrift" else "1140", a, 0.0), ("1406", vat, 0.0), ("3300", 0.0, round(a + vat, 2))]
    return [("1200", a, 0.0), ("4400", 0.0, a)]


def _gl(con, kind, ref, amount):
    n = con.execute("SELECT COUNT(DISTINCT doc) FROM gl").fetchone()[0]
    doc = f"ST-{50001 + n}"
    ts = db.now()
    con.executemany("INSERT INTO gl(doc,ts,kind,ref,account,debit,credit) VALUES(?,?,?,?,?,?,?)",
                    [(doc, ts, kind, ref, acc, d, c) for acc, d, c in lines(kind, amount)])
    return doc


def post(con, kind, ref, amount, oid=None):
    """Bucht im führenden System und gibt die Belegnummer zurück."""
    m = tr.mode(con, "finanzen")
    doc = None
    if m in ("sap", "parallel"):
        doc = adapter().post_fi(con, kind, ref, amount)
    if m in ("stegarc", "parallel"):
        st = _gl(con, kind, ref, amount)
        if m == "parallel":
            tr.reconcile(con, oid or ref, "finanzen", round(float(amount), 2), round(float(amount), 2), f"{kind} {ref}")
        else:
            doc = st
    return doc


def migrate(con, actor="Datenübernahme"):
    """Umstieg auf das STEGARC-Hauptbuch: offene Posten aus SAP FI als Saldenvortrag übernehmen."""
    ts, n, total = db.now(), 0, 0.0
    for inv in db.rows(con, "SELECT * FROM invoices WHERE status!='bezahlt' AND (fi_doc IS NULL OR fi_doc NOT LIKE 'ST-%')"):
        rest = round(inv["gross"] - inv["paid"], 2)
        if rest <= 0 or db.row(con, "SELECT 1 AS x FROM gl WHERE kind='Saldenübernahme' AND ref=?", inv["id"]):
            continue
        k = con.execute("SELECT COUNT(DISTINCT doc) FROM gl").fetchone()[0]
        doc = f"ST-{50001 + k}"
        con.executemany("INSERT INTO gl(doc,ts,kind,ref,account,debit,credit) VALUES(?,?,?,?,?,?,?)",
                        [(doc, ts, "Saldenübernahme", inv["id"], "1200", rest, 0.0), (doc, ts, "Saldenübernahme", inv["id"], "9000", 0.0, rest)])
        n, total = n + 1, total + rest
    if n:
        con.execute("INSERT INTO events(order_id,ts,step,actor,kind,text,system) VALUES(?,?,?,?,?,?,?)",
                    (None, ts, None, actor, "info", f"{n} offene Posten über {total:,.2f} € aus SAP FI als Saldenvortrag ins STEGARC-Hauptbuch übernommen"
                     .replace(",", "X").replace(".", ",").replace("X", "."), "STEGARC"))
    return n


def journal(con, limit=80):
    rows = db.rows(con, "SELECT * FROM gl ORDER BY id DESC LIMIT ?", limit)
    for r in rows:
        r["account_name"] = ACCOUNTS.get(r["account"], r["account"])
    return rows


def trial_balance(con):
    out = []
    for r in db.rows(con, "SELECT account, ROUND(SUM(debit),2) AS debit, ROUND(SUM(credit),2) AS credit FROM gl GROUP BY account ORDER BY account"):
        r["name"] = ACCOUNTS.get(r["account"], r["account"])
        r["saldo"] = round(r["debit"] - r["credit"], 2)
        out.append(r)
    tot = {"debit": round(sum(r["debit"] for r in out), 2), "credit": round(sum(r["credit"] for r in out), 2)}
    return {"accounts": out, "total": tot, "balanced": abs(tot["debit"] - tot["credit"]) < 0.005,
            "docs": con.execute("SELECT COUNT(DISTINCT doc) FROM gl").fetchone()[0], "where": where(con)}
