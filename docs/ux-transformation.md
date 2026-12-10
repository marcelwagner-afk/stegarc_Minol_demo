# STEGARC × Brunata Minol: UX-Transformation

Stand 10.12.2026, Branch `ux-enterprise`. Grundlage: Masterprompt „Next Generation Intelligent Enterprise Experience“.

## 1. Bestandsaufnahme vor dem Umbau

**Architektur.** Statische Seite auf GitHub Pages. Die Fachlogik ist Python (`app/*.py`) und läuft im Browser über Pyodide mit SQLite in IndexedDB; mit `start.sh` läuft dieselbe Logik als FastAPI-Server. Eine Routing-Tabelle (`app/api.py`) bedient beide Wege. Frontend: `static/index.html`, `static/app.js`, `static/style.css`, Servicepartner-App `static/mobile.html` und `mobile.js` (offline, Warteschlange, Unterschrift).

| Bereich | Bestand | Datei |
|---|---|---|
| Lead-to-Cash, 12 Schritte, vier Business Cases mit Varianten | Engine | `app/workflow.py`, `app/cases.py` |
| Ablösung je Prozess (SAP, parallel, STEGARC), Szenarien, Abgleich | Engine | `app/transition.py` |
| SAP-Anbindung simuliert, OData-Adapter vorbereitet | Engine | `app/sap.py` |
| Monitoring, Snowflake-Export, Alarme | Engine | `app/monitor.py` |
| Minol-Wissensbasis, SAP-Standardwissen | Engine | `app/wissen.py`, `app/sapwissen.py` |
| Acht KI-Agenten mit Rechten und Protokoll | Engine | `app/agents.py` |
| Z-Code-Analyse | Engine | `app/zcode.py` |
| Kostenmodell 10 Jahre (RISE, on-premise, STEGARC) | Frontend | `static/app.js` (calcBC) |
| Beispieltag | Engine | `app/demo.py` |

**UX-Befund vor dem Umbau.**
- Die Anwendung war eine Folge von Fachseiten ohne Rollenbezug; „Rolle“ änderte nur den Filter der Inbox.
- Mehrwert und Kosten standen auf eigenen Seiten, nicht dort, wo gearbeitet wird.
- Es gab keine Suche über Objekte, keine Benachrichtigungen, keinen Assistenten im Kontext und keinen roten Faden für Präsentationen.
- Infoseite und Arbeitsoberfläche waren vermischt.

## 2. Zielstruktur

- **Hülle:**
  - Seitenleiste mit dem Wechsel Arbeiten/Entdecken.
  - Obere Leiste mit Suche (Strg/⌘ K), Szenario, Mehrwert-Schalter, Benachrichtigungen, Assistent, Systemstatus, Demo-Datum und Rolle.
  - Kontextleiste für den gewählten Vorgang.
  - Assistent als Panel rechts.
- **Rollen-Engine** (`ROLE_CFG` in `static/experience.js`): eine Konfiguration je Rolle für Navigation, Cockpit-Layout, Kennzahlen, Aufgaben, Fragen an den Assistenten und Hauptaktion. Zehn Rollen: CEO, CFO, COO, CIO, Vertrieb, Innendienst, Disposition, Kundenservice, Servicepartner, Transformation.
- **Drei Ebenen**, über Vorgänge und Navigation verbunden:
  - Geschäftsbetrieb: Inbox, Aufträge, Kunde 360, Rechnung, Stammdaten, App
  - Intelligence: KI-Agenten und Wissen, IT-Betrieb, Protokoll
  - Strategie und Transformation: Business Value, Transformation Control Center, SAP-Übergang, Z-Code, TCO, Architektur
- **Gemeinsamer Zustand:** Alle Cockpits lesen dieselben Engine-Daten (`loadData`). Eine Aktion in einer Rolle ist in allen anderen sichtbar. Der gewählte Vorgang bleibt beim Rollenwechsel in der Kontextleiste.

## 3. Funktionszuordnung (Regression)

