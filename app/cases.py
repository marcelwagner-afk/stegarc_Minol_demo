"""Business Cases von Brunata Minol, abgeleitet aus den Leistungen auf minol.de.

Jeder Case läuft durch dieselben 12 Schritte (Anfrage bis Folgeprozesse), unterscheidet
sich aber in Abrechnungsmodell, Prüfungen, Anforderungen an den Servicepartner und
Folgeprozessen. Mengen sind je Nutzeinheit geplant ("per_unit") oder je Gebäude ("qty").
"""

CASES = {
    "umruestung": {
        "title": "Funkumrüstung vor dem 31.12.2026",
        "short": "Funkumrüstung",
        "customer": "K-1001", "property": "O-1001", "seed_lead": "L-5001",
        "source": "Minol direct Kundenportal",
        "billing": "kauf", "maintenance": True,
        "items": [{"material": "HKV", "per_unit": 3}, {"material": "WZK", "per_unit": 1}, {"material": "WZW", "per_unit": 1}],
        "why": "HKVO: Nicht fernablesbare Geräte dürfen ab 2027 nicht mehr verwendet werden. Bestandskunde rüstet 14 Wohnungen um.",
        "billing_text": "Kauf der Geräte, Montage einmalig, Wartungsvertrag jährlich",
        "variants": ["Gebäude ohne Funkabdeckung: Gateway muss ergänzt werden", "Mieter nicht angetroffen: Folgetermin, berechenbar",
                     "Zusätzlicher Heizkörper vor Ort: Mehrmenge", "Verkleideter Heizkörper: Fernfühler",
                     "Gerät bei Montage defekt: Tausch", "Gerät sendet nicht: Nacharbeit bei der Funkabnahme",
                     "Frist 31.12.2026: Priorität dringend"],
    },
    "neubau": {
        "title": "Erstausstattung Neubau im Mietservice",
        "short": "Neubau Mietservice",
        "customer": "K-1002", "property": "O-1002", "seed_lead": "L-5002",
        "source": "Angebotsportal",
        "billing": "miete", "maintenance": True,
        "items": [{"material": "WMZ", "per_unit": 1}, {"material": "WZK", "per_unit": 1}, {"material": "WZW", "per_unit": 1},
                  {"material": "RWM", "per_unit": 3}, {"material": "GW", "qty": 1}],
        "why": "Neukunde, Neubau mit Fußbodenheizung: Wärmezähler statt Heizkostenverteiler, Geräte im Mietservice, umlagefähig.",
        "billing_text": "Miete je Gerät und Jahr inkl. Wartung und Eichtausch, Montage im Mietservice enthalten, SEPA-Lastschrift",
        "variants": ["Neukunde: Bonitätsprüfung", "Fußbodenheizung: Heizkostenverteiler technisch nicht möglich",
                     "Rauchwarnmelder: Servicepartner mit DIN-14676-Qualifikation", "Bauseits Zugang verweigert: nicht montierbar mit Duldungsschreiben",
                     "Lastschrift: Einzug zur Fälligkeit, Rücklastschrift möglich"],
    },
    "rwm": {
        "title": "B.One Rauchwarnmelderservice mit Ferninspektion",
        "short": "Rauchwarnmelderservice",
        "customer": "K-1003", "property": "O-1003", "seed_lead": "L-5003",
        "source": "Dynamics 365 Vertrieb",
        "billing": "service", "maintenance": True,
        "items": [{"material": "RWM", "per_unit": 3}],
        "why": "Gemischtes Objekt mit Gewerbe. Rauchwarnmelder im Service mit jährlicher Prüfung per Funk nach DIN 14676-1.",
        "billing_text": "Servicepauschale je Melder und Jahr (Miete und Ferninspektion), Überweisung",
        "variants": ["Bonität unter Schwelle: Freigabe mit Auflage", "Gewerbe: nur zertifizierte Servicepartner",
                     "Rauchwarnmelder: DIN-14676-Fachkraft Pflicht", "Überweisung bleibt aus: Mahnstufe 1 und 2",
                     "Folgeprozess: jährliche Ferninspektion"],
    },
    "eichtausch": {
        "title": "Eichtausch Wasserzähler im Wartungsservice",
        "short": "Eichtausch",
        "customer": "K-1004", "property": "O-1004", "seed_lead": None,
        "source": "Gerätestamm: Eichfrist 31.12.2026",
        "billing": "wartung", "maintenance": True,
        "items": [{"material": "WZK", "per_unit": 1}, {"material": "WZW", "per_unit": 1}],
        "why": "Ausgelöst aus dem Gerätestamm: Die Eichfrist von 12 Wasserzählern läuft ab. Im Wartungsvertrag ohne Zusatzkosten.",
        "billing_text": "Im Wartungsvertrag enthalten, keine Rechnung; Folgetermin bei Nichtantreffen berechenbar",
        "variants": ["Auslöser ist der Gerätestamm, nicht der Vertrieb", "Altgerät mit Seriennummer ausbauen und entsorgen",
                     "Mieter verreist: Termin verschieben", "Kostenfrei im Wartungsvertrag",
                     "Neue Eichfrist im Gerätestamm"],
    },
}

BILLING = {"kauf": "Kauf", "miete": "Mietservice", "service": "Servicevertrag", "wartung": "Wartungsvertrag"}
