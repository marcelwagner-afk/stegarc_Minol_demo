"""Montageprozess in neun Schritten.

Jede Funktion ist eine fachliche Aktion. Regeln, die heute in Z-Programmen oder
in Köpfen stecken (Materialprüfung, Partnerwahl), liegen hier lesbar und testbar.
"""
import json
import secrets
from datetime import datetime, timedelta

from . import db, transition as tr
from .sap import adapter, SAPError

# (Schritt, Bezeichnung, Prozess im Ablöse-Cockpit oder feste Stelle)
STEPS = [
    (1, "Anfrage und Angebot", "portal"),
    (2, "Kundenauftrag", "kundenauftrag"),
    (3, "Montageauftrag", "serviceauftrag"),
    (4, "Material und Geräte", "material"),
    (5, "Servicepartner wählen", "partnerwahl"),
    (6, "Annahme und Termin", "termin"),
    (7, "Montage vor Ort", "app"),
    (8, "Digitale Rückmeldung", "app"),
    (9, "Rückmeldung und Faktura", "rueckmeldung"),
]
SAP, ST = "SAP", "STEGARC"
STEP_NAME = {n: t for n, t, _ in STEPS}
MATERIAL = {"HKV": "Funk-Heizkostenverteiler minometer M8 radio", "WMZ": "Funk-Wärmezähler minocal C5",
            "WZ": "Funk-Wasserzähler", "RWM": "Funk-Rauchwarnmelder minoprotect 4 radio",
            "GW": "Minol Connect Gateway"}
SHORT = {"HKV": "Heizkostenverteiler", "WMZ": "Wärmezähler", "WZ": "Wasserzähler", "RWM": "Rauchwarnmelder", "GW": "Gateway"}
SERVICES = ["Umrüstung auf Funk", "Erstausstattung Neubau", "B.One Rauchwarnmelderservice", "Geräte-Wartungsservice",
            "Geräte-Mietservice"]


class RuleError(Exception):
    """Fachliche Regel verletzt: wird dem Anwender als Hinweis gezeigt."""


def log(con, order_id, step, actor, text, kind="info", system="STEGARC"):
    con.execute("INSERT INTO events(order_id,ts,step,actor,kind,text,system) VALUES(?,?,?,?,?,?,?)",
                (order_id, db.now(), step, actor, kind, text, system))


def get_order(con, oid):
    o = db.row(con, "SELECT * FROM orders WHERE id=?", oid)
    if not o:
        raise RuleError(f"Auftrag {oid} nicht gefunden")
    o["items"] = json.loads(o["items"])
    return o


def set_step(con, oid, step, status, **fields):
    sets = ", ".join(f"{k}=?" for k in fields)
    sql = f"UPDATE orders SET step=?, status=?, updated_at=?{', ' + sets if sets else ''} WHERE id=?"
    con.execute(sql, (step, status, db.now(), *fields.values(), oid))


# ---------- Schritt 1: Anfrage im Portal ----------
def create_quote(con, customer, property_data, items, actor="Portal", service="Umrüstung auf Funk"):
    missing = [k for k in ("street", "plz", "city", "kind", "units") if not property_data.get(k)]
    if missing:
        raise RuleError("Objektangaben unvollständig: " + ", ".join(missing))
    if not items or any(i.get("material") not in MATERIAL or int(i.get("qty", 0)) <= 0 for i in items):
        raise RuleError("Positionen unvollständig: mindestens ein Gerät mit Menge > 0")
    if service not in SERVICES:
        raise RuleError("Leistung unbekannt")
    pid = "O-" + str(1000 + con.execute("SELECT COUNT(*) FROM properties").fetchone()[0] + 1)
    con.execute("INSERT INTO properties VALUES(?,?,?,?,?,?,?,?)",
                (pid, property_data["street"], property_data["plz"], property_data["city"], property_data["kind"],
                 int(property_data["units"]), customer, property_data.get("access_note", "")))
    qid = f"ANG-{2200 + con.execute('SELECT COUNT(*) FROM quotes').fetchone()[0] + 1}"
    con.execute("INSERT INTO quotes VALUES(?,?,?,?,?,?,?)", (qid, pid, customer, json.dumps(items), "offen", db.now(), service))
    return qid


