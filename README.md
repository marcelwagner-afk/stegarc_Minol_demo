# STEGARC für Brunata Minol (Prototyp)

STEGARC ist eine KI-native Enterprise-Plattform: zuerst eine Oberfläche über allen bestehenden Systemen (Experience Layer), dann wechselt Prozess für Prozess in die STEGARC-Engine, bis STEGARC das eigene ERP ist. Diese Demo zeigt das an vier Business Cases von Brunata Minol, jeweils vollständig von der Anfrage bis zum Geldeingang.

Alle Kunden, Objekte, Servicepartner, Bestände und Preise sind **Testdaten und Beispielwerte**. Produktnamen, Leistungen und Pflichten stammen von minol.de (Recherche in `docs/minol-produkte-und-prozesse.md`). Logo und Gestaltung nur für die Präsentation bei Brunata Minol.

## Öffnen

- **Ohne Installation (GitHub Pages):** https://marcelwagner-afk.github.io/stegarc_Minol_demo/ startet die STEGARC-Engine direkt im Browser (Python über Pyodide). Daten bleiben in diesem Browser; Arbeitsplatz und Servicepartner-App teilen sie nur auf demselben Gerät.
- **Mit Server (Mac):** `./start.sh`, dann http://localhost:8000. Arbeitsplatz und App auf dem iPhone (im selben WLAN) arbeiten auf denselben Daten.

## Prozess: 12 Schritte, Lead-to-Cash

1 Anfrage · 2 Angebot · 3 Auftrag und Vertrag · 4 Prüfungen · 5 Montageauftrag · 6 Disposition und Termin · 7 Montage vor Ort · 8 Rückmeldung · 9 Abnahme und Funkprüfung · 10 Rechnung · 11 Zahlungseingang · 12 Folgeprozesse

| Business Case | Abrechnung | Besonderheiten und Varianten |
|---|---|---|
| **Funkumrüstung vor dem 31.12.2026** (Bestandskunde, 14 Wohnungen) | Kauf, Montage einmalig, Wartungsvertrag jährlich | Funkpflicht HKVO, fehlende LoRaWAN-Abdeckung → Gateway, Mieter nicht angetroffen → Folgetermin (berechenbar), Mehrmenge, Fernfühler, defektes Gerät, Nacharbeit Funk, Mahnstufen, Teilzahlung |
| **Erstausstattung Neubau im Mietservice** (Neukunde, 22 Wohnungen) | Miete je Gerät und Jahr inkl. Wartung, SEPA-Lastschrift | Bonitätsprüfung, Fußbodenheizung → Wärmezähler statt Heizkostenverteiler, Rauchwarnmelder nur mit DIN-14676-Fachkraft, Lastschrift zur Fälligkeit, Rücklastschrift |
| **B.One Rauchwarnmelderservice mit Ferninspektion** (Gewerbe und Wohnen) | Servicepauschale je Melder und Jahr, Überweisung | Bonität unter Schwelle → Freigabe mit Auflage, Gewerbe nur zertifizierte Partner, Mahnstufe 1 und 2, jährliche Ferninspektion |
| **Eichtausch Wasserzähler im Wartungsservice** (aus dem Gerätestamm) | im Wartungsvertrag enthalten | Auslöser Eichfrist, Altgerät mit Seriennummer ausbauen, neue Eichfrist im Gerätestamm, nur Folgetermin berechenbar |

Je Nutzeinheit erfasst der Servicepartner in der App: Geräte (Scan, Kamera oder Tastatur), Mehrmenge mit Grund, Fernfühler, defektes Gerät, Foto, Ergebnis (erledigt, nicht angetroffen, verweigert, nicht montierbar mit Duldungsaufforderung), Unterschrift. Offen gebliebene Einheiten erzeugen einen Folgetermin.

## STEGARC-Bausteine in der Demo

