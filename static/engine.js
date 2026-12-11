/* STEGARC-Engine: Server oder direkt im Browser.
   Mit Server (./start.sh) gehen Aufrufe an /api. Auf GitHub Pages oder als Datei startet die Engine
   per Pyodide im Browser; Daten bleiben in diesem Browser (IndexedDB). */
(function () {
  const params = new URLSearchParams(location.search);
  const browserMode = params.has('browser') || location.hostname.endsWith('github.io') || location.protocol === 'file:' || document.documentElement.dataset.engine === 'browser';
  const token = params.get('token') || '';
  const MODULES = ['__init__', 'db', 'cases', 'transition', 'sap', 'llm', 'wissen','wissen_en', 'agents', 'sapwissen', 'twin', 'demo', 'zcode', 'workflow', 'monitor', 'fibu', 'abrechnung', 'api'];
  const PYODIDE = 'https://cdn.jsdelivr.net/pyodide/v0.26.4/full/';
  let py = null, dispatch = null;

  function status(t) { const el = document.getElementById('engine-status'); if (el) { el.textContent = t; el.hidden = !t; } }

  async function boot() {
    if (!browserMode) return;
    status('STEGARC-Engine wird im Browser gestartet …');
    await new Promise((ok, err) => { const s = document.createElement('script'); s.src = PYODIDE + 'pyodide.js'; s.onload = ok; s.onerror = err; document.head.appendChild(s); });
    py = await loadPyodide({ indexURL: PYODIDE });
    status('Datenbank wird geladen …');
    await py.loadPackage('sqlite3');
    py.FS.mkdirTree('/home/pyodide/app'); py.FS.mkdirTree('/persist');
    try { py.FS.mount(py.FS.filesystems.IDBFS, {}, '/persist'); await new Promise(r => py.FS.syncfs(true, r)); } catch (e) { console.warn('IDBFS', e); }
    const base = new URL('../app/', document.currentScript ? document.currentScript.src : location.href);
    for (const m of MODULES) {
      const r = await fetch(new URL(m + '.py', base)); py.FS.writeFile(`/home/pyodide/app/${m}.py`, await r.text());
    }
    py.runPython(`
import os, sys, json
os.environ["MINOL_DB"] = "/persist/minol.db"
os.environ["MINOL_NO_WAL"] = "1"
sys.path.insert(0, "/home/pyodide")
from app import api
def _call(method, path, query, body, user):
    s, d = api.dispatch(method, path, json.loads(query), json.loads(body), user)
    return json.dumps({"status": s, "data": d}, ensure_ascii=False, default=str)
`);
    dispatch = py.globals.get('_call');
    status('');
  }
  const ready = boot().catch(e => { status('Engine konnte nicht starten: ' + e.message); throw e; });

  async function call(method, path, body, user) {
    if (!browserMode) {
      const opt = { method, headers: { 'content-type': 'application/json', 'x-user': user || 'Anwender', 'x-token': token } };
      if (method === 'POST') opt.body = JSON.stringify(body || {});
      const r = await fetch(path, opt);
      return { status: r.status, data: await r.json().catch(() => ({})) };
    }
    await ready;
    const [p, q] = path.split('?');
    const query = Object.fromEntries(new URLSearchParams(q || ''));
    const res = JSON.parse(dispatch(method, p, JSON.stringify(query), JSON.stringify(body || {}), user || 'Anwender'));
    if (method === 'POST') py.FS.syncfs(false, () => {});
    return res;
  }
  window.STEGARC = { call, ready, browserMode };
})();
