"""HTTP-Server der STEGARC-Engine (lokal oder im Rechenzentrum).

Alle fachlichen Routen stehen in app/api.py und laufen identisch im Browser (Pyodide).
"""
import os

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, RedirectResponse, Response, FileResponse
from fastapi.staticfiles import StaticFiles

from . import api, db

ROOT = os.path.join(os.path.dirname(__file__), "..")
app = FastAPI(title="STEGARC für Brunata Minol (Prototyp)", version="0.3")
db.init()


@app.middleware("http")
async def token_guard(request: Request, call_next):
    """Optionaler Schutz: APP_TOKEN setzen, dann ?token=… oder Header X-Token."""
    tok = os.environ.get("APP_TOKEN")
    if tok and request.url.path.startswith("/api") and request.url.path not in ("/api/confirm", "/api/quote-link"):
        if (request.headers.get("x-token") or request.query_params.get("token")) != tok:
            return JSONResponse({"error": "Zugang verweigert"}, status_code=401)
    return await call_next(request)


@app.api_route("/api/{path:path}", methods=["GET", "POST"])
async def any_api(path: str, request: Request):
    body = {}
    if request.method == "POST":
        try:
            body = await request.json()
        except Exception:
            body = {}
    status, data = api.dispatch(request.method, "/api/" + path, dict(request.query_params), body,
                                request.headers.get("x-user") or "Anwender")
    return JSONResponse(data, status_code=status)


@app.get("/ledger.csv")
def ledger_csv():
    import csv, io
    status, data = api.dispatch("GET", "/api/ledger", {"limit": 100000})
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";")
    w.writerow(["Zeit", "Auftrag", "Schritt", "Person", "System", "Zugriffsweg", "Aktion"])
    for r in reversed(data["rows"]):
        w.writerow([r["ts"], r["order_id"], r["step"], r["actor"], r["system"], r["path"], r["text"]])
    return Response(buf.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": "attachment; filename=stegarc-protokoll.csv"})


@app.get("/")
def home():
    return RedirectResponse("/static/index.html")


@app.get("/mobil")
def mobile():
    return RedirectResponse("/static/mobile.html")


@app.get("/sw.js")
def sw():
    return FileResponse(os.path.join(ROOT, "static", "sw.js"), media_type="application/javascript")


app.mount("/static", StaticFiles(directory=os.path.join(ROOT, "static")), name="static")
app.mount("/app", StaticFiles(directory=os.path.join(ROOT, "app")), name="app")
app.mount("/teams", StaticFiles(directory=os.path.join(ROOT, "teams")), name="teams")