# ---------- Schritte 2-4: Annahme löst SAP-Buchungen und Materialprüfung aus ----------
def accept_quote(con, qid, actor="Innendienst"):
    q = db.row(con, "SELECT * FROM quotes WHERE id=?", qid)
    if not q:
        raise RuleError("Angebot nicht gefunden")
    if q["status"] != "offen":
        raise RuleError(f"Angebot ist bereits {q['status']}")
    items = json.loads(q["items"])
    oid = f"MO-{48200 + con.execute('SELECT COUNT(*) FROM orders').fetchone()[0] + 13}"
    con.execute("""INSERT INTO orders(id,quote_id,property_id,customer,items,step,status,created_at,updated_at,service)
                   VALUES(?,?,?,?,?,?,?,?,?,?)""", (oid, qid, q["property_id"], q["customer"], json.dumps(items),
                                                 1, "neu", db.now(), db.now(), q["service"]))
    con.execute("UPDATE quotes SET status='angenommen' WHERE id=?", (qid,))
    log(con, oid, 1, actor, f"Angebot {qid} angenommen", system="Portal")
    tr.record(con, oid, 1, "portal")
    try:
        create_sales_doc(con, oid, q["customer"], items)
        create_service_doc(con, oid)
    except SAPError as e:
        set_step(con, oid, 2, "Fehler SAP", blocked_reason=str(e))
        log(con, oid, 2, "System", f"SAP-Fehler: {e}", kind="error", system=SAP)
        return oid
    check_material(con, oid)
    return oid


def _seq(con, prefix):
    n = con.execute("SELECT COUNT(*) FROM events WHERE text LIKE ?", (f"%{prefix}-%angelegt%",)).fetchone()[0]
    return f"{prefix}-{30001 + n}"


def create_sales_doc(con, oid, customer, items):
    """Schritt 2 nach System of Record: SAP, STEGARC oder beide mit Abstimmung."""
    m = tr.mode(con, "kundenauftrag")
    so = st = None
    if m in ("sap", "parallel"):
        so = adapter().create_sales_order(con, customer, items)
        log(con, oid, 2, "System", f"Kundenauftrag {so} in SAP angelegt", system=SAP)
    if m in ("stegarc", "parallel"):
        st = _seq(con, "KA")
        log(con, oid, 2, "System", f"Kundenauftrag {st} in STEGARC angelegt", system=ST)
    if m == "parallel":
        d = tr.reconcile(con, oid, "kundenauftrag", items, items, f"{so} ↔ {st}")
        log(con, oid, 2, "Abstimmung", f"Positionen SAP und STEGARC verglichen: Differenz {d}", system=ST)
    set_step(con, oid, 2, "Kundenauftrag angelegt", sap_sales_order=so, st_sales_order=st)
    tr.record(con, oid, 2, m)


def create_service_doc(con, oid):
    m = tr.mode(con, "serviceauftrag")
    o = get_order(con, oid)
    if m in ("sap", "parallel") and not o["sap_sales_order"]:
        m = "stegarc"
        log(con, oid, 3, "System", "Kein SAP-Kundenauftrag vorhanden, Montageauftrag wird in STEGARC geführt", system=ST)
    sv = st = None
    if m in ("sap", "parallel"):
        sv = adapter().create_service_order(con, o["sap_sales_order"])
        log(con, oid, 3, "System", f"Serviceauftrag {sv} in S/4HANA Service angelegt", system=SAP)
    if m in ("stegarc", "parallel"):
        st = _seq(con, "MA")
        log(con, oid, 3, "System", f"Montageauftrag {st} in STEGARC angelegt", system=ST)
    if m == "parallel":
        d = tr.reconcile(con, oid, "serviceauftrag", o["items"], o["items"], f"{sv} ↔ {st}")
        log(con, oid, 3, "Abstimmung", f"Serviceauftrag und STEGARC-Montageauftrag verglichen: Differenz {d}", system=ST)
    set_step(con, oid, 3, "Montageauftrag angelegt", sap_service_order=sv, st_service_order=st)
    tr.record(con, oid, 3, m)


