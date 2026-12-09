"""Z-Code-Analyse: ABAP-Quelltext → Fachregel → Zielentscheidung.

Der Parser ist bewusst heuristisch (Regex), er braucht kein SAP-System. Er liest
Datenzugriffe, Aufrufe, Bedingungen und harte Werte und leitet daraus eine
Entscheidung ab. Mit Sprachmodell wird zusätzlich eine Fachregel in Sätzen formuliert.
"""
import re

from . import llm

SAP_STD_TABLES = {"VBAK", "VBAP", "VBPA", "LIKP", "LIPS", "MARA", "MARC", "MARD", "MAKT", "KNA1", "LFA1",
                  "EKKO", "EKPO", "BKPF", "BSEG", "ACDOCA", "AUFK", "AFKO", "AFPO", "EQUI", "IFLOT", "ILOA",
                  "CRMD_ORDERADM_H", "T001", "T001W", "ADRC", "MSEG", "MKPF", "MATDOC", "PRPS", "PROJ"}
OBSOLETE = {"BSEG": "in S/4 über ACDOCA lesen", "MKPF": "durch MATDOC ersetzt", "MSEG": "durch MATDOC ersetzt",
            "VBUK": "Statusfelder in VBAK", "VBUP": "Statusfelder in VBAP", "KONV": "durch PRCD_ELEMENTS ersetzt"}


def analyze(source: str, name: str | None = None, use_llm: bool = True) -> dict:
    src = source or ""
    up = src.upper()
    code = "\n".join(l for l in up.splitlines() if not l.strip().startswith("*") and not l.strip().startswith('"'))
    obj = name or (re.search(r"^\s*(?:REPORT|FUNCTION|METHOD|FORM|CLASS)\s+([A-Z0-9_/]+)", code, re.M) or [None, "UNBENANNT"])[1]

    local = re.compile(r"^(?:[LGM][STVR]|IT|WA|P|S)_")  # lokale Variablen, Parameter, Selektionen
    reads = sorted(t for t in set(re.findall(r"(?<!MODIFY )(?<!UPDATE )\bFROM\s+([A-Z0-9_/]+)", code)) - {"TABLE"}
                   if not local.match(t))
    writes = sorted(set(re.findall(r"\b(?:UPDATE|INSERT\s+INTO|INSERT|MODIFY|DELETE\s+FROM)\s+([A-Z0-9_/]+)", code))
                    - {"TABLE", "LINES", "ITAB"})
    calls = sorted(set(re.findall(r"CALL\s+FUNCTION\s+'([A-Z0-9_/]+)'", code)))
    bapis = [c for c in calls if c.startswith("BAPI_")]
    zcalls = [c for c in calls if c.startswith(("Z", "Y"))]
    conds = [c.strip() for c in re.findall(r"^\s*(?:IF|ELSEIF|CASE|WHEN)\s+(.+?)\.?$", code, re.M)][:25]
    literals = sorted(set(re.findall(r"'([^']{1,20})'", src)) - set(calls))[:20]
    dates = re.findall(r"'(19\d{6}|20\d{6})'", src)
    loc = len([l for l in src.splitlines() if l.strip() and not l.strip().startswith(("*", '"'))])

    ztabs = [t for t in reads + writes if t.startswith(("Z", "Y"))]
    std_writes = [t for t in writes if t in SAP_STD_TABLES]
    obsolete = {t: OBSOLETE[t] for t in reads + writes if t in OBSOLETE}
    ui = bool(re.search(r"\b(WRITE|CALL\s+SCREEN|SELECTION-SCREEN|PARAMETERS|ALV|REUSE_ALV)", code))

    findings, score = [], {"std": 0, "cc": 0, "st": 0, "ret": 0}
    if std_writes:
        findings.append(f"Schreibt direkt in SAP-Standardtabellen ({', '.join(std_writes)}): nicht Clean-Core-fähig")
        score["cc"] += 3
    if bapis:
        findings.append(f"Nutzt freigegebene Schnittstellen ({', '.join(bapis)})")
        score["cc"] += 1
    if obsolete:
        findings.append("Veraltete Tabellen: " + "; ".join(f"{k} {v}" for k, v in obsolete.items()))
        score["cc"] += 2
    if ztabs:
        findings.append(f"Eigene Tabellen ({', '.join(ztabs)}): Fachdaten außerhalb des Standards")
        score["st"] += 2
    if len(conds) >= 4:
        findings.append(f"{len(conds)} Bedingungen: ausgeprägte Entscheidungslogik, gut als Regel auslagerbar")
        score["st"] += 3
    if dates:
        findings.append(f"Harte Datumswerte ({', '.join(dates[:3])}): Hinweis auf Altfälle, Nutzung prüfen")
        score["ret"] += 3
    if ui:
        findings.append("Eigene Oberfläche/Report: durch Arbeitsplatz oder Standard-App ersetzbar")
        score["st"] += 1
        score["std"] += 1
    if not (writes or conds or zcalls) and loc < 40:
        findings.append("Wenig eigene Logik: Standardfunktion prüfen")
        score["std"] += 3
    if zcalls:
        findings.append(f"Abhängig von weiteren Z-Bausteinen: {', '.join(zcalls)}")

    labels = {"std": "SAP-Standard", "cc": "Clean-Core-Erweiterung", "st": "Eigene Plattform", "ret": "Stilllegen prüfen"}
    decision = max(score, key=score.get) if any(score.values()) else "std"
    rule = heuristic_rule(obj, reads, writes, conds, calls)
    model_text = None
    if use_llm and llm.available():
        model_text = llm.complete(
            "Du bist SAP-Architekt. Beschreibe die Fachlogik eines ABAP-Programms in 2-4 deutschen Sätzen für "
            "Fachanwender: was wird wann entschieden. Keine Codebegriffe, keine Spekulation über Unbekanntes.",
            src[:12000], 400)
    return {
        "object": obj, "loc": loc, "reads": reads, "writes": writes, "calls": calls, "conditions": conds,
        "literals": literals, "findings": findings, "score": score, "decision": decision,
        "decision_label": labels[decision], "rule": model_text or rule,
        "rule_source": "Sprachmodell" if model_text else "regelbasiert", "dependencies": sorted(set(zcalls + ztabs)),
    }