- **Inbox** über alle Systeme mit Rollen, Vorgangsakte, Assistent
- **Ablöse-Cockpit:** System of Record je Prozess (Altsystem, Parallelbetrieb, STEGARC), Abstimmung, Umschalten nur bei Differenz 0, Rückweg, fünf Szenarien. Faktura kann wechseln; Finanzen bleiben in SAP FI bis zur Stufe „Vollablösung“, dann führt das STEGARC-Hauptbuch mit Saldenübernahme.
- **Enterprise Experience (Branch ux-enterprise):** zehn Rollen mit eigenen Cockpits, Arbeiten/Entdecken, Befehlspalette (Strg/⌘ K), Assistent im Kontext, Benachrichtigungen, Mehrwert-Einblendung, geführte Präsentation, Business Value, Architektur, Kunde 360; Details in docs/ux-transformation.md
- **Cockpit je Rolle (Startansicht):** Geschäftsführung, Vertrieb und Kundenservice, Disposition und Innendienst, Finanzen, IT und Transformation; Kennzahl-Kacheln, „Für Sie jetzt“, Diagramm je Rolle, Mehrwert mit STEGARC, Agenten und Hinweise; „Beispieltag“ füllt das Cockpit mit laufenden Vorgängen aus der echten Fachlogik
- **App-Hülle:** Seitenleiste mit Bereichen, Suche über Aufträge, Rollenwechsel oben rechts, mobil mit Menü
- **SAP-Übergang:** Wissensfluss SAP → Extraktoren (CDS/ODP, SLT, Customizing, Code-Analyse, Process Mining) → Data Lake (Snowflake) → Minol-Wissensmodell → STEGARC; STEGARC steuert SAP im Übergang; Wissensstand je Prozess mit SAP-Objekten, Konfiguration, Z-Objekten und Schnittstellen
- **Prozessfluss:** Schwimmbahnen auf der Startseite (Bereiche × 12 Schritte), Farbe je führendem System und Szenario, Varianten, „Auftrag abspielen“
- **Minol-KI:** eigene Wissensbasis mit Quelle, Fragefeld, optional mit Sprachmodell über Ollama oder API; acht KI-Agenten mit Rechte-Matrix (Lesen, Vorschlagen, Buchen nach Regel, Zahlen nie), Kennzahl je Agent, Live-Protokoll, sechs Regeln und Einführung in drei Wellen
- **Betrieb und Sicherheit:** Betriebsort eigenes Rechenzentrum, Cloud oder hybrid, Sicherheitsprinzipien, Zustand der Systeme (STEGARC-Engine, App-Sync, SAP S/4HANA, S/4HANA Service, Dynamics 365, Zendesk, Minol Connect, Snowflake), Aufträge je Schritt, Alarme (Funkpflicht, Prüfungen, Funkprüfung, Folgetermin, überfällige Zahlungen, Eichfristen, Abweichungen), Kennzahlen (Durchlauf, Erstbesuch-Quote, Funkquote, offene Posten)
- **Snowflake:** Export der Tabellen EVENTS, ORDERS, DEVICES, INVOICES, CHECKS ins Schema STEGARC.MINOL, Sichten für Auswertungen, Rückweg für Verbrauchsauffälligkeiten (simuliert)
- **Messdaten und Abrechnung:** Fernablesung oder Ablesung, Plausibilität, Ersatzwerte nach § 9a HeizkostenV, monatliche Verbrauchsinformation nach § 6a, Heiz- und Warmwasserkostenabrechnung mit Warmwasseranteil (§ 9 Abs. 2) und CO2-Aufteilung nach dem Stufenmodell des CO2KostAufG; Freigabe erzeugt die Rechnung an die Verwaltung. Vereinfacht (keine Nutzerwechsel, keine Leerstände), ersetzt keine geprüfte Abrechnungssoftware
- **Lager und Einkauf:** Bestellvorschläge aus Meldebestand, Bestellung, Wareneingang mit Buchung
- **Hauptbuch:** SAP FI oder STEGARC-Hauptbuch je nach Szenario, Summen- und Saldenliste, Journal (Kontenauszug SKR04)
- **Rechnung und Zahlung:** XRechnung, Gutschrift an Servicepartner, Buchungen in SAP FI, Demo-Uhr für Fälligkeit, Lastschrift, Mahnlauf
- **Protokoll** mit System, Zugriffsweg und Beispielkosten; **Business Case TCO** mit Worst, Basis und Best Case; **Z-Code-Analyse**

## Technik

| Pfad | Inhalt |
|---|---|
| `app/workflow.py` | STEGARC-Engine: 12 Schritte, Regeln, Varianten |
| `app/cases.py` | Die vier Business Cases |
| `app/transition.py` | Ablöse-Cockpit |
| `app/abrechnung.py` | Messdaten, Verbrauchsinformation, Heizkostenabrechnung, Einkauf |
| `app/fibu.py` | SAP FI oder STEGARC-Hauptbuch, Saldenübernahme |
| `app/monitor.py` | Betrieb, Monitoring, Snowflake |
| `app/api.py` | Funktionstabelle aller Schnittstellen (Server und Browser) |
| `app/sap.py` | SAP-Adapter: Simulation oder echtes S/4HANA über Standard-APIs (`SAP_BASE_URL`) |
| `app/main.py` | FastAPI-Server |
| `static/` | Arbeitsplatz, Servicepartner-App, Angebots- und Terminlink, `engine.js` (Server oder Pyodide) |
| `teams/` | Teams-App-Paket (Teams, Outlook, Microsoft 365) |
| `tests/test_flow.py` | End-to-End-Tests aller vier Cases mit Varianten (`pytest -q`) |

Konfiguration: `SAP_BASE_URL`/`SAP_USER`/`SAP_PASSWORD` (echtes SAP), `OLLAMA_URL`/`OLLAMA_MODEL` oder `ANTHROPIC_API_KEY` (Assistent und Z-Code mit Sprachmodell), `APP_TOKEN` (Zugangsschutz), `MINOL_DB`.

## Grenzen des Prototyps

- Anmeldung über Rollenwahl, nicht über Entra ID
- SAP, Dynamics 365, Zendesk, Minol Connect und Snowflake simuliert; SAP-Anbindung als Gerüst vorbereitet, nicht gegen ein System getestet
- Preise, Latenzen und Kosten je Zugriff sind Beispielwerte; Brennstoffpreise, Emissionsfaktoren und Abrechnungsentgelte ebenfalls

## Sprache / Language (DE/EN)

Die Oberfläche ist auf Deutsch geschrieben. Der Knopf **EN/DE** oben rechts (oder `?lang=en` in der URL) schaltet auf Englisch um; die Wahl bleibt im Browser gespeichert. `static/i18n.js` übersetzt sichtbare Texte und die Attribute placeholder, title und aria-label zur Laufzeit. Zahlen und Vorgangsnummern werden vorher herausgelöst, ein Eintrag deckt also alle Aufträge ab. Namen, Adressen und Produktnamen bleiben unverändert.

Wörterbuch pflegen: `i18n/keep.json` (deutsche Muster), `i18n/en*.txt` (Index|Englisch), `i18n/extra.txt` (Deutsch|Englisch). Danach `python3 tools/build_i18n.py i18n static/i18n.js`. Fehlende Texte zeigt `I18N.missing()` in der Browser-Konsole.

Nicht übersetzt: Fehlermeldungen der Engine, Antworten der Wissensbasis außerhalb der getesteten Fragen, Datums- und Zahlenformate (deutsch).