| Bestehende Funktion | Neuer Ort | Funktion | Test |
|---|---|---|---|
| Startseite „Was ist STEGARC?“ | Entdecken → STEGARC im Überblick (`#start`) | erhalten | Browser: lädt, Prozessfluss klickbar |
| Business Cases, Angebot, Annahme per Link | Geschäftsbetrieb → Anfragen und Angebote; Vertriebs-Cockpit mit Schnellaktionen | erhalten und erweitert | pytest Fälle 1–4; Browser |
| Inbox über alle Systeme, Copilot | Arbeitsplatz → Inbox | erhalten | Browser |
| Prozessboard | Geschäftsbetrieb → Aufträge | erhalten | Browser |
| Rechnung, Zahlung, Mahnlauf, Demo-Uhr | Geschäftsbetrieb → Rechnung und Zahlung; CFO-Cockpit | erhalten | pytest; Browser |
| Ablöse-Cockpit, Szenarien, Abgleich, Umschaltregeln | Transformation Control Center; Szenario in der oberen Leiste | erhalten | pytest Fall 3; Browser |
| SAP-Übergang, Extraktoren, Wissensstand | Strategie → SAP-Übergang und Daten | erhalten | pytest `test_sapwissen` |
| Betrieb und Sicherheit, Snowflake | Intelligence → IT-Betrieb und Sicherheit; CIO-Cockpit | erhalten | pytest Monitoring |
| Minol-KI, Wissensbasis, Agenten | Intelligence → KI-Agenten und Wissen; Assistent | erhalten | pytest `test_wissen`, `test_agents` |
| Protokoll, Digital-Access-Kennzahl | Intelligence → Protokoll | erhalten | Browser |
| Kosten 10 Jahre | Strategie → TCO 10 Jahre; Werte in Business Value und Cockpits | erhalten, gleiche Rechnung | Browser: Werte identisch |
| Z-Code-Analyse | Strategie → Z-Code-Analyse | erhalten | pytest |
| Stammdaten | Geschäftsbetrieb → Stammdaten | erhalten | Browser |
| Servicepartner-App (offline) | Servicepartner-Cockpit, Link in der Navigation | unverändert | Browser: lädt ohne Fehler |
| Beispieltag | Befehlspalette, automatisch bei leerem Cockpit | erhalten | Browser |

**Neu:**
- Cockpits je Rolle
- Business Value mit Szenarienvergleich
- Architektur-Explorer
- Kunde 360 (`/api/customers`, `/api/customers/{id}`)
- Befehlspalette
- Benachrichtigungszentrum
- Assistent im Kontext
- Mehrwert-Einblendung
- Geführte Präsentation über zehn Rollen an einem Vorgang
- Transformation Map mit Statuslogik

## 4. Datenintegrität

Jede Kennzahl trägt eine Kennzeichnung:
- **simuliert:** aus den Vorgängen der Demo
- **berechnet:** aus Daten und Regeln abgeleitet
- **Modell:** Kostenmodell, Best bis Worst Case
- **Annahme:** konfigurierbar, keine Ist-Zahl

Unter „Berechnung“ steht die Grundlage. Ist-Zahlen von Brunata Minol gibt es nicht. „Bis 7 Systeme je Vorgang“ ist als Aussage aus dem Erstgespräch markiert.

Der Assistent ist regelbasiert und als solcher gekennzeichnet. Ein Sprachmodell ist nicht angebunden; optional ginge das über Ollama oder eine API, auf GitHub Pages aber nicht.

Die Rollenwahl ist als Demonstration gekennzeichnet, nicht als Zugriffskontrolle.

Die Statuslogik der Transformation Map wird aus Modus, Abgleich und Wissensstand abgeleitet:

| Status | Bedingung |
|---|---|
| Legacy | Ausgangslage |
| Analysiert | Wissensstand ≥ 1 |
| Experience Layer | Szenario nicht „Heute“ |
| Parallelbetrieb | Modus parallel |
| Validiert | parallel gelaufen, ohne offene Abweichung |
| Migriert | Modus STEGARC |
| Abgeschaltet | Modus STEGARC und Wissen vollständig kartiert |

## 5. Tests (tatsächlich ausgeführt)

