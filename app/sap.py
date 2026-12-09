"""SAP-Anbindung über einen austauschbaren Adapter.

MockSAP  : schreibt in die sap_*-Tabellen der lokalen Datenbank und ist zusätzlich
           als OData-ähnliche Schnittstelle unter /sap/opu/odata/... erreichbar.
ODataSAP : spricht ein echtes S/4HANA über die Standard-APIs an
           (API_SALES_ORDER_SRV, API_SERVICE_ORDER_SRV/…, Material-Umlagerung).
           Aktiv, sobald SAP_BASE_URL gesetzt ist. Die Feldzuordnung ist bewusst
           schmal gehalten und muss mit Minols Customizing abgeglichen werden.
"""
import json
import os
import random

from . import db


class SAPError(Exception):
    pass


class MockSAP:
    name = "SAP S/4HANA (simuliert)"

    def create_sales_order(self, con, customer: str, items: list) -> str:
        so = f"45{random.randint(10_000_000, 99_999_999)}"
        con.execute("INSERT INTO sap_sales_orders VALUES(?,?,?,?)", (so, customer, json.dumps(items), db.now()))
        return so

    def create_service_order(self, con, sales_order: str) -> str:
        sv = f"SV-{random.randint(70000, 79999)}"
        con.execute("INSERT INTO sap_service_orders VALUES(?,?,?,?,?)", (sv, sales_order, "REL", db.now(), None))
        return sv

    def transfer_stock(self, con, material: str, qty: int, from_wh: str, to_wh: str):
        con.execute("INSERT INTO sap_stock_transfers(material,qty,from_wh,to_wh,created_at) VALUES(?,?,?,?,?)",
                    (material, qty, from_wh, to_wh, db.now()))

    def post_confirmation(self, con, service_order: str, payload: dict):
        if not db.row(con, "SELECT id FROM sap_service_orders WHERE id=?", service_order):
            raise SAPError(f"Serviceauftrag {service_order} unbekannt")
        con.execute("INSERT INTO sap_confirmations(service_order,payload,created_at) VALUES(?,?,?)",
                    (service_order, json.dumps(payload), db.now()))
        con.execute("UPDATE sap_service_orders SET status='CNF', confirmed_at=? WHERE id=?", (db.now(), service_order))

    def post_fi(self, con, kind, ref, amount) -> str:
        doc = f"{'14' if 'Kreditor' in kind else '18'}{random.randint(10_000_000, 99_999_999)}"
        con.execute("INSERT INTO sap_fi VALUES(?,?,?,?,?)", (doc, kind, ref, amount, db.now()))
        return doc

    def post_billing(self, con, order_id, sales_order, devices) -> str:
        bill = f"90{random.randint(100_000, 999_999)}"
        con.execute("INSERT INTO sap_billing VALUES(?,?,?,?,?)", (bill, order_id, sales_order, devices, db.now()))
        return bill


class ODataSAP:
    """Gerüst für das echte System. Pfade entsprechen den SAP-Standard-APIs."""
    name = "S/4HANA OData"

    def __init__(self):
        self.base = os.environ["SAP_BASE_URL"].rstrip("/")
        import httpx
        self.client = httpx.Client(auth=(os.environ.get("SAP_USER", ""), os.environ.get("SAP_PASSWORD", "")),
                                   timeout=30, verify=os.environ.get("SAP_VERIFY_TLS", "1") == "1")

    def _csrf(self, path):
        r = self.client.get(self.base + path, headers={"x-csrf-token": "fetch"})
        return r.headers.get("x-csrf-token", "")

    def _post(self, path, body):
        tok = self._csrf(path)
        r = self.client.post(self.base + path, json=body,
                             headers={"x-csrf-token": tok, "Accept": "application/json"})
        if r.status_code >= 300:
            raise SAPError(f"{path}: {r.status_code} {r.text[:300]}")
        return r.json().get("d", {})

    def create_sales_order(self, con, customer, items):
        body = {
            "SalesOrderType": os.environ.get("SAP_SO_TYPE", "OR"),
            "SalesOrganization": os.environ.get("SAP_SALES_ORG", "1000"),
            "DistributionChannel": "10", "OrganizationDivision": "00",
            "SoldToParty": customer,
            "to_Item": [{"Material": i["material"], "RequestedQuantity": str(i["qty"])} for i in items],
        }
        return self._post("/sap/opu/odata/sap/API_SALES_ORDER_SRV/A_SalesOrder", body).get("SalesOrder")

    def create_service_order(self, con, sales_order):
        body = {"ServiceOrderType": os.environ.get("SAP_SVO_TYPE", "SVO1"), "ReferenceSalesOrder": sales_order}
        return self._post("/sap/opu/odata/sap/API_SERVICE_ORDER_SRV/A_ServiceOrder", body).get("ServiceOrder")

    def transfer_stock(self, con, material, qty, from_wh, to_wh):
        body = {"GoodsMovementCode": "04", "to_MaterialDocumentItem": [{
            "Material": material, "QuantityInEntryUnit": str(qty), "GoodsMovementType": "311",
            "StorageLocation": from_wh, "IssuingOrReceivingStorageLoc": to_wh}]}
        self._post("/sap/opu/odata/sap/API_MATERIAL_DOCUMENT_SRV/A_MaterialDocumentHeader", body)

    def post_confirmation(self, con, service_order, payload):
        body = {"ServiceOrder": service_order, "ServiceConfirmationType": "SVC1",
                "ServiceConfirmationDescription": f"Montage {payload.get('order')}",
                "YY1_DeviceList_SDH": json.dumps(payload.get("devices", []))[:1000]}
        self._post("/sap/opu/odata/sap/API_SERVICE_CONFIRMATION_SRV/A_ServiceConfirmation", body)


def _odata_billing(self, con, order_id, sales_order, devices):
    body = {"SDDocument": sales_order, "BillingDocumentType": os.environ.get("SAP_BILL_TYPE", "F2"),
            "YY1_STEGARC_Order_BDH": order_id}
    d = self._post("/sap/opu/odata/sap/API_BILLING_DOCUMENT_REQUEST_SRV/A_BillingDocumentRequest", body)
    return d.get("BillingDocumentRequest", "")


ODataSAP.post_billing = _odata_billing


def _odata_fi(self, con, kind, ref, amount):
    """FI-Buchungen laufen im echten System über die Journal-Entry-API (SOAP/OData je nach Release)."""
    d = self._post("/sap/opu/odata/sap/API_JOURNALENTRY_SRV/JournalEntry",
                   {"DocumentReferenceID": ref, "DocumentHeaderText": kind, "Amount": str(amount)})
    return d.get("AccountingDocument", "")


ODataSAP.post_fi = _odata_fi


def adapter():
    return ODataSAP() if os.environ.get("SAP_BASE_URL") else MockSAP()