def heuristic_rule(obj, reads, writes, conds, calls):
    parts = [f"{obj}"]
    if reads:
        parts.append(f"liest {', '.join(reads[:5])}")
    if conds:
        parts.append(f"entscheidet anhand von {len(conds)} Bedingungen, z. B. „{conds[0][:80]}“")
    if writes:
        parts.append(f"schreibt in {', '.join(writes[:5])}")
    if calls:
        parts.append(f"ruft {', '.join(calls[:4])} auf")
    return ", ".join(parts) + ". Fachliche Bedeutung mit dem Fachbereich bestätigen."


SAMPLE = """REPORT Z_MONT_PARTNER_SEL.
* Partnerauswahl für Montageaufträge (synthetisches Beispiel)
PARAMETERS p_vbeln TYPE vbak-vbeln.
DATA: ls_vbak TYPE vbak, lt_part TYPE TABLE OF zmont_partner, ls_part TYPE zmont_partner.
SELECT SINGLE * FROM vbak INTO ls_vbak WHERE vbeln = p_vbeln.
SELECT * FROM zmont_partner INTO TABLE lt_part WHERE region = ls_vbak-vkbur.
LOOP AT lt_part INTO ls_part.
  IF ls_part-gewerbe_zert = space AND ls_vbak-auart = 'ZGEW'.
    CONTINUE.
  ELSEIF ls_part-kapazitaet <= ls_part-offene_auftraege.
    CONTINUE.
  ENDIF.
  IF ls_vbak-erdat < '20090101'.
    ls_part-rabatt = 5.
  ENDIF.
  CASE ls_part-qualitaet.
    WHEN 'A'. ls_part-prio = 1.
    WHEN 'B'. ls_part-prio = 2.
  ENDCASE.
  MODIFY zmont_partner FROM ls_part.
ENDLOOP.
UPDATE vbak SET zzpartner = ls_part-partner WHERE vbeln = p_vbeln.
CALL FUNCTION 'Z_MONT_NOTIFY_PARTNER' EXPORTING iv_partner = ls_part-partner.
WRITE: / 'Partner gesetzt', ls_part-partner.
"""
