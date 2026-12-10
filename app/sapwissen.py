"""SAP im Übergang steuern und das Wissen herausziehen.

Je Minol-Prozess: welche SAP-Objekte (Belege, Stammdaten, Customizing, Z-Programme) das Wissen
tragen, mit welchem Extraktor es in den Data Lake kommt und über welche Schnittstelle STEGARC
SAP steuert, solange SAP noch führt. Objektnamen sind SAP-Standard (S/4HANA); Z-Objekte sind
die synthetischen Namen der Demo. Die Extraktion selbst ist in der Demo simuliert.
"""
from . import db, transition as tr

STAGES = ["nicht begonnen", "Struktur gelesen", "Daten im Data Lake", "Prozesswissen kartiert"]

# Extraktoren: wie das Wissen herauskommt
EXTRACTORS = {
    "cds": ("CDS-Views über ODP", "Belege und Stammdaten als Delta, ohne in SAP zu programmieren"),
    "slt": ("SLT-Replikation", "Tabellen nahezu in Echtzeit nach Snowflake, für Volumen und Historie"),
    "cust": ("Customizing-Leser", "Konfigurationstabellen (Belegarten, Findungen, Schemata) als lesbare Regeln"),
    "abap": ("Code-Analyse", "Z-Programme aus dem Repository, Verwendungsnachweis und Laufzeitstatistik"),
    "log": ("Process Mining", "Änderungsbelege und Belegfluss als Ereignisprotokoll: tatsächliche Varianten und Zeiten"),
}

KNOW = {
    "vertrieb": {
        "objects": ["Geschäftspartner (BUT000)", "Angebote (VBAK/VBAP, Belegart AG)", "Konditionen (PRCD_ELEMENTS)"],
        "config": ["Preisfindungsschema und Konditionsarten", "Nachrichtenfindung (Output Management)"],
        "extract": ["cds", "cust", "abap"], "control": "Dynamics 365 API, SAP API_SALES_QUOTATION_SRV",
        "deps": ["Geschäftspartner aus Dynamics 365 und SAP abgleichen"]},
    "kundenauftrag": {
        "objects": ["Kundenaufträge (VBAK/VBAP)", "Kontrakte und Laufzeiten (VEDA)", "Belegfluss (VBFA)"],
        "config": ["Auftragsarten und Positionstypen", "Kopiersteuerung Angebot → Auftrag", "Unvollständigkeitsschema"],
        "extract": ["cds", "cust", "abap", "log"], "control": "API_SALES_ORDER_SRV (anlegen, ändern, sperren)",
        "deps": ["Montageauftrag und Rechnung hängen am Kundenauftrag"]},
    "pruefung": {
        "objects": ["Kreditlimit und Score (UKMBP_CMS)", "Technische Plätze und Equipments (IFLOT, EQUI)", "Bestände (MATDOC)"],
        "config": ["Kreditmanagement-Regeln und Risikoklassen", "Verfügbarkeitsprüfung"],
        "extract": ["cds", "cust", "abap"], "control": "Kreditmanagement-API, Bestandsabfrage per CDS",
        "deps": ["Objektdaten aus Minol direct", "Funkabdeckung aus Minol Connect"]},
    "serviceauftrag": {
        "objects": ["Serviceaufträge S/4HANA Service", "Meldungen (QMEL)", "Arbeitsplätze (CRHD)"],
        "config": ["Serviceauftragsarten und Status-Schema", "Kopiersteuerung Kundenauftrag → Serviceauftrag"],
        "extract": ["cds", "cust", "abap", "log"], "control": "API_SERVICE_ORDER_SRV",
        "deps": ["Benötigt den Kundenauftrag in SAP, solange dieser dort geführt wird"]},
    "disposition": {
        "objects": ["Kapazitäten und Termine", "Umlagerungen (MATDOC)", "Partner und Qualifikationen (Lieferantenstamm)"],
        "config": ["Terminierungsparameter", "Bewegungsarten für Umlagerung"],
        "extract": ["cds", "slt", "abap", "log"], "control": "Serviceauftrag ändern, Warenbewegung buchen",
        "deps": ["Servicepartner-App", "Lagerbestände aller Lager"]},
    "rueckmeldung": {
        "objects": ["Rückmeldungen (AFRU)", "Serialnummern der Geräte (OBJK)", "Messpunkte und Zählerstände (IMPTT, IMRG)"],
        "config": ["Rückmeldeparameter", "Serialnummernprofile", "Gutschriftsverfahren für Partner"],
        "extract": ["cds", "slt", "abap", "log"], "control": "Rückmeldung zum Serviceauftrag, Equipment anlegen",
        "deps": ["Geräte für Abrechnung und Eichfristen", "Partner-Gutschrift an SAP FI"]},
    "faktura": {
        "objects": ["Fakturen (VBRK/VBRP)", "E-Rechnungen (XRechnung)"],
        "config": ["Fakturaarten und Kopiersteuerung", "Erlöskontenfindung", "Nummernkreise"],
        "extract": ["cds", "cust", "abap"], "control": "API_BILLING_DOCUMENT_SRV, Buchung über SAP FI",
        "deps": ["Erlöse und Forderungen landen in SAP FI"]},
    "nachsorge": {
        "objects": ["Wartungspläne (MPLA/MPOS)", "Equipments mit Eichfrist", "Heizkostenabrechnung"],
        "config": ["Wartungsstrategien und Zyklen", "Terminierungsparameter Wartungsplan"],
        "extract": ["cds", "cust", "abap"], "control": "Wartungsplan terminieren, Serviceauftrag erzeugen",
        "deps": ["Gerätebestand aus der Rückmeldung"]},
    "finanzen": {
        "objects": ["Universal Journal (ACDOCA)", "Offene Posten", "Zahlungen und Mahnungen"],
        "config": ["Kontenplan und Kontenfindung", "Mahnverfahren", "Zahlprogramm"],
        "extract": ["cds", "slt", "cust"], "control": "Journal Entry API (bleibt SAP)",
        "deps": ["Bleibt in SAP FI, STEGARC liefert Belege zu"]},
}