- **pytest:** 10 von 10 bestanden. Abgedeckt sind die vier Business Cases mit Varianten, die Montageregeln, die Idempotenz der Synchronisierung, Monitoring und Snowflake, Wissensbasis, Agenten und SAP-Wissen.
- **Playwright (Chromium), Browser-Engine wie auf GitHub Pages:**
  - alle zehn Rollen-Cockpits, Business Value, Architektur, Kunde 360, SAP-Übergang, Control Center, KI
  - Befehlspalette mit Tastatur, Benachrichtigungen, Assistent mit Rollenfrage, Mehrwert-Einblendung, Entdecken-Modus
  - geführte Präsentation über alle 10 Schritte: Vorgang MO-48302 bleibt in der Kontextleiste
  - Servicepartner-App
  - Ergebnis: keine Skriptfehler
- **Breiten 1920, 2560, 1440, 1280, 1024, 768, 390:** kein horizontales Scrollen der Seite.
- **Lighthouse 12.2.1, lokal, Chromium headless:**

  | | Performance | Accessibility | Best Practices | SEO |
  |---|---|---|---|---|
  | Desktop | 67 | 100 | 81 | 100 |
  | Mobil | 64 | 98 | 82 | 100 |

  Performance und Best Practices begrenzt die Python-Engine im Browser (Pyodide). Die Total Blocking Time lag bei 3,3 s (Desktop) und 12,1 s (Mobil). Dazu kommt ein Hinweis zu `SharedArrayBuffer` aus Pyodide. Mit Server-Betrieb (`start.sh`) entfällt das; dort nicht gemessen.
- **Nicht ausgeführt:** Safari, Firefox und Edge (nicht verfügbar), Screenreader-Test, Lighthouse auf github.io.

## 6. Bewertung aus Kundensicht (Selbstprüfung)

Die Selbstprüfung ist eingeschränkt, weil sie von demselben System stammt, das gebaut hat.

| Perspektive | Wert | Begründung |
|---|---|---|
| CEO | 80 | Das Lagebild wird aus Daten erzeugt, der Entscheidungsbedarf hat Handlungen, Value ist getrennt nach nachgewiesen, erwartet und angenommen. Es fehlt eine Umsatzhistorie für Trends. |
| CFO | 75 | Forderungen bis zum Auftrag nachvollziehbar, Annahmen sichtbar. DSO aus echten Zahldaten und Prozesskosten fehlen. |
| COO | 80 | Wertschöpfungskette mit Drilldown, Engpass und Eskalationen. Durchlaufzeiten sind erst nach Abschlüssen aussagekräftig. |
| CIO | 75 | Architektur anklickbar mit System of Record und Status. Datenflüsse sind schematisch. |
| Endanwender | 80 | Aufgaben je Rolle oben, Suche über alles. Fachseiten innen noch im alten Aufbau. |
| Kundenerlebnis | 80 | Wirkt wie ein System, nicht wie eine Präsentation. Präsentationsmodus führt einen Vorgang durch alle Rollen. |

## 7. Offene Punkte

- Inbox, Rechnung, Control Center und Stammdaten sind innen noch im alten Aufbau. Sie haben jetzt Hülle, Karten und Kontext, aber keine Filter- und Spaltenauswahl.
- Für Trends gibt es keine Historie, weil die Demo nur einen Tag abbildet. Trendpfeile fehlen deshalb bewusst.
- „MINOL ONE“ als Designoption ist nicht umgesetzt.
- Geografische Ansicht der Disposition fehlt (keine Koordinaten in den Daten).

## 8. Deployment

GitHub Pages liest den Branch `main`. Der Umbau liegt auf `ux-enterprise`; `main` bleibt unverändert, bis er freigegeben ist.

```
git checkout main && git merge --ff-only ux-enterprise && git push origin main   # Freigabe
git revert <commit>                                                             # Rückweg
```

Lokal: `./start.sh` (Server) oder `python3 -m http.server` und `static/index.html?browser=1` (Browser-Engine).

## 9. Changelog

- App-Hülle mit Arbeiten/Entdecken, Befehlspalette, Szenarioauswahl, Benachrichtigungen, Systemstatus, Assistent, Kontextleiste
- Rollen-Engine mit zehn Rollen und eigenen Cockpit-Layouts
- Business Value, Architektur-Explorer, Kunde 360
- Transformation Map mit Statuslogik
- Mehrwert-Einblendung, geführte Präsentation
- Designsystem mit Tokens und WCAG-Kontrasten
- Kennzeichnung jeder Kennzahl
- `app.js` läuft jetzt ohne Block-Kapselung, damit `experience.js` die Engine-Helfer nutzt
