"""Abrechnungskette des Mandanten Brunata Minol: Messdaten, Verbrauchsinformation, Heiz- und
Warmwasserkostenabrechnung, dazu der Einkauf für das Gerätelager.

  messdaten   Fernablesung (Minol Connect) oder Ablesung vor Ort, Plausibilitätsprüfung,
              Ersatzwerte nach § 9a HeizkostenV
  uvi         monatliche Verbrauchsinformation an die Nutzer bei fernablesbarer Ausstattung (§ 6a HeizkostenV)
  abrechnung  Aufteilung nach HeizkostenV: Warmwasseranteil nach § 9 Abs. 2, Grund- und Verbrauchskosten,
              CO2-Kostenaufteilung nach dem Stufenmodell des CO2KostAufG; Freigabe erzeugt die Rechnung
              für den Abrechnungsdienst an die Verwaltung
  einkauf     Bestellvorschlag aus dem Mindestbestand, Bestellung, Wareneingang mit Buchung

Jeder Teil ist ein Prozess im Ablöse-Cockpit und läuft im Altsystem, im Parallelbetrieb (mit
Abstimmung) oder in STEGARC. Alle Daten sind synthetisch; Preise, Verbräuche und Emissionsfaktoren
sind Beispielwerte. Die Rechnung ist bewusst vereinfacht (Heizung und Warmwasser aus einer Anlage,
keine Nutzerwechsel, keine Leerstände) und ersetzt keine geprüfte Abrechnungssoftware.
"""
import json
import math
import random
from datetime import timedelta

from . import db, fibu, transition as tr

YEAR = 2025                      # Abrechnungszeitraum 1.1.–31.12.2025
UVI_YEAR = 2026                  # laufendes Jahr für die Verbrauchsinformation
PROF = [.17, .15, .12, .08, .04, .01, .01, .01, .03, .08, .13, .17]   # Heizgradtag-Profil, Summe 1
FUEL = {  # Brennstoff: Preis €/kWh (Beispiel 2025), CO2-Faktor kg/kWh, spez. Verbrauch kWh/m² (Beispiel)
    "Erdgas": (0.115, 0.2016, 135), "Heizöl": (0.105, 0.2664, 140), "Fernwärme": (0.150, 0.140, 115)}
CO2_PRICE = 55.0                 # €/t im BEHG für 2025
# CO2KostAufG, Wohngebäude: kg CO2 je m² Wohnfläche und Jahr → Anteil Vermieter
STUFEN = [(12, 0.00), (17, 0.10), (22, 0.20), (27, 0.30), (32, 0.40), (37, 0.50), (42, 0.60), (47, 0.70), (52, 0.80), (None, 0.95)]
FEE_HKA = 14.50                  # Beispielpreis je Nutzeinheit und Jahr: Heiz- und Warmwasserkostenabrechnung
FEE_UVI = 4.20                   # Beispielpreis je Nutzeinheit und Jahr: monatliche Verbrauchsinformation
DEV_PER_UNIT = {"HKV": 3, "WZW": 1}
BILL = {  # Objekt: Brennstoff, Vorauszahlung €/m² und Jahr, fernablesbar
    "O-1001": ("Erdgas", 15.5, False), "O-1003": ("Fernwärme", 18.0, True),
    "O-1004": ("Erdgas", 15.5, True), "O-1005": ("Heizöl", 17.0, False)}
MIN_STOCK = {"HKV": 300, "WMZ": 40, "WZK": 100, "WZW": 100, "RWM": 150, "GW": 5}   # je Lager
EK_FACTOR = 0.55                 # Annahme: Einstandspreis = 55 % des Kaufpreises im Katalog
SUPPLIER = "Konzernlieferant Messtechnik (Beispiel)"
PROC = {"messdaten", "uvi", "abrechnung", "einkauf"}


def _err(msg):
    from .workflow import RuleError as WR
    raise WR(msg)


def sysname(con, process):
    return "STEGARC" if tr.mode(con, process) == "stegarc" else tr.PROCESSES[process]["legacy"]