def nearest_warehouses(con, plz):
    whs = db.rows(con, "SELECT * FROM warehouses")
    return sorted(whs, key=lambda w: abs(int(w["plz_prefix"]) - int(plz[:2])))


def material_plan(con, oid):
    """Regel: Primär das nächste Lager. Fehlmengen aus dem nächsten Lager mit ausreichendem Bestand umlagern."""
    o = get_order(con, oid)
    prop = db.row(con, "SELECT * FROM properties WHERE id=?", o["property_id"])
    whs = nearest_warehouses(con, prop["plz"])
    home = whs[0]
    plan, ok = [], True
    for it in o["items"]:
        have = (db.row(con, "SELECT qty FROM stock WHERE warehouse_id=? AND material=?", home["id"], it["material"])
                or {"qty": 0})["qty"]
        line = {"material": it["material"], "name": SHORT[it["material"]], "need": it["qty"],
                "home": home["id"], "home_qty": have, "transfer": None}
        if have < it["qty"]:
            missing = it["qty"] - have
            src = next((w for w in whs[1:] if (db.row(con, "SELECT qty FROM stock WHERE warehouse_id=? AND material=?",
                                                         w["id"], it["material"]) or {"qty": 0})["qty"] >= missing), None)
            if src:
                line["transfer"] = {"from": src["id"], "from_name": src["name"], "qty": missing}
            else:
                ok = False
        plan.append(line)
    return {"warehouse": home, "lines": plan, "feasible": ok,
            "needs_decision": any(l["transfer"] for l in plan)}


def check_material(con, oid, actor="System"):
    m = tr.mode(con, "material")
    sysname = SAP if m == "sap" else ST
    tr.record(con, oid, 4, m)
    p = material_plan(con, oid)
    if not p["feasible"]:
        set_step(con, oid, 4, "Material fehlt", warehouse_id=p["warehouse"]["id"],
                 blocked_reason="Kein Lager mit ausreichendem Bestand")
        log(con, oid, 4, actor, "Material in keinem Lager ausreichend vorhanden", kind="warn", system=sysname)
    elif p["needs_decision"]:
        t = "; ".join(f"{l['transfer']['qty']} {l['name']} aus {l['transfer']['from_name']}" for l in p["lines"] if l["transfer"])
        set_step(con, oid, 4, "Umlagerung bestätigen", warehouse_id=p["warehouse"]["id"], blocked_reason=None)
        log(con, oid, 4, actor, f"Fehlmenge im {p['warehouse']['name']}. Vorschlag: {t}", kind="decision", system=sysname)
    else:
        reserve(con, oid, p)
        set_step(con, oid, 5, "Servicepartner wählen", warehouse_id=p["warehouse"]["id"], blocked_reason=None)
        log(con, oid, 4, actor, f"Material vollständig im {p['warehouse']['name']} reserviert", system=sysname)
        if m == "parallel":
            tr.reconcile(con, oid, "material", p["lines"], p["lines"], "Reservierung")
        partner_step(con, oid)
    return p


def reserve(con, oid, plan):
    for l in plan["lines"]:
        take = l["need"] - (l["transfer"]["qty"] if l["transfer"] else 0)
        con.execute("UPDATE stock SET qty=qty-? WHERE warehouse_id=? AND material=?", (take, l["home"], l["material"]))


