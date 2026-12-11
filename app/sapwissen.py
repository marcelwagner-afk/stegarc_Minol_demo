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
        "extract": ["cds", "slt", "cust"], "control": "Journal Entry API, solange SAP FI führt",
        "deps": ["Bis zur Vollablösung in SAP FI; danach STEGARC-Hauptbuch mit Saldenübernahme"]},
    "messdaten": {
        "objects": ["Messpunkte und Zählerstände (IMPTT, IMRG)", "Ablesebelege der Fernablesung", "Ersatzwertverfahren (Z-Logik)"],
        "config": ["Plausibilitätsregeln", "Ableseeinheiten und Termine"],
        "extract": ["cds", "slt", "abap"], "control": "Messbelege anlegen (Measurement Document API)",
        "deps": ["Gerätebestand aus der Rückmeldung", "Annahme: Ablesedaten liegen heute in SAP, im Workshop prüfen"]},
    "uvi": {
        "objects": ["Monatswerte je Nutzeinheit", "Versandprotokoll an Nutzer"],
        "config": ["Versandkanäle (App, E-Mail, Post)", "Vergleichswerte Durchschnittsnutzer"],
        "extract": ["slt", "log"], "control": "Portal-Schnittstelle",
        "deps": ["Fernablesbare Ausstattung", "Messdaten je Monat"]},
    "abrechnung": {
        "objects": ["Abrechnungseinheiten und Nutzeinheiten", "Kostenerfassung der Verwaltung", "Einzelabrechnungen"],
        "config": ["Verteilerschlüssel (Grund- und Verbrauchsanteil)", "CO2-Stufenmodell", "Formulare"],
        "extract": ["cds", "cust", "abap"], "control": "Abrechnungsergebnis als Beleg zurück an SAP, solange SAP führt",
        "deps": ["Plausible Messdaten", "Rechnung für den Abrechnungsdienst", "Annahme: Abrechnung heute in SAP mit Z-Programmen, im Workshop prüfen"]},
    "einkauf": {
        "objects": ["Bestellungen (EKKO/EKPO)", "Wareneingänge (MATDOC)", "Dispositionsparameter je Material und Werk"],
        "config": ["Dispositionsmerkmal und Meldebestand", "Bewegungsarten", "Kontenfindung Wareneingang"],
        "extract": ["cds", "slt", "cust"], "control": "API_PURCHASEORDER_PROCESS_SRV, Wareneingang über Materialbeleg",
        "deps": ["Lagerbestände aller Lager", "Wareneingang bucht in die Finanzbuchhaltung"]},
}