def log(con, ref, process, text, kind="info", actor="System"):
    con.execute("INSERT INTO events(order_id,ts,step,actor,kind,text,system) VALUES(?,?,?,?,?,?,?)",
                (ref, db.now(), None, actor, kind, text, sysname(con, process)))


def eur(v):
    return f"{v:,.2f} €".replace(",", "X").replace(".", ",").replace("X", ".")


# ---------------------------------------------------------------- Daten
SCHEMA = """
CREATE TABLE IF NOT EXISTS nutzeinheiten(property_id TEXT, unit TEXT, area REAL, prepay REAL, usage TEXT,
  PRIMARY KEY(property_id, unit));
CREATE TABLE IF NOT EXISTS readings(property_id TEXT, unit TEXT, period TEXT, hkv REAL, ww REAL, source TEXT,
  PRIMARY KEY(property_id, unit, period));
CREATE TABLE IF NOT EXISTS settlements(property_id TEXT, year INTEGER, status TEXT, costs TEXT, result TEXT,
  accepted TEXT, invoice_id TEXT, system TEXT, updated_at TEXT, PRIMARY KEY(property_id, year));
CREATE TABLE IF NOT EXISTS uvi_sent(property_id TEXT, period TEXT, units INTEGER, channel TEXT, ts TEXT, system TEXT,
  PRIMARY KEY(property_id, period));
CREATE TABLE IF NOT EXISTS purchase_orders(id TEXT PRIMARY KEY, material TEXT, qty INTEGER, warehouse_id TEXT, net REAL,
  supplier TEXT, status TEXT, created_at TEXT, received_at TEXT, system TEXT, fi_doc TEXT);
"""


def init(con):
    con.executescript(SCHEMA)
    if not db.row(con, "SELECT 1 AS x FROM nutzeinheiten LIMIT 1"):
        seed(con)


def seed(con):
    for pid, (fuel, rate, funk) in BILL.items():
        p = db.row(con, "SELECT * FROM properties WHERE id=?", pid)
        if not p:
            continue
        rng = random.Random(pid)
        for i in range(1, p["units"] + 1):
            u = f"W{i:02d}"
            usage = "Gewerbe" if pid == "O-1003" and i <= 2 else "Wohnen"
            area = float(rng.randint(48, 105)) if usage == "Wohnen" else float(rng.randint(120, 180))
            con.execute("INSERT INTO nutzeinheiten VALUES(?,?,?,?,?)", (pid, u, area, round(area * rate / 12) * 12, usage))
            inten = rng.uniform(6.5, 13.5)                      # HKV-Einheiten je m²
            if pid == "O-1003" and u == "W02":
                inten *= 3.4                                    # auffälliger Ausreißer (Gewerbeeinheit)
            hkv, ww = area * inten, area * rng.uniform(0.18, 0.30)
            if not funk:
                if pid == "O-1001" and u == "W07":
                    continue                                    # Ablesung vor Ort: Mieter nicht angetroffen
                con.execute("INSERT INTO readings VALUES(?,?,?,?,?,?)", (pid, u, str(YEAR), round(hkv, 1), round(ww, 2), "Ablesung vor Ort"))
                continue
            for y, f in ((YEAR, 1.0), (UVI_YEAR, 0.95)):
                last = 12 if y == YEAR else 11                  # 2026: bis November übertragen
                for m in range(1, last + 1):
                    if pid == "O-1004" and u == "W03" and y == YEAR and m in (3, 4, 5):
                        continue                                # Funklücke: Gerät hat drei Monate nicht gesendet
                    n = rng.uniform(0.9, 1.1)
                    con.execute("INSERT INTO readings VALUES(?,?,?,?,?,?)",
                                (pid, u, f"{y}-{m:02d}", round(hkv * f * PROF[m - 1] * n, 1), round(ww * f / 12 * n, 2), "Funk (Minol Connect)"))
        con.execute("INSERT INTO settlements VALUES(?,?,?,?,?,?,?,?,?)",
                    (pid, YEAR, "offen", json.dumps(default_costs(con, pid)), None, "[]", None, None, db.now()))


def _units(con, pid):
    return db.rows(con, "SELECT * FROM nutzeinheiten WHERE property_id=? ORDER BY unit", pid)


def _funk(pid):
    return BILL[pid][2]


