"""Minol-Wissensbasis: Unternehmenswissen mit Quelle, für das eigene Minol-Modell.

Jeder Eintrag sagt, woher das Wissen stammt (Z-Programm, Produktwissen, Vorschrift,
Erfahrung aus dem Außendienst, Prozess). Die Suche liefert Treffer mit Quelle; ist ein
Modell angebunden (llm.available), formuliert es die Antwort nur aus diesen Treffern.
"""
import re

from . import llm

KNOW = [
    ("Bonitätsprüfung bei Neukunden", "Z_SD_KREDITPRUEF", "Regel aus Z-Programm",
     "Score ab 650 wird freigegeben, Bestandskunden schon ab 600. Neukunden mit Score 600 bis 649 werden nur mit SEPA-Lastschrift freigegeben. Darunter entscheidet der Innendienst: Freigabe mit Auflage Lastschrift oder Ablehnung.",
     "bonität score kredit neukunde lastschrift freigabe prüfung"),
    ("Auswahl des Servicepartners", "Z_MONT_PARTNER_SEL", "Regel aus Z-Programm",
     "Der Partner wird nach Qualität (50 %), freier Kapazität (35 %) und Region (15 %) bewertet. Für Rauchwarnmelder dürfen nur Partner mit DIN-14676-Fachkraft eingesetzt werden; das alte Z-Programm prüft das nicht.",
     "partner servicepartner auswahl disposition kapazität region rauchwarnmelder din fachkraft"),
    ("Gutschrift an Servicepartner", "Z_PARTNER_GUTSCHRIFT", "Regel aus Z-Programm",
     "Der Partner erhält 70 % des Montagepreises je montiertem Gerät plus 12 € Anfahrt je Besuch. Die Gutschrift wird in SAP FI gebucht.",
     "gutschrift partner vergütung montagepreis anfahrt fi"),
    ("Mieter nicht angetroffen", "Z_SVO_STATUS", "Prozessregel",
     "Wird ein Mieter nicht angetroffen, entsteht ein Folgetermin, der als Position FT berechnet wird. Verweigert der Mieter oder ist die Montage nicht möglich, geht eine Duldungsaufforderung an die Verwaltung; der Verbrauch wird nach HKVO geschätzt.",
     "nicht angetroffen folgetermin mieter verweigert duldung schätzung hkvo"),
    ("Mehrmenge vor Ort", "Z_SD_PREISFINDUNG_MONT", "Prozessregel",
     "Zusätzliche Geräte über den Plan hinaus werden nur mit Grund erfasst (zum Beispiel zusätzlicher Heizkörper oder Fernfühler) und nachberechnet.",
     "mehrmenge zusätzlich gerät heizkörper fernfühler nachberechnung"),
    ("Fußbodenheizung", "Z_PRUEF_OBJEKTDATEN", "Prozessregel",
     "Bei Fußbodenheizung funktionieren Heizkostenverteiler nicht. Statt HKV wird je Wohnung ein Wärmezähler (Minocal C5 B.One) geplant.",
     "fußbodenheizung heizkostenverteiler hkv wärmezähler wmz minocal"),
    ("Rücklastschrift", "Z_SD_FAKTURA_MIETE", "Prozessregel",
     "Bei einer Rücklastschrift wird die Bankgebühr von 8,50 € weiterbelastet und die Zahlung auf Überweisung binnen 7 Tagen umgestellt.",
     "rücklastschrift lastschrift bankgebühr zahlung überweisung"),
    ("Mahnwesen", "SAP FI", "Prozessregel",
     "Mahnstufe 1 ab 7 Tagen Überfälligkeit, Mahnstufe 2 ab 21 Tagen mit 5 € Mahngebühr.",
     "mahnung mahnstufe überfällig mahngebühr zahlung"),
    ("Funkpflicht", "Heizkostenverordnung", "Vorschrift",
     "Nicht fernablesbare Geräte müssen bis 31.12.2026 auf Funk umgerüstet sein. Ohne Gateway scheitert die Funkprüfung vor Ort; dann ist Nacharbeit nötig.",
     "funk funkpflicht umrüstung fernablesbar hkvo 2026 gateway funkprüfung"),
    ("Eichfristen", "Mess- und Eichrecht", "Vorschrift",
     "Wasserzähler kalt 6 Jahre, warm 5 Jahre, Wärmezähler 5 Jahre. Der Eichtausch wird vor Ablauf aus dem Gerätebestand angestoßen.",
     "eichfrist eichtausch wasserzähler wärmezähler jahre gerätebestand"),
    ("Rauchwarnmelder-Wartung", "DIN 14676-1", "Vorschrift",
     "Jährliche Prüfung, bei Minoprotect 4 radio per Funk-Ferninspektion. Montage nur durch zertifizierte Fachkraft.",
     "rauchwarnmelder rwm wartung prüfung ferninspektion minoprotect din"),
    ("E-Rechnung", "Wachstumschancengesetz", "Vorschrift",
     "Ab 01.01.2027 Pflicht für Unternehmen mit mehr als 800.000 € Vorjahresumsatz. STEGARC erzeugt XRechnung.",
     "e-rechnung xrechnung rechnung 2027 pflicht"),
    ("Legionellenprüfung", "Trinkwasserverordnung", "Vorschrift",
     "In betroffenen Gebäuden alle drei Jahre.",
     "legionellen trinkwasser prüfung"),
    ("Altbau mit verkleideten Heizkörpern", "Außendienst-Interview (Beispiel)", "Erfahrungswissen",
     "Bei verkleideten Heizkörpern gleich Fernfühler einplanen und im Termin mehr Zeit vorsehen, sonst folgt ein zweiter Besuch.",
     "altbau verkleidet heizkörper fernfühler termin zeit erfahrung"),
    ("Termine in Wohnanlagen", "Disposition-Interview (Beispiel)", "Erfahrungswissen",
     "Aushang mindestens zwei Wochen vorher und Termine am frühen Abend senken die Quote „nicht angetroffen“ deutlich.",
     "termin wohnanlage aushang nicht angetroffen abend erfahrung disposition"),
]