# Nachschlagen in der SAP-Bibliothek: Buch und PDF-Seite (aus dem Index über 20 Fachbücher)
V, I, F = "Vertrieb mit SAP S/4HANA", "Instandhaltung mit SAP", "SAP-Finanzwesen"
REFS = {
    "vertrieb": [(V, 72, "Preisfindung"), (V, 92, "Nachrichtenfindung")],
    "kundenauftrag": [(V, 230, "Positionstypen"), (V, 236, "Kopiersteuerung"), (V, 265, "Belegfluss")],
    "pruefung": [(F, 271, "Kreditlimit"), (V, 107, "Verfügbarkeitsprüfung"), (I, 174, "Equipments")],
    "serviceauftrag": [(I, 460, "Auftragsarten"), (I, 247, "Meldungsarten"), (I, 115, "Statusschema")],
    "disposition": [("Produktionsplanung und -steuerung mit SAP ERP", 348, "Kapazitätsplanung"), ("SAP Extended Warehouse Management", 220, "Umlagerung")],
    "rueckmeldung": [(I, 403, "Rückmeldung"), (I, 224, "Serialnummern"), (I, 126, "Messpunkte und Zähler")],
    "faktura": [(V, 233, "Fakturaarten"), (F, 546, "Erlöskontenfindung")],
    "nachsorge": [(I, 428, "Wartungspläne"), (I, 415, "Wartungsstrategien")],
    "finanzen": [("SAP S/4HANA Finance Customizing", 289, "Mahnverfahren"), (F, 315, "Zahlprogramm"), ("SAP S/4HANA Finance", 193, "Universal Journal")],
}
TRANSITION_REFS = [("Migration auf SAP S/4HANA", 338, "Simplification Items"), ("Migration auf SAP S/4HANA", 329, "Custom Code beim Umstieg"),
                   ("Migration auf SAP S/4HANA", 211, "Datenmigration"), ("Upgrade von SAP-Systemen", 91, "SLT")]


def _ref(r):
    return {"book": r[0], "page": r[1], "topic": r[2]}


def _stage(con, p):
    r = db.row(con, "SELECT v FROM settings WHERE k=?", "extract_" + p)
    return int(r["v"]) if r else 0


def advance(con, process):
    if process not in KNOW:
        raise ValueError("Unbekannter Prozess")
    s = min(_stage(con, process) + 1, 3)
    con.execute("INSERT OR REPLACE INTO settings VALUES(?,?)", ("extract_" + process, str(s)))
    return s


def overview(con):
    modes = tr.modes(con)
    out = []
    for p, meta in tr.PROCESSES.items():
        k = KNOW[p]
        s = _stage(con, p)
        out.append({"process": p, "label": meta["label"], "mode": modes[p], "stage": s, "stage_label": STAGES[s],
                    "objects": k["objects"], "config": k["config"], "z": meta["z"], "control": k["control"], "deps": k["deps"],
                    "depends_on": tr.DEPENDS.get(p), "extract": [EXTRACTORS[e][0] for e in k["extract"]],
                    "refs": [_ref(r) for r in REFS.get(p, [])], "warn": modes[p] == "stegarc" and s < 3})
    done = sum(x["stage"] == 3 for x in out)
    return {"processes": out, "stages": STAGES, "mapped": done, "total": len(out),
            "extractors": [{"name": n, "text": t} for n, t in EXTRACTORS.values()],
            "transition_refs": [_ref(r) for r in TRANSITION_REFS]}