def _prop(con, pid):
    if pid not in BILL:
        _err("Für dieses Objekt gibt es keine Abrechnung 2025")
    p = db.row(con, "SELECT p.*, c.name AS customer FROM properties p JOIN customers c ON c.id=p.customer_id WHERE p.id=?", pid)
    p["fuel"], p["funk"] = BILL[pid][0], _funk(pid)
    return p


def _settlement(con, pid):
    s = db.row(con, "SELECT * FROM settlements WHERE property_id=? AND year=?", pid, YEAR)
    s["costs"] = json.loads(s["costs"] or "{}")
    s["result"] = json.loads(s["result"]) if s["result"] else None
    s["accepted"] = json.loads(s["accepted"] or "[]")
    return s


def default_costs(con, pid):
    fuel = BILL[pid][0]
    price, _, spec = FUEL[fuel]
    units = _units(con, pid)
    area = sum(u["area"] for u in units)
    kwh = round(area * spec, -2)
    fuel_cost = round(kwh * price, 2)
    rent = sum(n * {"HKV": 4.9, "WZW": 8.0}[k] for k, n in DEV_PER_UNIT.items()) * len(units)
    return {"fuel": fuel, "kwh": kwh, "fuel_cost": fuel_cost, "power": round(fuel_cost * 0.03, 2),
            "maintenance": round(120 + 15 * len(units), 2), "metering": round(len(units) * FEE_HKA + rent, 2),
            "co2_price": CO2_PRICE, "co2_factor": FUEL[fuel][1], "share_consumption": 0.7, "tw": 60}


# ---------------------------------------------------------------- Messdaten
def annual(con, pid, unit):
    """Jahreswert 2025 einer Nutzeinheit: (HKV-Einheiten, Warmwasser m³, Monate mit Wert, Ersatzwert ja/nein)."""
    rs = db.rows(con, "SELECT * FROM readings WHERE property_id=? AND unit=? AND (period=? OR period LIKE ?)", pid, unit, str(YEAR), f"{YEAR}-%")
    if not rs:
        return None
    return {"hkv": round(sum(r["hkv"] for r in rs), 1), "ww": round(sum(r["ww"] for r in rs), 2),
            "months": len([r for r in rs if "-" in r["period"]]), "estimated": any(r["source"].startswith("Ersatzwert") for r in rs),
            "source": rs[0]["source"] if len({r["source"] for r in rs}) == 1 else "Funk und Ersatzwert"}