SOURCES = ["Regel aus Z-Programm", "Prozessregel", "Vorschrift", "Erfahrungswissen", "SAP-Standard"]


def _sap_entries():
    from .sapwissen import LOGIC
    from .transition import PROCESSES
    tags = {"vertrieb": "preis preisfindung kondition konditionsart angebot zuschlag rabatt", "kundenauftrag": "kopiersteuerung auftrag positionstyp belegfluss unvollständig vertrag",
            "pruefung": "kredit kreditlimit kreditmanagement risikoklasse sperre gesperrt liefersperre bonität freigabe", "serviceauftrag": "serviceauftrag auftragsart status statusschema meldung",
            "disposition": "kapazität terminierung umlagerung bewegungsart lager", "rueckmeldung": "rückmeldung endrückmeldung serialnummer equipment messpunkt zähler zählerstand gerät",
            "faktura": "faktura rechnung erlös erlöskonto kontenfindung buchung", "nachsorge": "wartungsplan wartung zyklus fälligkeit eichtausch frist",
            "finanzen": "mahnung mahnverfahren zahlprogramm lastschrift sepa universal journal offene posten hauptbuch",
            "messdaten": "ablesung fernablesung messwert zählerstand plausibilität ersatzwert schätzung funk",
            "uvi": "verbrauchsinformation monatlich uvi mieter nutzer app",
            "abrechnung": "heizkostenabrechnung abrechnung warmwasser verteilerschlüssel co2 stufenmodell grundkosten verbrauchskosten",
            "einkauf": "einkauf bestellung wareneingang meldebestand lieferant"}
    return [("SAP heute: " + PROCESSES[p]["label"], "SAP S/4HANA Standard", "SAP-Standard", f"{a} Für STEGARC: {b}", tags[p]) for p, (a, b) in LOGIC.items()]


