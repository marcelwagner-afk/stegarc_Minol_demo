"""English counterpart of the Minol knowledge base.

Keyed by the German title. Used two ways: the search also matches English questions
against these fields, and tools/build_i18n.py turns them into DE→EN pairs for the
English interface, so an answer shows in the language the user has chosen.
"""

KNOW_EN = {
    "Bonitätsprüfung bei Neukunden": ("Credit check for new customers",
        "A score from 650 is approved, for existing customers from 600. New customers with a score of 600 to 649 are only approved with SEPA direct debit. Below that the back office decides: approval with a direct-debit condition or rejection.",
        "credit rating score credit check new customer direct debit approval limit"),
    "Auswahl des Servicepartners": ("Service partner selection",
        "The partner is rated by quality (50 %), free capacity (35 %) and region (15 %). Only partners with a DIN 14676 specialist may be used for smoke alarms; the old Z program does not check this.",
        "partner service partner selection dispatch capacity region smoke alarm din specialist qualified install"),
    "Gutschrift an Servicepartner": ("Credit note to service partners",
        "The partner receives 70 % of the installation price per installed device plus €12 travel per visit. The credit note is posted in SAP FI.",
        "credit note partner remuneration pay installation price travel fi"),
    "Mieter nicht angetroffen": ("Tenant not at home",
        "If a tenant is not at home, a follow-up appointment is created and charged as item FT. If the tenant refuses or installation is not possible, a request for access goes to property management; consumption is estimated according to the HKVO.",
        "tenant not at home absent away follow-up appointment refused access estimate hkvo"),
    "Mehrmenge vor Ort": ("Extra quantity on site",
        "Additional devices beyond the plan are only recorded with a reason (for example an additional radiator or a remote sensor) and charged afterwards.",
        "extra quantity additional device radiator remote sensor charge"),
    "Fußbodenheizung": ("Underfloor heating",
        "Heat cost allocators do not work with underfloor heating. Instead of HCAs, one heat meter (Minocal C5 B.One) is planned per flat.",
        "underfloor heating floor heat cost allocator hca heat meter minocal new build"),
    "Rücklastschrift": ("Returned direct debit",
        "For a returned direct debit the bank fee of €8.50 is passed on and payment is switched to bank transfer within 7 days.",
        "returned debit direct debit bank fee payment transfer chargeback"),
    "Mahnwesen": ("Dunning",
        "Dunning level 1 from 7 days overdue, dunning level 2 from 21 days with a €5 dunning fee.",
        "dunning reminder level overdue fee payment late"),
    "Funkpflicht": ("Radio mandate",
        "Devices that cannot be read remotely must be retrofitted to radio by 31.12.2026. Without a gateway the radio check on site fails; rework is then needed.",
        "radio mandate retrofit remote reading deadline hkvo 2026 gateway radio check"),
    "Eichfristen": ("Calibration periods",
        "Cold water meters 6 years, hot water meters 5 years, heat meters 5 years. The calibration exchange is triggered from the device inventory before expiry.",
        "calibration period exchange water meter heat meter years device inventory recalibration"),
    "Rauchwarnmelder-Wartung": ("Smoke alarm maintenance",
        "Annual inspection, for Minoprotect 4 radio by remote radio inspection. Installation only by a certified specialist.",
        "smoke alarm maintenance inspection remote minoprotect din certified"),
    "E-Rechnung": ("E-invoice",
        "Mandatory from 01.01.2027 for companies with more than €800,000 turnover in the previous year. STEGARC generates XRechnung.",
        "e-invoice electronic invoice xrechnung invoice 2027 mandatory"),
    "Legionellenprüfung": ("Legionella testing",
        "Every three years in affected buildings.",
        "legionella drinking water testing"),
    "Altbau mit verkleideten Heizkörpern": ("Old buildings with covered radiators",
        "With covered radiators, plan remote sensors straight away and allow more time for the appointment, otherwise a second visit follows.",
        "old building covered radiator remote sensor appointment time experience"),
    "Termine in Wohnanlagen": ("Appointments in residential complexes",
        "A notice at least two weeks ahead and early-evening appointments clearly reduce the “not at home” rate.",
        "appointment residential complex notice not at home evening experience dispatch"),
}