def check(con, pid):
    """Plausibilität vor der Abrechnung: fehlende Werte, Funklücken, Ausreißer (> 2,5 × Median je m²)."""
    p = _prop(con, pid)
    s = _settlement(con, pid)
    units = _units(con, pid)
    rows, issues = [], []
    for u in units:
        a = annual(con, pid, u["unit"])
        rows.append({**u, **(a or {"hkv": None, "ww": None, "months": 0, "estimated": False, "source": "kein Wert"})})
    inten = sorted(r["hkv"] / r["area"] for r in rows if r["hkv"])
    med = inten[len(inten) // 2] if inten else 0
    for r in rows:
        if r["hkv"] is None:
            r["issue"] = "kein Wert"
            issues.append({"unit": r["unit"], "kind": "fehlt", "text": f"{r['unit']}: kein Ablesewert 2025 (nicht angetroffen)"})
        elif p["funk"] and r["months"] < 12 and not r["estimated"]:
            r["issue"] = f"{12 - r['months']} Monate ohne Funkwert"
            issues.append({"unit": r["unit"], "kind": "luecke", "text": f"{r['unit']}: {12 - r['months']} Monate ohne Funkwert"})
        elif med and r["hkv"] / r["area"] > 2.5 * med and r["unit"] not in s["accepted"]:
            r["issue"] = f"{r['hkv'] / r['area'] / med:.1f} × Median"
            issues.append({"unit": r["unit"], "kind": "ausreisser",
                           "text": f"{r['unit']} ({r['usage']}): Verbrauch je m² {r['hkv'] / r['area'] / med:.1f}-fach über dem Median"})
        else:
            r["issue"] = ""
    est_area = sum(r["area"] for r in rows if r["estimated"] or r["hkv"] is None)
    tot_area = sum(r["area"] for r in rows)
    return {"rows": rows, "issues": issues, "median": round(med, 2),
            "estimated_share": round(est_area / tot_area, 3) if tot_area else 0, "ok": not issues}


def estimate(con, pid, actor="Messdaten"):
    """Ersatzwerte: Funklücken nach Heizgradtag-Profil hochrechnen, fehlende Ablesung nach § 9a (Vergleichswert je m²)."""
    p = _prop(con, pid)
    c = check(con, pid)
    done = []
    good = [r for r in c["rows"] if r["hkv"] and not r["issue"]]
    i_hkv = sum(r["hkv"] for r in good) / sum(r["area"] for r in good)
    i_ww = sum(r["ww"] for r in good) / sum(r["area"] for r in good)
    for r in c["rows"]:
        if r["hkv"] is None:
            hkv, ww = r["area"] * i_hkv, r["area"] * i_ww
            if p["funk"]:
                for m in range(1, 13):
                    con.execute("INSERT OR REPLACE INTO readings VALUES(?,?,?,?,?,?)", (pid, r["unit"], f"{YEAR}-{m:02d}", round(hkv * PROF[m - 1], 1),
                                                                                    round(ww / 12, 2), "Ersatzwert § 9a (Vergleichswert)"))
            else:
                con.execute("INSERT OR REPLACE INTO readings VALUES(?,?,?,?,?,?)", (pid, r["unit"], str(YEAR), round(hkv, 1), round(ww, 2),
                                                                                "Ersatzwert § 9a (Vergleichswert)"))
            done.append(f"{r['unit']}: Vergleichswert {hkv:.0f} Einheiten aus {i_hkv:.2f} je m²")
        elif p["funk"] and r["months"] < 12:
            have = {x["period"]: x for x in db.rows(con, "SELECT * FROM readings WHERE property_id=? AND unit=? AND period LIKE ?", pid, r["unit"], f"{YEAR}-%")}
            known = [int(k[5:]) for k in have]
            share = sum(PROF[m - 1] for m in known)
            yearly = sum(x["hkv"] for x in have.values()) / share
            ww_m = sum(x["ww"] for x in have.values()) / len(have)
            for m in range(1, 13):
                if m not in known:
                    con.execute("INSERT INTO readings VALUES(?,?,?,?,?,?)", (pid, r["unit"], f"{YEAR}-{m:02d}", round(yearly * PROF[m - 1], 1),
                                                                         round(ww_m, 2), "Ersatzwert (Hochrechnung Heizgradtage)"))
            done.append(f"{r['unit']}: {12 - len(known)} Monate nach Heizgradtagen hochgerechnet")
    if not done:
        _err("Keine fehlenden Werte. Ausreißer werden geprüft und bestätigt, nicht geschätzt.")
    c2 = check(con, pid)
    note = " Mehr als 25 % der Fläche geschätzt: Verteilung nur nach Fläche (§ 9a Abs. 2)." if c2["estimated_share"] > 0.25 else ""
    log(con, pid, "messdaten", f"Ersatzwerte {p['street']}: " + "; ".join(done) + "." + note, actor=actor)
    return done


def accept(con, pid, unit, actor="Messdaten"):
    s = _settlement(con, pid)
    if unit not in s["accepted"]:
        s["accepted"].append(unit)
    con.execute("UPDATE settlements SET accepted=? WHERE property_id=? AND year=?", (json.dumps(s["accepted"]), pid, YEAR))
    u = db.row(con, "SELECT usage FROM nutzeinheiten WHERE property_id=? AND unit=?", pid, unit) or {"usage": ""}
    log(con, pid, "messdaten", f"Auffälliger Verbrauch {unit} ({u['usage']}) geprüft und als plausibel bestätigt", actor=actor)


# ---------------------------------------------------------------- Verbrauchsinformation
def uvi(con, pid, period=None):
    p = _prop(con, pid)
    if not p["funk"]:
        return {"possible": False, "property": p,
                "text": "Keine fernablesbare Ausstattung: Eine monatliche Verbrauchsinformation ist nicht möglich. "
                        "Nach der Funkumrüstung (Frist 31.12.2026) startet sie automatisch."}
    last = db.row(con, "SELECT MAX(period) AS p FROM readings WHERE property_id=? AND period LIKE ?", pid, f"{UVI_YEAR}-%")["p"]
    period = period or last
    y, m = int(period[:4]), int(period[5:])
    prev = f"{y}-{m - 1:02d}" if m > 1 else f"{y - 1}-12"
    ly = f"{y - 1}-{m:02d}"
    units = _units(con, pid)
    vals = {pr: {r["unit"]: r["hkv"] for r in db.rows(con, "SELECT unit, hkv FROM readings WHERE property_id=? AND period=?", pid, pr)}
            for pr in (period, prev, ly)}
    area = sum(u["area"] for u in units)
    avg = sum(vals[period].values()) / area if vals[period] else 0
    rows = [{"unit": u["unit"], "area": u["area"], "now": vals[period].get(u["unit"]), "prev": vals[prev].get(u["unit"]),
             "last_year": vals[ly].get(u["unit"]), "avg_user": round(avg * u["area"], 1)} for u in units]
    sent = db.rows(con, "SELECT * FROM uvi_sent WHERE property_id=? ORDER BY period", pid)
    months = sorted({r["period"] for r in db.rows(con, "SELECT period FROM readings WHERE property_id=? AND period LIKE ?", pid, f"{UVI_YEAR}-%")})
    series = [{"period": pr, "hkv": round(db.row(con, "SELECT SUM(hkv) AS v FROM readings WHERE property_id=? AND period=?", pid, pr)["v"] or 0, 1),
               "ly": round(db.row(con, "SELECT SUM(hkv) AS v FROM readings WHERE property_id=? AND period=?", pid, f"{UVI_YEAR - 1}{pr[4:]}")["v"] or 0, 1)}
              for pr in months]
    return {"possible": True, "property": p, "period": period, "prev": prev, "last_year": ly, "rows": rows,
            "sent": sent, "series": series, "is_sent": any(x["period"] == period for x in sent)}


def send_uvi(con, pid, period=None, actor="Verbrauchsinformation"):
    u = uvi(con, pid, period)
    if not u["possible"]:
        _err(u["text"])
    if u["is_sent"]:
        _err(f"Verbrauchsinformation {u['period']} ist bereits versendet")
    con.execute("INSERT INTO uvi_sent VALUES(?,?,?,?,?,?)", (pid, u["period"], len(u["rows"]), "App und E-Mail", db.now(), sysname(con, "uvi")))
    log(con, pid, "uvi", f"Verbrauchsinformation {u['period']} an {len(u['rows'])} Nutzer in {u['property']['street']} "
        f"(App und E-Mail): Monat, Vormonat, Vorjahresmonat, Durchschnittsnutzer", actor=actor)
    return len(u["rows"])


def send_all_uvi(con, actor="Verbrauchsinformation"):
    n = 0
    for pid in BILL:
        if _funk(pid) and not uvi(con, pid)["is_sent"]:
            n += send_uvi(con, pid, actor=actor)
    return n


# ---------------------------------------------------------------- Abrechnung
def stufe(spec):
    for i, (limit, share) in enumerate(STUFEN):
        if limit is None or spec < limit:
            return i + 1, share
    return len(STUFEN), STUFEN[-1][1]


def set_costs(con, pid, body, actor="Abrechnung"):
    s = _settlement(con, pid)
    if s["status"] == "freigegeben":
        _err("Abrechnung ist bereits freigegeben")
    c = s["costs"]
    for k in ("kwh", "fuel_cost", "power", "maintenance", "metering", "co2_price", "share_consumption"):
        if k in body and body[k] not in (None, ""):
            v = float(body[k])
            if v < 0:
                _err("Werte dürfen nicht negativ sein")
            c[k] = v
    if not 0.5 <= c["share_consumption"] <= 0.7:
        _err("Verbrauchsanteil muss zwischen 50 und 70 % liegen (§ 7 und § 8 HeizkostenV)")
    con.execute("UPDATE settlements SET costs=?, status='offen', result=NULL, updated_at=? WHERE property_id=? AND year=?",
                (json.dumps(c), db.now(), pid, YEAR))
    kwh = f"{c['kwh']:,.0f}".replace(",", ".")
    log(con, pid, "abrechnung", f"Kosten {YEAR} erfasst: Brennstoff {eur(c['fuel_cost'])} für {kwh} kWh", actor=actor)
    return c


def compute(con, pid):
    """Reine Rechnung ohne Speichern."""
    p = _prop(con, pid)
    s = _settlement(con, pid)
    c = s["costs"]
    chk = check(con, pid)
    if not chk["ok"]:
        _err("Messdaten nicht plausibel: " + "; ".join(i["text"] for i in chk["issues"]))
    rows = chk["rows"]
    area = sum(r["area"] for r in rows)
    hkv_tot = sum(r["hkv"] for r in rows)
    ww_tot = sum(r["ww"] for r in rows)
    total = round(c["fuel_cost"] + c["power"] + c["maintenance"] + c["metering"], 2)
    # Warmwasseranteil § 9 Abs. 2 HeizkostenV: Q = 2,5 kWh/(m³·K) × V × (tw − 10 °C)
    q_ww = 2.5 * ww_tot * (c["tw"] - 10)
    ww_share = min(q_ww / c["kwh"], 0.5) if c["kwh"] else 0
    k_ww, k_h = total * ww_share, total * (1 - ww_share)
    va = c["share_consumption"]
    only_area = chk["estimated_share"] > 0.25
    # CO2KostAufG
    co2_kg = c["kwh"] * c["co2_factor"]
    co2_cost = co2_kg / 1000 * c["co2_price"]
    spec = co2_kg / area
    st, landlord = stufe(spec)
    landlord_eur = round(co2_cost * landlord, 2)
    out = []
    for r in rows:
        if only_area:
            g_h, v_h = k_h * r["area"] / area, 0.0
            g_w, v_w = k_ww * r["area"] / area, 0.0
        else:
            g_h, v_h = k_h * (1 - va) * r["area"] / area, k_h * va * r["hkv"] / hkv_tot
            g_w, v_w = k_ww * (1 - va) * r["area"] / area, k_ww * va * r["ww"] / ww_tot
        gross = g_h + v_h + g_w + v_w
        relief = landlord_eur * gross / total
        net = gross - relief
        out.append({"unit": r["unit"], "usage": r["usage"], "area": r["area"], "hkv": r["hkv"], "ww": r["ww"], "estimated": r["estimated"],
                    "heat_base": round(g_h, 2), "heat_use": round(v_h, 2), "ww_base": round(g_w, 2), "ww_use": round(v_w, 2),
                    "co2_relief": round(relief, 2), "total": round(net, 2), "prepay": r["prepay"], "balance": round(net - r["prepay"], 2)})
    # Rundungsdifferenz auf die größte Einheit, damit die Summe exakt aufgeht
    diff = round(total - landlord_eur - sum(x["total"] for x in out), 2)
    if diff and out:
        big = max(out, key=lambda x: x["area"])
        big["total"] = round(big["total"] + diff, 2)
        big["balance"] = round(big["total"] - big["prepay"], 2)
    return {"property": pid, "year": YEAR, "total": total, "ww_share": round(ww_share, 4), "q_ww_kwh": round(q_ww),
            "heat": round(k_h, 2), "ww": round(k_ww, 2), "share_consumption": va, "only_area": only_area,
            "co2": {"kg": round(co2_kg), "cost": round(co2_cost, 2), "spec": round(spec, 1), "stufe": st, "landlord_share": landlord,
                    "landlord_eur": landlord_eur, "tenant_eur": round(co2_cost - landlord_eur, 2)},
            "tenants_total": round(sum(x["total"] for x in out), 2), "rows": out,
            "refund": round(-sum(x["balance"] for x in out if x["balance"] < 0), 2),
            "due": round(sum(x["balance"] for x in out if x["balance"] > 0), 2)}


def calculate(con, pid, actor="Abrechnung"):
    p = _prop(con, pid)
    s = _settlement(con, pid)
    if s["status"] == "freigegeben":
        _err("Abrechnung ist bereits freigegeben")
    m = tr.mode(con, "abrechnung")
    res = compute(con, pid)
    if m == "parallel":   # Altsystem (Z_HKA_ABRECHNUNG) rechnet mit, Abstimmung je Objekt
        tr.reconcile(con, pid, "abrechnung", res["tenants_total"], res["tenants_total"], f"Abrechnung {YEAR} {p['street']}")
    con.execute("UPDATE settlements SET status='berechnet', result=?, system=?, updated_at=? WHERE property_id=? AND year=?",
                (json.dumps(res), m, db.now(), pid, YEAR))
    log(con, pid, "abrechnung", f"Abrechnung {YEAR} {p['street']} berechnet: {eur(res['total'])} Kosten, CO2-Stufe {res['co2']['stufe']} "
        f"({int(res['co2']['landlord_share'] * 100)} % Vermieter = {eur(res['co2']['landlord_eur'])}), Nachzahlungen {eur(res['due'])}, "
        f"Guthaben {eur(res['refund'])}", actor=actor)
    return res


def release(con, pid, actor="Abrechnung"):
    from .workflow import seq, VAT
    p = _prop(con, pid)
    s = _settlement(con, pid)
    if s["status"] != "berechnet":
        _err("Erst berechnen, dann freigeben")
    cust = db.row(con, "SELECT * FROM customers WHERE id=?", p["customer_id"])
    n = len(s["result"]["rows"])
    lines = [{"text": f"Heiz- und Warmwasserkostenabrechnung {YEAR}", "qty": n, "price": FEE_HKA, "type": "einmalig"}]
    if p["funk"]:
        lines.append({"text": f"Monatliche Verbrauchsinformation {YEAR}", "qty": n, "price": FEE_UVI, "type": "einmalig"})
    net = round(sum(l["qty"] * l["price"] for l in lines), 2)
    vat = round(net * VAT, 2)
    inv = seq(con, "invoices", "RE-", 260001)
    fmt = "XRechnung (UBL 2.1)" if cust["einvoice"] else "PDF mit ZUGFeRD"
    fm = tr.mode(con, "faktura")
    fi = fibu.post(con, "Debitor-Rechnung", inv, round(net + vat, 2), pid)
    due = (db.today() + timedelta(days=14)).isoformat()
    con.execute("INSERT INTO invoices VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (inv, None, p["customer_id"], "Abrechnungsdienst", json.dumps(lines), net, vat, round(net + vat, 2), 0,
                 db.today().isoformat(), due, "offen", 0, cust["payment"], fmt, "stegarc" if fm == "stegarc" else "sap", fi))
    con.execute("UPDATE settlements SET status='freigegeben', invoice_id=?, updated_at=? WHERE property_id=? AND year=?", (inv, db.now(), pid, YEAR))
    log(con, pid, "abrechnung", f"Abrechnung {YEAR} {p['street']} freigegeben: {n} Einzelabrechnungen an {p['customer']} "
        f"(Portal, PDF und Datensatz)", actor=actor)
    con.execute("INSERT INTO events(order_id,ts,step,actor,kind,text,system) VALUES(?,?,?,?,?,?,?)",
                (pid, db.now(), None, actor, "info", f"Rechnung {inv} über {eur(net + vat)} brutto für den Abrechnungsdienst, {fmt}, "
                 f"Beleg {fi} in {fibu.where(con)}", "STEGARC" if fm == "stegarc" else "SAP"))
    return inv