KNOW = KNOW + _sap_entries()


STOP_EN = {"the", "and", "for", "with", "what", "how", "who", "when", "does", "do", "is", "are", "can", "which", "if", "not", "today",
           "happens", "work", "works", "may", "will", "get", "from", "into", "about", "this", "that", "there", "our", "your", "we", "you"}

STOP = {"der", "die", "das", "den", "dem", "des", "ein", "eine", "einen", "einer", "und", "oder", "bei", "mit", "von", "vom", "zum", "zur",
        "was", "wie", "wer", "wann", "wird", "werden", "ist", "sind", "für", "auf", "aus", "nach", "sap", "macht", "passiert", "funktioniert",
        "darf", "kann", "welche", "welcher", "welches", "wenn", "nicht", "heute", "noch", "erzeugt", "entsteht"}


def _tok(s):
    out = set()
    for w in re.findall(r"[a-zäöüß0-9-]+", s.lower()):
        if len(w) < 3 or w in STOP or w in STOP_EN:
            continue
        out.add(w)
        for suf in ("en", "er", "es", "e", "n", "s"):
            if w.endswith(suf) and len(w) - len(suf) >= 4:
                out.add(w[: -len(suf)])
                break
    return out


def _overlap(q, t):
    n = 0
    for a in q:
        if a in t:
            n += 2
        elif len(a) >= 6 and any(len(b) >= 5 and (b in a or a in b) for b in t):
            n += 1
    return n


def _en(title, text, tags):
    """English fields for an entry, so English questions find German entries too."""
    from .wissen_en import KNOW_EN, SAP_EN
    if title in KNOW_EN:
        return KNOW_EN[title]
    from .sapwissen import LOGIC
    for key, (a, b, t) in SAP_EN.items():
        if key in LOGIC and text == f"{LOGIC[key][0]} Für STEGARC: {LOGIC[key][1]}":
            return ("", f"{a} {b}", t)
    return ("", "", "")


def search(q, k=3):
    qt = _tok(q)
    hits = []
    for title, source, kind, text, tags in KNOW:
        et, ex, eg = _en(title, text, tags)
        score = max(3 * _overlap(qt, _tok(title)) + 2 * _overlap(qt, _tok(tags)) + _overlap(qt, _tok(text)),
                    3 * _overlap(qt, _tok(et)) + 2 * _overlap(qt, _tok(eg)) + _overlap(qt, _tok(ex)))
        if score >= 3:
            hits.append({"title": title, "source": source, "kind": kind, "text": text, "score": score})
    return sorted(hits, key=lambda h: -h["score"])[:k]


def answer(q, lang="de"):
    hits = search(q)
    if not hits:
        return {"text": "Dazu steht noch nichts in der Minol-Wissensbasis. Die Frage wird als Wissenslücke an den Fachbereich gemeldet.",
                "hits": [], "model": None}
    model = llm.available()
    if model:
        ctx = "\n".join(f"- {h['title']} ({h['source']}): {h['text']}" for h in hits)
        sprache = "Englisch" if lang == "en" else "Deutsch"
        txt = llm.complete(f"Du bist das Minol-Modell. Antworte kurz auf {sprache}, nur aus dem Kontext, nenne die Quelle.",
                           f"Kontext:\n{ctx}\n\nFrage: {q}")
        if txt and not txt.startswith("(Modell"):
            return {"text": txt, "hits": hits, "model": model}
    return {"text": hits[0]["text"], "hits": hits, "model": None}


def overview(con):
    by = {k: sum(1 for e in KNOW if e[2] == k) for k in SOURCES}
    events = con.execute("SELECT COUNT(*) FROM events").fetchone()[0]
    return {"sources": by, "entries": len(KNOW), "events": events, "model": llm.available()}