def confirm_transfer(con, oid, actor="Disposition"):
    o = get_order(con, oid)
    if o["step"] != 4:
        raise RuleError("Umlagerung nur in Schritt 4 möglich")
    p = material_plan(con, oid)
    if not p["feasible"]:
        raise RuleError("Umlagerung nicht möglich, Bestand reicht nirgends")
    m = tr.mode(con, "material")
    for l in p["lines"]:
        if l["transfer"]:
            t = l["transfer"]
            if m in ("sap", "parallel"):
                adapter().transfer_stock(con, l["material"], t["qty"], t["from"], l["home"])
                log(con, oid, 4, actor, f"Umlagerung {t['qty']} {l['name']} {t['from']} → {l['home']} in SAP gebucht", system=SAP)
            if m in ("stegarc", "parallel"):
                log(con, oid, 4, actor, f"Umlagerung {t['qty']} {l['name']} {t['from']} → {l['home']} in STEGARC-Bestandsführung gebucht", system=ST)
            con.execute("UPDATE stock SET qty=qty-? WHERE warehouse_id=? AND material=?", (t["qty"], t["from"], l["material"]))
    if m == "parallel":
        d = tr.reconcile(con, oid, "material", p["lines"], p["lines"], "Umlagerung")
        log(con, oid, 4, "Abstimmung", f"Umlagerung SAP und STEGARC verglichen: Differenz {d}", system=ST)
    reserve(con, oid, p)
    set_step(con, oid, 5, "Servicepartner wählen", transfer_from=",".join(
        l["transfer"]["from"] for l in p["lines"] if l["transfer"]), blocked_reason=None)
    partner_step(con, oid)


# ---------- Schritt 5: Partnerwahl ----------
def partner_proposals(con, oid):
    """Regel: Region passt (PLZ-Gebiet), Gewerbeobjekte nur zertifizierte Partner.
    Score = 50 % Qualität + 35 % freie Kapazität + 15 % Regionstreffer exakt."""
    o = get_order(con, oid)
    prop = db.row(con, "SELECT * FROM properties WHERE id=?", o["property_id"])
    plz2 = prop["plz"][:2]
    out = []
    for p in db.rows(con, "SELECT * FROM partners"):
        regions = p["regions"].split(",")
        reasons = []
        if plz2 not in regions:
            continue
        if prop["kind"] == "Gewerbe" and not p["commercial"]:
            reasons.append("nicht für Gewerbe zertifiziert")
        free = max(p["capacity_week"] - p["open_jobs"], 0) / p["capacity_week"]
        score = round(100 * (0.5 * p["quality"] + 0.35 * free + 0.15 * (regions[0] == plz2)), 1)
        out.append({"partner": p, "score": score, "free_ratio": round(free, 2),
                    "eligible": not reasons and free > 0, "reasons": reasons or (["ausgelastet"] if free == 0 else [])})
    return sorted(out, key=lambda x: (not x["eligible"], -x["score"]))


def legacy_partner(con, oid):
    """Nachbildung von Z_MONT_PARTNER_SEL: erster Partner der Region, Gewerbe nur zertifiziert.
    Keine Prüfung von Kapazität oder Qualität."""
    o = get_order(con, oid)
    prop = db.row(con, "SELECT * FROM properties WHERE id=?", o["property_id"])
    for p in db.rows(con, "SELECT * FROM partners ORDER BY id"):
        if prop["plz"][:2] in p["regions"].split(",") and (prop["kind"] != "Gewerbe" or p["commercial"]):
            return p
    return None