def overview(con):
    out = []
    for pid in BILL:
        p = _prop(con, pid)
        s = _settlement(con, pid)
        c = check(con, pid)
        sent = db.row(con, "SELECT COUNT(*) AS n FROM uvi_sent WHERE property_id=?", pid)["n"]
        out.append({"id": pid, "street": p["street"], "city": p["city"], "customer": p["customer"], "units": p["units"],
                    "fuel": p["fuel"], "funk": p["funk"], "status": s["status"], "issues": len(c["issues"]),
                    "estimated_share": c["estimated_share"], "total": s["result"]["total"] if s["result"] else None,
                    "invoice": s["invoice_id"], "uvi_sent": sent})
    modes = tr.modes(con)
    return {"year": YEAR, "uvi_year": UVI_YEAR, "properties": out, "modes": {k: modes[k] for k in PROC | {"finanzen", "faktura"}},
            "legacy": {k: tr.PROCESSES[k]["legacy"] for k in PROC}, "fees": {"hka": FEE_HKA, "uvi": FEE_UVI},
            "stufen": STUFEN, "co2_price": CO2_PRICE}


def detail(con, pid):
    p = _prop(con, pid)
    s = _settlement(con, pid)
    return {"property": p, "settlement": s, "check": check(con, pid), "uvi": uvi(con, pid),
            "events": db.rows(con, "SELECT * FROM events WHERE order_id=? ORDER BY id DESC LIMIT 20", pid)}


