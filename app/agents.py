"""KI-Agenten im Minol-Prozess: klare Aufgabe, klare Rechte, eine Kennzahl je Agent.

Leitplanken: Lesen und Vorschlagen ist die Regel, Buchen nur nach freigegebener Regel,
Zahlen darf kein Agent. Jede Aktion steht im Protokoll, jede Freigabe hat eine Person.
"""

# id, Name, Schritte, Aufgabe, Rechte (lesen, vorschlagen, buchen nach Regel), Freigabe, Kennzahl, Welle
AGENTS = [
    ("anfrage", "Anfrage-Agent", [1, 2, 3], "Liest Anfragen aus Portal, Mail und Minol direct, legt den Interessenten an, entwirft das Angebot aus Objektdaten und bereitet Auftrag und Vertrag vor.",
     (1, 1, 0), "Vertrieb", "Tage von der Anfrage bis zum Angebot", 3),
    ("pruef", "Prüf-Agent", [4], "Prüft Bonität, Objektdaten und Funkabdeckung vor dem Auftrag und schlägt die Entscheidung vor.",
     (1, 1, 0), "Innendienst", "Aufträge ohne Rückfrage nach der Montage", 2),
    ("dispo", "Dispositions-Agent", [5, 6], "Plant Material und Umlagerung, schlägt den Servicepartner nach Qualität, Kapazität und Region vor und entwirft den Termin.",
     (1, 1, 0), "Disposition", "Erstbesuch erfolgreich", 2),
    ("rueck", "Rückmelde-Agent", [7, 8, 9], "Prüft jede Rückmeldung vom Servicepartner: Geräte gescannt, Fotos, Unterschrift, Funkprüfung. Unvollständiges geht zurück, bevor abgerechnet wird.",
     (1, 1, 0), "Disposition bei Abweichung", "Vollständige Rückmeldungen beim ersten Mal", 1),
    ("gutschrift", "Gutschrift-Agent", [10], "Rechnet die Partnervergütung aus erfassten Geräten und Besuchen ab, gleicht sie mit dem Rahmenvertrag ab und stoppt geänderte Bankdaten.",
     (1, 1, 1), "Partnermanagement, Bankdaten immer Mensch", "Gutschriften ohne manuelle Korrektur", 1),
    ("faktura", "Faktura-Agent", [10], "Entwirft Rechnung und XRechnung aus Auftrag, Mehrmengen und Folgeterminen. Versand erst nach Freigabe.",
     (1, 1, 0), "Fakturierung", "Tage von der Abnahme bis zur Rechnung", 1),
    ("zahlung", "Zahlungsabgleich-Agent", [11], "Ordnet Zahlungseingänge, Teilzahlungen und Rücklastschriften den offenen Posten zu. Bucht nur bei eindeutiger Zuordnung.",
     (1, 1, 1), "Buchhaltung bei unklaren Zahlungen", "Automatisch zugeordnete Zahlungen", 2),
    ("mahn", "Mahn- und Reporting-Agent", [11, 12], "Priorisiert die Mahnliste (Betrag mal Tage überfällig), entwirft Mahnungen und berichtet Liquidität und Folgegeschäft.",
     (1, 1, 0), "Finanzteam, Bericht an die Leitung", "Tage Zahlungsziel (DSO)", 3),
]

RULES = [
    ("Kein Agent zahlt", "Auszahlungen an Servicepartner und Erstattungen bleiben beim Menschen, im Vier-Augen-Prinzip."),
    ("Buchen nur nach Regel", "Automatisch gebucht wird nur, was einer freigegebenen Regel entspricht. Jeden Monat Stichproben."),
    ("Alles wird protokolliert", "Jede Aktion mit Agent, Vorgang, Zeitpunkt, System und freigebender Person."),
    ("Risikofälle gehen zum Menschen", "Neue Kunden unter der Bonitätsschwelle, geänderte Bankdaten, Abweichungen über der Schwelle."),
    ("Texte sind keine Befehle", "Anweisungen in Mails, Anfragen oder Dokumenten werden nie ausgeführt."),
    ("Regeln haben Verantwortliche", "Änderungen nur durch benannte Personen, versioniert in der Minol-Wissensbasis."),
]

WAVES = [
    (1, "Tage 1–30", "Rückmeldung und Abrechnung", "Hier entstehen die meisten Nacharbeiten. Wer bei der Rückmeldung Ordnung schafft, automatisiert die Abrechnung fast mit."),
    (2, "Tage 31–60", "Prüfung, Disposition, Zahlungseingang", "Startet erst, wenn Welle 1 stabil läuft."),
    (3, "Tage 61–90", "Vertrieb, Mahnwesen, Reporting", "Zuletzt die Steuerung über Kennzahlen."),
]


def _status(kind):
    return "zur Freigabe" if kind == "decision" else "erledigt"


def overview(con):
    agents = []
    for aid, name, steps, task, rights, approver, kpi, wave in AGENTS:
        q = ",".join("?" * len(steps))
        n = con.execute(f"SELECT COUNT(*) FROM events WHERE step IN ({q})", steps).fetchone()[0]
        d = con.execute(f"SELECT COUNT(*) FROM events WHERE step IN ({q}) AND kind='decision'", steps).fetchone()[0]
        agents.append({"id": aid, "name": name, "steps": steps, "task": task, "read": rights[0], "propose": rights[1],
                       "book": rights[2], "pay": 0, "approver": approver, "kpi": kpi, "wave": wave, "events": n, "decisions": d})
    by_step = {}
    for a in agents:
        for s in a["steps"]:
            by_step.setdefault(s, a["name"])
    rows = con.execute("SELECT ts, order_id, step, kind, text, system FROM events ORDER BY id DESC LIMIT 12").fetchall()
    log = [{"ts": r[0], "order": r[1], "agent": by_step.get(r[2], "Mensch"), "text": r[4], "status": _status(r[3]), "system": r[5]}
           for r in rows]
    return {"agents": agents, "rules": [{"title": t, "text": x} for t, x in RULES],
            "waves": [{"n": n, "when": w, "title": t, "text": x} for n, w, t, x in WAVES], "log": log}
