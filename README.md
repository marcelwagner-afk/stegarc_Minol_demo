# STEGARC für Brunata Minol (Prototyp)

STEGARC ist eine KI-native Enterprise-Plattform: zuerst eine Oberfläche über allen bestehenden Systemen (Experience Layer), dann wechselt Prozess für Prozess in die STEGARC-Engine, bis STEGARC das eigene ERP ist. Diese Demo zeigt das am Montageprozess von Brunata Minol: Startseite „Was ist STEGARC?“, Inbox über alle Systeme, Ablöse-Cockpit, Protokoll mit Zugriffswegen und Beispielkosten sowie ein Business Case mit Worst und Best Case.

Funktionaler Prototyp für das Folgegespräch mit Brunata Minol am 21.12.2026.
Alle Stammdaten (Servicepartner, Lager, Objekte, Aufträge) sind **synthetisch**. Gestaltung, Logo und Produktnamen (minometer M8 radio, minocal C5, minoprotect 4 radio, Minol Connect) nach minol.de, nur für die Präsentation bei Brunata Minol.

## Was funktioniert

| Bereich | Funktion |
|---|---|
| **Portal** | Anfrage mit Pflichtprüfung der Objektangaben anlegen, Angebot annehmen |
| **Montageprozess (9 Schritte)** | Annahme legt Kundenauftrag und Serviceauftrag in SAP an, Materialprüfung über alle Lager mit Umlagerungsvorschlag, regelbasierte Partnerwahl (Region, Kapazität, Qualität, Gewerbezertifikat), Annahme und Terminvorschlag durch den Partner, Terminbestätigung per Kundenlink, Montage, Vollständigkeitsprüfung, Rückmeldung an S/4HANA Service |
| **Arbeitsplatz** | Rollen Disposition, Kundenservice, Leitung; Arbeitsliste mit Herkunftssystemen, Vorgangsakte mit Verlauf, Kennzahlen, Montage-Board, Copilot |
| **Techniker-App** (`/mobil`) | Installierbar auf dem iPhone (Teilen → Zum Home-Bildschirm), offline nutzbar mit Warteschlange und idempotenter Synchronisierung, Gerätescan per Tastatur, Bluetooth-Scanner oder Kamera (Chrome/Android), Fotos je Einheit, Unterschrift, Abschluss nur bei Vollständigkeit |
| **Z-Code-Analyse** | ABAP einfügen → Tabellenzugriffe, Bedingungen, Abhängigkeiten, Befunde (Clean-Core-Verstöße, veraltete Tabellen, Altfälle) und Empfehlung: Standard, Clean-Core-Erweiterung, eigene Plattform oder Stilllegen |
| **Microsoft 365** | Teams-App-Paket mit zwei persönlichen Tabs (Cockpit, Techniker), läuft auch in Outlook und M365 |

## STEGARC: Ablöse-Cockpit

Die Plattform zeigt, wie Minol Prozess für Prozess aus SAP auf STEGARC wechselt, ohne dass sich die Oberfläche ändert:

- **System of Record je Prozess:** Kundenauftrag, Montageauftrag, Material, Servicepartnerwahl, Termin und Rückmeldung laufen wahlweise in SAP, im Parallelbetrieb oder in STEGARC. Faktura und Finanzbuchhaltung bleiben in SAP.
- **Parallelbetrieb mit Abstimmung:** STEGARC rechnet mit, jede Abweichung wird protokolliert. Beispiel: Das nachgebildete Z-Programm `Z_MONT_PARTNER_SEL` wählt einen ausgelasteten Servicepartner, STEGARC einen mit freier Kapazität.
- **Umschaltregeln:** auf STEGARC nur aus dem Parallelbetrieb und ohne offene Abweichung; Rückweg auf SAP jederzeit; Abhängigkeiten zwischen den Belegen werden geprüft.
- **Szenarien:** Heute, Experience Layer, Entkoppeln, Clean Core und Zielbild setzen alle Prozesse auf einmal.
- **Belege:** Je nach Modus entstehen SAP-Belege, STEGARC-Belege (KA-…, MA-…) oder beide. Die Vorgangsakte zeigt für jeden Schritt, welches System ihn ausgeführt hat.

Begriffe und Regeln entsprechen dem Ablöse-Cockpit der STEGARC Suite.

## Starten (Mac)

```bash
./start.sh
```
Arbeitsplatz: http://localhost:8000 · Techniker-App: http://<IP-des-Macs>:8000/mobil

Daten zurücksetzen: `curl -X POST localhost:8000/api/admin/reset` · Tests: `pytest -q`

## Konfiguration (Umgebungsvariablen)

| Variable | Wirkung |
|---|---|
| `SAP_BASE_URL`, `SAP_USER`, `SAP_PASSWORD` | statt SAP-Mock ein echtes S/4HANA über die Standard-OData-APIs (Kundenauftrag, Serviceauftrag, Umlagerung, Servicerückmeldung). Feldzuordnung in `app/sap.py` mit Minols Customizing abgleichen |
| `SAP_SO_TYPE`, `SAP_SALES_ORG`, `SAP_SVO_TYPE` | Auftragsarten und Verkaufsorganisation |
| `OLLAMA_URL`, `OLLAMA_MODEL` | lokales Sprachmodell für Copilot und Z-Code-Fachregeln (Code bleibt im Haus) |
| `ANTHROPIC_API_KEY` | alternativ Claude über die API |
| `APP_TOKEN` | Zugangsschutz, wenn die App im Netz erreichbar ist (`?token=…` an die URL hängen) |
| `MINOL_DB` | Pfad der SQLite-Datenbank |

Ohne Sprachmodell arbeiten Copilot und Z-Code-Analyse regelbasiert.

## In Teams und Outlook einbinden

1. App per HTTPS erreichbar machen (z. B. Azure App Service; für einen Test ein Tunnel wie `cloudflared tunnel --url localhost:8000`)
2. `python teams/build_teams_app.py https://<adresse>`
3. In Teams: Apps → Apps verwalten → App hochladen → `teams/minol-cockpit.zip`

## Architektur

```
Portal ─┐                    ┌─ S/4HANA (Kundenauftrag, Umlagerung)      app/sap.py
Arbeitsplatz (Teams/Web) ─┼─ FastAPI ─ Workflow-Regeln ─┼─ S/4HANA Service (Auftrag, Rückmeldung)  Mock ↔ OData
Techniker-App (PWA) ──────┘   app/workflow.py  SQLite   └─ Sprachmodell (optional)               app/llm.py
```
Die Fachregeln (Materialwahl, Partnerscore, Vollständigkeit) stehen lesbar in `app/workflow.py`. Das ist der Gegenentwurf zu Logik in Z-Programmen.

## Bewusste Grenzen des Prototyps

- Anmeldung über Rollenwahl, nicht über Entra ID (vorbereitet über `x-user`, für den PoC per MSAL ergänzen)
- SAP-Echtanbindung ist als Gerüst implementiert, aber nicht gegen ein System getestet
- Dynamics 365, Zendesk und Snowflake erscheinen als Herkunft im Arbeitsplatz, sind aber noch nicht angebunden
- SQLite für wenige gleichzeitige Nutzer; für den PoC PostgreSQL