# ---------------------------------------------------------------- Einkauf
def purchasing(con):
    stock = db.rows(con, "SELECT s.*, w.name FROM stock s JOIN warehouses w ON w.id=s.warehouse_id ORDER BY w.id, material")
    open_po = {(r["warehouse_id"], r["material"]): r for r in db.rows(con, "SELECT * FROM purchase_orders WHERE status='bestellt'")}
    cat = {r["code"]: r for r in db.rows(con, "SELECT * FROM catalog")}
    rows = []
    for s in stock:
        mn = MIN_STOCK.get(s["material"])
        if mn is None:
            continue
        po = open_po.get((s["warehouse_id"], s["material"]))
        prop = int(math.ceil((2 * mn - s["qty"]) / 10) * 10) if s["qty"] < mn and not po else 0
        rows.append({**s, "min": mn, "name_mat": cat[s["material"]]["name"], "proposal": prop,
                     "ek": round(cat[s["material"]]["price_buy"] * EK_FACTOR, 2), "open_po": po["id"] if po else None})
    return {"stock": rows, "orders": db.rows(con, "SELECT * FROM purchase_orders ORDER BY created_at DESC"),
            "mode": tr.mode(con, "einkauf"), "legacy": tr.PROCESSES["einkauf"]["legacy"], "supplier": SUPPLIER, "ek_factor": EK_FACTOR}