def partner_step(con, oid):
    """Schritt 5 nach System of Record."""
    m = tr.mode(con, "partnerwahl")
    tr.record(con, oid, 5, m)
    if m == "stegarc":
        best = next((x for x in partner_proposals(con, oid) if x["eligible"]), None)
        log(con, oid, 5, "STEGARC", "Vorschlag: " + (f"{best['partner']['name']} (Score {best['score']})" if best
                                                     else "kein zulässiger Servicepartner frei") + ". Disposition entscheidet.",
            kind="decision", system=ST)
        return
    legacy = legacy_partner(con, oid)
    if not legacy:
        log(con, oid, 5, "System", "Z_MONT_PARTNER_SEL findet keinen Servicepartner, Disposition übernimmt", kind="decision", system=SAP)
        return
    if m == "parallel":
        best = next((x for x in partner_proposals(con, oid) if x["eligible"]), None)
        st_name = best["partner"]["name"] if best else "keiner"
        d = tr.reconcile(con, oid, "partnerwahl", legacy["name"], st_name,
                         f"Z-Programm: {legacy['name']} · STEGARC: {st_name}" + (f" (Score {best['score']})" if best else ""))
        log(con, oid, 5, "Abstimmung", f"STEGARC empfiehlt {st_name}, Z-Programm wählt {legacy['name']}: "
            + ("Differenz 0" if not d else "Abweichung zur Klärung"), kind="decision" if d else "info", system=ST)
    _assign(con, oid, legacy, "Z_MONT_PARTNER_SEL", SAP, "automatisch, ohne Kapazitätsprüfung")


def _assign(con, oid, partner, actor, system, why):
    con.execute("UPDATE partners SET open_jobs=open_jobs+1 WHERE id=?", (partner["id"],))
    set_step(con, oid, 6, "Wartet auf Servicepartner", partner_id=partner["id"])
    log(con, oid, 5, actor, f"Servicepartner {partner['name']} gesetzt ({why})", system=system)


def assign_partner(con, oid, partner_id, actor="Disposition"):
    o = get_order(con, oid)
    if o["step"] != 5:
        raise RuleError("Partnerzuweisung nur in Schritt 5 möglich")
    prop = next((x for x in partner_proposals(con, oid) if x["partner"]["id"] == partner_id), None)
    if not prop:
        raise RuleError("Partner deckt die Region nicht ab")
    if not prop["eligible"]:
        raise RuleError("Partner nicht zulässig: " + ", ".join(prop["reasons"]))
    _assign(con, oid, prop["partner"], actor, ST, f"Score {prop['score']}")


# ---------- Schritt 6: Annahme und Termin ----------
def partner_accept(con, oid, technician_id, appointment, actor=None):
    o = get_order(con, oid)
    if o["step"] != 6:
        raise RuleError("Annahme nur in Schritt 6 möglich")
    tech = db.row(con, "SELECT * FROM technicians WHERE id=?", technician_id)
    if not tech or tech["partner_id"] != o["partner_id"]:
        raise RuleError("Techniker gehört nicht zum zugewiesenen Partner")
    try:
        when = datetime.fromisoformat(appointment)
    except ValueError:
        raise RuleError("Termin im Format JJJJ-MM-TTTHH:MM angeben")
    if when < datetime.now() - timedelta(hours=1):
        raise RuleError("Termin liegt in der Vergangenheit")
    m = tr.mode(con, "termin")
    tr.record(con, oid, 6, m)
    token = secrets.token_urlsafe(8) if m != "sap" else None
    set_step(con, oid, 6, "Termin beim Kunden bestätigen", technician_id=technician_id,
             appointment=appointment, blocked_reason=token)
    log(con, oid, 6, actor or tech["name"], f"Auftrag angenommen, Termin {when:%d.%m.%Y %H:%M} vorgeschlagen", system=ST)
    if m in ("sap", "parallel"):
        log(con, oid, 6, "System", "Termin im Serviceauftrag gepflegt, Z_TERMIN_MAIL verschickt Anschreiben", system=SAP)
    if m in ("stegarc", "parallel"):
        log(con, oid, 6, "System", "Bestätigungslink an die Hausverwaltung erzeugt", system=ST)
    return token


