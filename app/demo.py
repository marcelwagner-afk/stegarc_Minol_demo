"""Beispieltag: füllt das Cockpit mit laufenden Vorgängen aus den vier Business Cases.

Nutzt ausschließlich die normale Fachlogik (über dispatch), legt also nichts an, was die
Engine nicht auch im echten Ablauf erzeugen würde.
"""
from datetime import datetime, timedelta


def run(dispatch):
    def P(path, body=None):
        s, r = dispatch("POST", path, None, body or {}, "Beispieltag")
        if s != 200:
            raise RuntimeError(f"{path}: {r}")
        return r

    def G(path):
        return dispatch("GET", path, None, None, "Beispieltag")[1]

    def order(lid):
        q = P(f"/api/leads/{lid}/quote")["id"]
        return P(f"/api/quotes/{q}/accept")

    def checks(o):
        for _ in range(6):
            if o["step"] != 4:
                break
            c = next(c for c in o["checks"] if c["result"] not in ("ok", "freigegeben"))
            o = P(f"/api/orders/{o['id']}/decide", {"code": c["code"], "decision": "approve" if c["code"] == "bonitaet" else next(iter(G("/api/meta")["decisions"][c["code"]]))})
        return o

    def schedule(o):
        if o["step"] == 6 and not o["partner_id"]:
            best = next(p for p in o["partner_proposals"] if p["eligible"])
            o = P(f"/api/orders/{o['id']}/partner", {"partner_id": best["partner"]["id"]})
        meta = G("/api/meta")
        tech = next(t for t in meta["technicians"] if t["partner_id"] == o["partner_id"])
        when = (datetime.fromisoformat(meta["today"]) + timedelta(days=2)).strftime("%Y-%m-%dT09:00")
        o = P(f"/api/orders/{o['id']}/accept", {"technician_id": tech["id"], "appointment": when})
        P(f"/api/orders/{o['id']}/confirm")
        return G(f"/api/orders/{o['id']}")

    done = []
    dispatch("POST", "/api/admin/reset")
    P("/api/transition/phase/layer")
    steps = [
        ("Rauchwarnmelderservice abgeschlossen, Rechnung offen", lambda: _full(P, G, checks, schedule, order("L-5003"))),
        ("Funkumrüstung: erster Besuch, ein Mieter nicht angetroffen", lambda: P(f"/api/orders/{schedule(checks(order('L-5001')))['id']}/simulate")),
        ("Neubau: wartet auf den Servicepartner", lambda: order("L-5002")),
        ("Eichtausch aus dem Gerätebestand angestoßen", lambda: P("/api/calibration/scan")),
        ("Neue Anfrage über Minol direct", lambda: P("/api/portal/leads", {"customer": "Wohnbau Rheinblick eG", "street": "Uferweg 8", "plz": "68159",
                                                                           "city": "Mannheim", "units": 24, "case_type": "umruestung",
                                                                           "heating": "Heizkörper", "payment": "Überweisung",
                                                                           "items": [{"material": "HKV", "per_unit": 4}, {"material": "RWM", "per_unit": 3}]})),
    ]
    for label, fn in steps:
        try:
            fn()
            done.append(label)
        except Exception as e:  # Beispieltag läuft weiter, auch wenn ein Schritt nicht passt
            done.append(f"{label} (übersprungen: {e})")
    return {"steps": done}


def _full(P, G, checks, schedule, o):
    o = schedule(checks(o))
    o = P(f"/api/orders/{o['id']}/simulate")
    for _ in range(3):
        if o["step"] == 7 and o["status"] == "Folgetermin nötig":
            o = P(f"/api/orders/{schedule(o)['id']}/simulate")
    if o["step"] == 9 and (o["status"] or "").startswith("Nacharbeit"):
        o = P(f"/api/orders/{o['id']}/rework", {"action": "relearn"})
    return o