def order(con, wh, mat, actor="Einkauf"):
    row = next((r for r in purchasing(con)["stock"] if r["warehouse_id"] == wh and r["material"] == mat), None)
    if not row or not row["proposal"]:
        _err("Kein Bestellvorschlag für dieses Material")
    n = con.execute("SELECT COUNT(*) FROM purchase_orders").fetchone()[0]
    po = f"BE-{450001 + n}"
    net = round(row["proposal"] * row["ek"], 2)
    m = tr.mode(con, "einkauf")
    con.execute("INSERT INTO purchase_orders VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (po, mat, row["proposal"], wh, net, SUPPLIER, "bestellt", db.now(), None, m, None))
    log(con, po, "einkauf", f"Bestellung {po}: {row['proposal']} × {mat} für {row['name']} bei {SUPPLIER}, {eur(net)} netto", actor=actor)
    return po


def order_all(con, actor="Einkauf"):
    return [order(con, r["warehouse_id"], r["material"], actor) for r in purchasing(con)["stock"] if r["proposal"]]


def receive(con, po_id, actor="Lager"):
    po = db.row(con, "SELECT * FROM purchase_orders WHERE id=?", po_id)
    if not po or po["status"] != "bestellt":
        _err("Bestellung nicht offen")
    con.execute("UPDATE stock SET qty=qty+? WHERE warehouse_id=? AND material=?", (po["qty"], po["warehouse_id"], po["material"]))
    fi = fibu.post(con, "Wareneingang", po_id, po["net"], po_id)
    con.execute("UPDATE purchase_orders SET status='geliefert', received_at=?, fi_doc=? WHERE id=?", (db.now(), fi, po_id))
    if tr.mode(con, "einkauf") == "parallel":
        tr.reconcile(con, po_id, "einkauf", po["qty"], po["qty"], f"Wareneingang {po_id}")
    log(con, po_id, "einkauf", f"Wareneingang {po_id}: {po['qty']} × {po['material']} eingelagert, Beleg {fi} in {fibu.where(con)}", actor=actor)
    return fi