def confirm_appointment(con, oid, token=None, actor="Kunde"):
    o = get_order(con, oid)
    if o["step"] != 6 or not o["appointment"]:
        raise RuleError("Kein Termin zur Bestätigung offen")
    if token is not None and (not o["blocked_reason"] or token != o["blocked_reason"]):
        raise RuleError("Bestätigungslink ungültig")
    set_step(con, oid, 7, "Termin bestätigt", appointment_confirmed=1, blocked_reason=None)
    log(con, oid, 6, actor, "Termin bestätigt" + (" per Link" if token else ""), system=ST if token else SAP)


# ---------- Schritte 7-8: Montage und Rückmeldung ----------
def start_job(con, oid, actor):
    o = get_order(con, oid)
    if o["step"] != 7:
        raise RuleError("Montage kann erst nach bestätigtem Termin starten")
    set_step(con, oid, 8, "Montage läuft")
    tr.record(con, oid, 7, "app")
    log(con, oid, 7, actor, "Montage gestartet", system="STEGARC App")


def expected_devices(o):
    return sum(i["qty"] for i in o["items"])


def add_device(con, oid, kind, serial, unit, actor, ts=None):
    o = get_order(con, oid)
    if o["step"] != 8:
        raise RuleError("Geräte können nur während der Montage erfasst werden")
    if kind not in MATERIAL:
        raise RuleError("Gerätetyp unbekannt")
    have = con.execute("SELECT COUNT(*) FROM devices WHERE order_id=? AND kind=?", (oid, kind)).fetchone()[0]
    need = sum(i["qty"] for i in o["items"] if i["material"] == kind)
    if have >= need:
        raise RuleError(f"Alle {need} {SHORT[kind]} sind bereits erfasst")
    serial = serial.strip().upper()
    if len(serial) < 6:
        raise RuleError("Gerätenummer zu kurz")
    try:
        con.execute("INSERT INTO devices(order_id,kind,serial,unit,scanned_at) VALUES(?,?,?,?,?)",
                    (oid, kind, serial, unit, ts or db.now()))
    except Exception:
        raise RuleError(f"Gerät {serial} ist bereits erfasst")
    log(con, oid, 8, actor, f"{SHORT[kind]} {serial} in {unit or 'Objekt'} erfasst", system="STEGARC App")


def add_photo(con, oid, unit, name, data, actor, ts=None):
    o = get_order(con, oid)
    if o["step"] != 8:
        raise RuleError("Fotos nur während der Montage")
    if data and len(data) > 3_000_000:
        raise RuleError("Foto zu groß (max. ca. 2 MB)")
    con.execute("INSERT INTO photos(order_id,unit,name,data,taken_at) VALUES(?,?,?,?,?)",
                (oid, unit, name, data, ts or db.now()))
    log(con, oid, 8, actor, f"Foto {unit or ''} aufgenommen", system="STEGARC App")


def completeness(con, oid):
    o = get_order(con, oid)
    prop = db.row(con, "SELECT * FROM properties WHERE id=?", o["property_id"])
    devices = con.execute("SELECT COUNT(*) FROM devices WHERE order_id=?", (oid,)).fetchone()[0]
    photo_units = {r["unit"] for r in db.rows(con, "SELECT DISTINCT unit FROM photos WHERE order_id=?", oid)}
    need_photos = min(prop["units"], 3) if prop["kind"] == "MFH" else 1  # Regel: Stichprobe je Objekt
    missing = []
    if devices < expected_devices(o):
        missing.append(f"{expected_devices(o) - devices} Geräte nicht gescannt")
    if len(photo_units) < need_photos:
        missing.append(f"{need_photos - len(photo_units)} Fotos fehlen (je Wohnung/Bereich)")
    return {"devices": devices, "devices_needed": expected_devices(o), "photos": len(photo_units),
            "photos_needed": need_photos, "missing": missing}