# Wie SAP den Prozess heute abbildet (logic) und was STEGARC davon übernehmen muss (carry).
LOGIC = {
    "vertrieb": ("Preise entstehen über die Konditionstechnik: Ein Preisfindungsschema legt fest, welche Konditionsarten (Preis, Zuschlag, Rabatt) in welcher Reihenfolge gelten. Zugriffsfolgen suchen den gültigen Konditionssatz vom Speziellen zum Allgemeinen, etwa erst kundenindividuell, dann nach Preisliste. Die Nachrichtenfindung entscheidet, ob und wie ein Angebot ausgegeben wird.",
                 "Konditionssätze mit Gültigkeit, Schema und Zugriffsfolgen werden Preisregeln in STEGARC. Die Montagezuschläge aus Z_SD_PREISFINDUNG_MONT werden eine lesbare Regel."),
    "kundenauftrag": ("Die Kopiersteuerung legt fest, welche Belegart in welchen Folgebeleg kopiert werden darf, welche Daten mitgehen und wann ein Angebot als erledigt gilt. Der Positionstyp bestimmt, ob und wie eine Position fakturiert wird. Das Unvollständigkeitsschema hält Belege an, bis Pflichtdaten da sind. Der Belegfluss verbindet Angebot, Auftrag, Serviceauftrag und Rechnung.",
                      "Kopierregeln und Pflichtfelder werden Übergangsregeln in STEGARC. Der Belegfluss wird als Graph übernommen, damit alte Vorgänge lückenlos nachvollziehbar bleiben."),
    "pruefung": ("Das Kreditmanagement ordnet jeden Kunden einer Risikoklasse zu. Je Risikoklasse und Vorgangsart gelten eigene Prüfregeln: offene Posten plus offene Aufträge gegen das Kreditlimit, dazu Mahnstufe und Alter des ältesten offenen Postens. Ergebnis ist eine Warnung, ein Fehler oder eine Liefersperre. Gesperrte Aufträge gibt ein Sachbearbeiter frei, oder ein periodischer Lauf prüft sie neu.",
                 "Risikoklassen, Limits und Prüfkriterien. Die Score-Schwelle aus Z_SD_KREDITPRUEF und die Sperre werden eine Regel mit Freigabe im Innendienst; der periodische Neuprüflauf wird ein Agent."),
    "serviceauftrag": ("Die Auftragsart steuert Nummernkreis, Statusschema, Kalkulation und Abrechnung. Das Statusschema legt fest, welche Status ein Auftrag durchlaufen darf und welche Vorgänge ein Status erlaubt oder sperrt. Die Meldung hält den Anlass fest, der Auftrag plant die Arbeit.",
                       "Auftragsarten und Anwenderstatus werden die Status in STEGARC, jede erlaubte Statusfolge eine Übergangsregel. Z_SVO_STATUS entfällt."),
    "disposition": ("Arbeitsplätze tragen Kapazitäten; die Terminierung rechnet aus Dauer und Kapazität die Termine. Umlagerungen zwischen Lagern laufen über Bewegungsarten, die Bestand und Buchhaltung in einem Schritt fortschreiben.",
                    "Kapazitäten der Servicepartner, Terminierungsparameter und die Umlagerungsregel aus Z_MAT_UMLAGERUNG. Die Warenbewegung selbst bucht weiter SAP, solange der Bestand dort geführt wird."),
    "rueckmeldung": ("Die Rückmeldung bucht Ist-Arbeit und Termine zum Auftrag. Die Endrückmeldung schließt den Vorgang und kann offene Reservierungen ausbuchen; eine Abweichungsprüfung warnt bei Mehrarbeit. Über das Serialnummernprofil wird jedes Gerät ein Equipment mit eigener Historie. Messpunkte und Zähler halten Zählerstände und sind die Grundlage für leistungsabhängige Wartung.",
                     "Rückmeldeparameter je Auftragsart, Serialnummernprofile, Messpunkte und Zähler. Damit kennt STEGARC jedes Gerät mit Einbauort, Zählerstand und Historie."),
    "faktura": ("Die Faktura übernimmt Mengen und Preise aus dem Vorgängerbeleg und bucht Erlöse zeitgleich in Finanzbuchhaltung und Controlling. Das Erlöskonto ergibt sich aus der Kontierungsgruppe des Kunden, der Kontierungsgruppe des Materials und dem Kontoschlüssel der Kondition.",
                "Fakturaarten, Kopierregeln Auftrag → Rechnung und die Erlöskontenfindung als Tabelle. STEGARC erzeugt die Rechnung und übergibt die Buchung mit demselben Konto an SAP FI."),
    "nachsorge": ("Ein Wartungsplan erzeugt zur Fälligkeit ein Abrufobjekt: Meldung, Auftrag oder Leistungserfassungsblatt für Fremdfirmen. Strategien legen die Zyklen fest; das Erledigungsdatum kann die nächste Terminierung bestimmen. Änderungsbelege halten fest, wer welchen Abruf ausgelöst hat.",
                  "Wartungspläne mit Zyklen und Erledigungsdaten werden Fristen in STEGARC: Eichtausch, Rauchwarnmelderprüfung, Legionellenprüfung."),
    "finanzen": ("Alle Buchungen landen im Universal Journal. Das Mahnverfahren regelt Mahnstufen, Intervalle, Kulanztage und Gebühren. Das Zahlprogramm zieht SEPA-Lastschriften ein und gleicht offene Posten aus.",
                 "Bis zur Vollablösung in SAP FI. Für den Umzug: Kontenplan, Mahnverfahren und Zahlprogramm als Regeln, "
                 "Saldenübernahme zum Stichtag und Parallelbetrieb mit Abstimmung je Beleg."),
    "messdaten": ("Zählerstände werden als Messbelege zu Messpunkten gebucht. Plausibilität und Ersatzwerte stecken oft in eigener Logik.",
                  "Plausibilitätsregeln, Ersatzwertverfahren nach § 9a HeizkostenV und die Zuordnung Gerät → Nutzeinheit."),
    "uvi": ("Die monatliche Information an die Nutzer entsteht aus den Funkwerten und geht über Portal oder App.",
            "Inhalte nach § 6a HeizkostenV (Monat, Vormonat, Vorjahresmonat, Durchschnittsnutzer) und Versandkanäle je Nutzer."),
    "abrechnung": ("Die Heiz- und Warmwasserkostenabrechnung verteilt die Kosten nach Verteilerschlüssel; Annahme: heute mit Z-Programmen.",
                   "Verteilerschlüssel, Warmwasseranteil, CO2-Stufenmodell, Sonderfälle (Nutzerwechsel, Leerstand) und Formulare."),
    "einkauf": ("Die Bedarfsplanung erzeugt Bestellvorschläge aus Meldebestand; der Wareneingang bucht Bestand und Wert.",
                "Meldebestände je Lager, Lieferantenkonditionen und die Kontenfindung für den Wareneingang."),
}

# Was SAP selbst für den Übergang liefert und wie STEGARC es nutzt
TRANSITION_TOOLS = [
    ("Simplification List", "Beschreibt, was sich fachlich ändert beim Wechsel auf S/4HANA oder auf ein neues Release wie 2025. STEGARC prüft damit, welche Minol-Prozesse ohnehin umgebaut werden müssen, und zieht genau diese zuerst heraus."),
    ("Custom Code Migration Worklist", "Zeigt, welche Z-Programme an die neuen Datenstrukturen angepasst werden müssten. Jedes Z-Objekt dort ist ein Kandidat, der nicht angepasst, sondern als Regel nach STEGARC übernommen wird."),
    ("Belegfluss und Änderungsbelege", "Zeigen, wie Vorgänge tatsächlich gelaufen sind, mit Zeitstempel und Person. Daraus entstehen die echten Varianten und Durchlaufzeiten, nicht die aus dem Konzept."),
    ("Customizing", "Belegarten, Kopiersteuerung, Findungen und Schemata sind Konfiguration, also Daten. Sie werden gelesen und als Regeln übernommen, statt Code nachzubauen."),
]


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
                    "logic": LOGIC[p][0], "carry": LOGIC[p][1], "warn": modes[p] == "stegarc" and s < 3})
    done = sum(x["stage"] == 3 for x in out)
    return {"processes": out, "stages": STAGES, "mapped": done, "total": len(out),
            "extractors": [{"name": n, "text": t} for n, t in EXTRACTORS.values()],
            "tools": [{"name": n, "text": t} for n, t in TRANSITION_TOOLS]}