SAP_EN = {
    "vertrieb": ("Prices come from the condition technique: a pricing procedure defines which condition types (price, surcharge, discount) apply in which order. Access sequences search for the valid condition record from specific to general, e.g. first customer-specific, then by price list. Output determination decides whether and how a quote is issued.",
                 "Condition records with validity, procedure and access sequences become pricing rules in STEGARC. The installation surcharges from Z_SD_PREISFINDUNG_MONT become a readable rule.",
                 "price pricing condition type quote surcharge discount"),
    "kundenauftrag": ("Copy control defines which document type may be copied into which follow-on document, which data goes with it and when a quote counts as completed. The item category determines whether and how an item is invoiced. The incompletion procedure holds documents until mandatory data is present. Document flow links quote, order, service order and invoice.",
                      "Copy rules and mandatory fields become transition rules in STEGARC. Document flow is adopted as a graph so old transactions remain fully traceable.",
                      "copy control order item category document flow incomplete contract"),
    "pruefung": ("Credit management assigns every customer to a risk class. Each risk class and transaction type has its own check rules: open items plus open orders against the credit limit, plus dunning level and the age of the oldest open item. The result is a warning, an error or a delivery block. A clerk releases blocked orders, or a periodic run re-checks them.",
                 "Risk classes, limits and check criteria. The score threshold from Z_SD_KREDITPRUEF and the block become one rule with approval by the back office; the periodic re-check run becomes an agent.",
                 "credit credit limit credit management risk class block blocked delivery block rating approval"),
    "serviceauftrag": ("The order type controls number range, status profile, costing and billing. The status profile defines which statuses an order may pass through and which transactions a status allows or blocks. The notification records the cause, the order plans the work.",
                       "Order types and user statuses become the statuses in STEGARC, every allowed status sequence a transition rule. Z_SVO_STATUS is no longer needed.",
                       "service order order type status profile notification"),
    "disposition": ("Work centres carry capacities; scheduling calculates dates from duration and capacity. Transfers between warehouses run via movement types, which update stock and accounting in one step.",
                    "Service partner capacities, scheduling parameters and the transfer rule from Z_MAT_UMLAGERUNG. SAP keeps posting the goods movement itself as long as stock is managed there.",
                    "capacity scheduling transfer movement type warehouse stock"),
    "rueckmeldung": ("The confirmation posts actual work and dates to the order. The final confirmation closes the operation and can clear open reservations; a deviation check warns about extra work. Via the serial number profile every device becomes an equipment with its own history. Measuring points and counters hold meter readings and are the basis for performance-based maintenance.",
                     "Confirmation parameters per order type, serial number profiles, measuring points and counters. This way STEGARC knows every device with its location, meter reading and history.",
                     "confirmation final confirmation serial number equipment measuring point counter meter reading device"),
    "faktura": ("Billing takes quantities and prices from the preceding document and posts revenue to financial accounting and controlling at the same time. The revenue account is derived from the customer's account assignment group, the material's account assignment group and the condition's account key.",
                "Billing types, order → invoice copy rules and revenue account determination as a table. STEGARC creates the invoice and hands the posting with the same account to SAP FI.",
                "billing invoice revenue revenue account account determination posting"),
    "nachsorge": ("A maintenance plan generates a call object when due: notification, order or service entry sheet for subcontractors. Strategies define the cycles; the completion date can determine the next scheduling. Change documents record who triggered which call.",
                  "Maintenance plans with cycles and completion dates become deadlines in STEGARC: calibration exchange, smoke alarm inspection, legionella testing.",
                  "maintenance plan maintenance cycle due calibration exchange deadline"),
    "finanzen": ("All postings land in the Universal Journal. The dunning procedure governs dunning levels, intervals, grace days and fees. The payment program collects SEPA direct debits and clears open items.",
                 "In SAP FI until full replacement. For the move: chart of accounts, dunning procedure and payment run as rules, balance carry-over at the cut-off date and a parallel run with reconciliation per document.",
                 "dunning dunning procedure payment program direct debit sepa universal journal open items general ledger"),
    "messdaten": ("Meter readings are posted as measurement documents to measuring points. Plausibility checks and substitute values often sit in custom logic.",
                  "Plausibility rules, the substitute value method under § 9a HeizkostenV and the device-to-unit assignment.",
                  "reading remote reading meter value meter reading plausibility substitute value estimate radio"),
    "uvi": ("The monthly information to users is built from the radio values and sent via portal or app.",
            "Content under § 6a HeizkostenV (month, previous month, same month last year, average user) and delivery channels per user.",
            "consumption information monthly tenant user app"),
    "abrechnung": ("The heating and hot water cost statement allocates costs by allocation key; assumption: done today with Z programs.",
                   "Allocation key, hot water share, CO2 tier model, special cases (tenant change, vacancy) and forms.",
                   "heating cost statement billing hot water allocation key co2 tier model base costs consumption costs"),
    "einkauf": ("Requirements planning creates purchase proposals from the reorder point; the goods receipt posts quantity and value.",
                "Reorder points per warehouse, supplier conditions and account determination for the goods receipt.",
                "purchasing purchase order goods receipt reorder point supplier"),
}

SOURCES_EN = {
    "Regel aus Z-Programm": "Rule from Z program", "Prozessregel": "Process rule", "Vorschrift": "Regulation",
    "Erfahrungswissen": "Experience knowledge", "SAP-Standard": "SAP standard",
    "Heizkostenverordnung": "Heating Costs Ordinance", "Mess- und Eichrecht": "Measurement and calibration law",
    "Wachstumschancengesetz": "Growth Opportunities Act", "Trinkwasserverordnung": "Drinking Water Ordinance",
    "Außendienst-Interview (Beispiel)": "Field service interview (example)", "Disposition-Interview (Beispiel)": "Dispatch interview (example)",
    "SAP S/4HANA Standard": "SAP S/4HANA standard",
}

NO_ANSWER_EN = "There is nothing on this in the Minol knowledge base yet. The question is reported to the business unit as a knowledge gap."


def pairs():
    """DE→EN pairs for the English interface."""
    from .wissen import KNOW
    from .transition import PROCESSES
    out = {}
    base = {t: v for t, v in KNOW_EN.items()}
    for title, source, kind, text, _ in KNOW:
        if title in base:
            out[title] = base[title][0]
            out[text] = base[title][1]
        if source in SOURCES_EN:
            out[source] = SOURCES_EN[source]
        if kind in SOURCES_EN:
            out[kind] = SOURCES_EN[kind]
    from .sapwissen import LOGIC
    for p, (a, b) in LOGIC.items():
        ea, eb, _ = SAP_EN[p]
        out[a], out[b] = ea, eb
        out[f"{a} Für STEGARC: {b}"] = f"{ea} For STEGARC: {eb}"
    return out