def complete_job(con, oid, signature, actor):
    o = get_order(con, oid)
    if o["step"] != 8:
        raise RuleError("Abschluss nur während der Montage")
    c = completeness(con, oid)
    if not signature or len(signature.strip()) < 3:
        c["missing"].append("Unterschrift des Kunden fehlt")
    if c["missing"]:
        raise RuleError("Noch nicht vollständig: " + "; ".join(c["missing"]))
    con.execute("UPDATE orders SET signature=? WHERE id=?", (signature.strip(), oid))
    tr.record(con, oid, 8, "app")
    log(con, oid, 8, actor, f"Montage abgeschlossen, Unterschrift {signature.strip()}", system="STEGARC App")
    post_back(con, oid)


# ---------- Schritt 9: Rückmeldung nach System of Record, Faktura immer in SAP ----------
def post_back(con, oid, actor="System"):
    o = get_order(con, oid)
    devs = db.rows(con, "SELECT kind,serial,unit FROM devices WHERE order_id=?", oid)
    m = tr.mode(con, "rueckmeldung")
    if m in ("sap", "parallel") and not o["sap_service_order"]:
        m = "stegarc"
    sap = adapter()
    try:
        if m in ("sap", "parallel"):
            sap.post_confirmation(con, o["sap_service_order"], {"order": oid, "devices": devs, "signature": o["signature"]})
            log(con, oid, 9, actor, f"Rückmeldung mit {len(devs)} Geräten an {o['sap_service_order']} gebucht "
                "(Z_RM_GERAETE_UPLOAD)", system=SAP)
        if m in ("stegarc", "parallel"):
            log(con, oid, 9, actor, f"Rückmeldung in STEGARC gebucht, {len(devs)} Geräte im Gerätestamm, "
                "Wartungstermine Rauchwarnmelder geplant", system=ST)
        if m == "parallel":
            d = tr.reconcile(con, oid, "rueckmeldung", len(devs), len(devs), "Geräteanzahl")
            log(con, oid, 9, "Abstimmung", f"Rückmeldung SAP und STEGARC verglichen: Differenz {d}", system=ST)
        bill = sap.post_billing(con, oid, o["sap_sales_order"] or o["st_sales_order"], len(devs))
        log(con, oid, 9, actor, f"Fakturavorlage {bill} an SAP FI übergeben", system=SAP)
    except SAPError as e:
        set_step(con, oid, 9, "Rückmeldung fehlgeschlagen", blocked_reason=str(e))
        log(con, oid, 9, actor, f"SAP-Fehler: {e}", kind="error", system=SAP)
        return
    tr.record(con, oid, 9, m)
    con.execute("UPDATE partners SET open_jobs=MAX(open_jobs-1,0) WHERE id=?", (o["partner_id"],))
    set_step(con, oid, 9, "Abgeschlossen", blocked_reason=None, done_at=db.now())


post_to_sap = post_back


# ---------- Auswertung ----------
def kpis(con):
    orders = db.rows(con, "SELECT * FROM orders")
    done = [o for o in orders if o["done_at"]]
    def days(o):
        return (datetime.fromisoformat(o["done_at"]) - datetime.fromisoformat(o["created_at"])).total_seconds() / 86400
    manual = con.execute("SELECT COUNT(*) FROM events WHERE kind='decision'").fetchone()[0]
    return {
        "orders": len(orders), "open": len(orders) - len(done), "done": len(done),
        "blocked": sum(1 for o in orders if o["status"] in ("Material fehlt", "Fehler SAP", "Rückmeldung fehlgeschlagen")),
        "open_diffs": con.execute("SELECT COUNT(*) FROM recon WHERE diff=1 AND resolved=0").fetchone()[0],
        "avg_days": round(sum(map(days, done)) / len(done), 2) if done else None,
        "decisions": manual,
        "by_step": {n: sum(1 for o in orders if o["step"] == n and not o["done_at"]) for n, _, _ in STEPS},
    }
