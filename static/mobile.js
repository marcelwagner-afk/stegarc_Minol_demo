{
/* Servicepartner-App: offline zuerst. Aktionen gehen in eine Warteschlange und werden über
   /api/sync idempotent übertragen, sobald Netz da ist. Erfasst wird je Nutzeinheit. */
const $ = s => document.querySelector(s);
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const store = {
  get(k, d) { try { return JSON.parse(localStorage.getItem('mt2_' + k)) ?? d; } catch { return d; } },
  set(k, v) { try { localStorage.setItem('mt2_' + k, JSON.stringify(v)); } catch {} }
};
let meta = store.get('meta', null), tech = store.get('tech', null), jobs = store.get('jobs', []), queue = store.get('queue', []);
let clientId = store.get('client', null);
if (!clientId) { clientId = 'c' + Math.random().toString(36).slice(2, 10); store.set('client', clientId); }
let openId = null, openUnit = null, errs = store.get('errs', {});
const NAMES = {HKV: 'Heizkostenverteiler', WMZ: 'Wärmezähler', WZK: 'Wasserzähler kalt', WZW: 'Wasserzähler warm', RWM: 'Rauchwarnmelder', GW: 'Gateway', FF: 'Fernfühler'};
const ST = {offen: 'offen', erledigt: 'erledigt', folgetermin: 'nicht angetroffen', verweigert: 'verweigert', nicht_montierbar: 'nicht montierbar'};

async function api(method, path, body) {
  const r = await STEGARC.call(method, path, body, tech?.name || 'Servicepartner');
  if (r.status !== 200) throw new Error(r.data.error || r.status);
  return r.data;
}
function net() {
  const on = navigator.onLine;
  $('#net').className = 'net ' + (on ? 'on' : 'off'); $('#net').textContent = on ? 'Online' : 'Offline';
  $('#qinfo').textContent = queue.length ? `${queue.length} Aktion(en) warten auf Übertragung` : '';
}
function enqueue(order, action, body = {}) {
  queue.push({id: Date.now().toString(36) + Math.random().toString(36).slice(2, 6), order, action, body: {...body, ts: new Date().toISOString().slice(0, 19)}, actor: tech.name});
  store.set('queue', queue); applyLocal(order, action, body); net(); render(); flush();
}
function applyLocal(oid, action, b) {
  const j = jobs.find(x => x.id === oid); if (!j) return;
  const u = j.units?.find(x => x.name === b.unit);
  if (action === 'device' && u && b.kind !== 'FF') u.scanned[b.kind] = (u.scanned[b.kind] || 0) + 1;
  if (action === 'device') j.devices.push({unit: b.unit, kind: b.kind, serial: b.serial.toUpperCase(), status: 'montiert'});
  if (action === 'unit' && u) { u.status = {nicht_angetroffen: 'folgetermin'}[b.result] || b.result; }
  if (action === 'photo') j.photos.push({unit: b.unit});
  if (action === 'finish') j.local_finished = true;
  if (action === 'accept') { j.appointment = b.appointment; j.local_accepted = true; }
  store.set('jobs', jobs);
}
let flushing = false;
async function flush() {
  if (flushing || !queue.length || !navigator.onLine) return;
  flushing = true;
  try {
    const batch = queue.slice(0, 40);
    const res = await api('POST', '/api/sync', {client_id: clientId, actions: batch});
    for (const r of res.results) { const a = batch.find(b => b.id === r.id); if (!r.ok) errs[a.order] = r.error; else delete errs[a.order]; }
    queue = queue.slice(batch.length); store.set('queue', queue); store.set('errs', errs);
    await refresh();
  } catch (e) {}
  flushing = false; net();
  if (queue.length && navigator.onLine) setTimeout(flush, 1500);
}
async function refresh() {
  if (!navigator.onLine || !tech) return render();
  try {
    meta = await api('GET', '/api/meta'); store.set('meta', meta);
    const [mine, offers] = await Promise.all([api('GET', '/api/orders?technician=' + tech.id), api('GET', '/api/orders?step=6&partner=' + tech.partner_id)]);
    const ids = new Set(), full = [];
    for (const o of [...offers.filter(o => !o.technician_id), ...mine]) { if (ids.has(o.id)) continue; ids.add(o.id); full.push(await api('GET', '/api/orders/' + o.id)); }
    jobs = full;
    for (const a of queue) applyLocal(a.order, a.action, a.body);  // noch nicht übertragene Aktionen bleiben sichtbar
    store.set('jobs', jobs);
  } catch (e) {}
  if (!['INPUT', 'TEXTAREA', 'SELECT'].includes(document.activeElement?.tagName)) render();
}
function pickTech() {
  const ts = meta?.technicians || [];
  $('#title').textContent = 'Servicepartner';
  $('#main').innerHTML = `<div class="job"><h3>Wer bist du?</h3><p class="small muted">Testzugang. Später Anmeldung über das Partnerkonto.</p>
    ${ts.map(t => `<button class="big" data-t="${esc(t.id)}" style="margin-top:8px">${esc(t.name)} · ${esc(meta.partners.find(p => p.id === t.partner_id)?.name)}</button>`).join('') || '<p>Bitte einmal online öffnen.</p>'}</div>`;
  $('#main').onclick = e => { const b = e.target.closest('[data-t]'); if (!b) return; tech = ts.find(t => t.id === b.dataset.t); store.set('tech', tech); refresh(); };
}
function label(j) {
  if (j.step === 6 && !j.technician_id && !j.local_accepted) return 'Neuer Auftrag: annehmen';
  if (j.step === 6) return 'Wartet auf Terminbestätigung';
  if (j.step === 7 && j.status === 'Folgetermin nötig') return 'Folgetermin vorschlagen';
  if (j.step === 7) return 'Montage ' + (j.appointment ? new Date(j.appointment).toLocaleString('de-DE', {dateStyle: 'short', timeStyle: 'short'}) : '');
  return j.status;
}
function render() {
  net();
  if (!tech) return pickTech();
  $('#title').textContent = tech.name;
  if (openId) return renderJob(jobs.find(j => j.id === openId));
  const list = jobs.filter(j => !j.done_at && j.step <= 7);
  $('#main').innerHTML = `<div class="row" style="justify-content:space-between"><b>${list.length} Aufträge</b><button id="sw">Benutzer wechseln</button></div>` +
    (list.map(j => `<button class="job" data-o="${esc(j.id)}"><h3>${esc(j.id)} · ${esc(j.property.street)}</h3><span class="small muted">${esc(j.property.plz)} ${esc(j.property.city)} · ${esc(j.case.short)} · ${j.property.units} Einheiten</span><br>
      <b class="small">${esc(label(j))}</b>${j.priority === 'dringend' ? ' <span class="chip r-fehlt">dringend</span>' : ''}${errs[j.id] ? `<div class="q">${esc(errs[j.id])}</div>` : ''}</button>`).join('') || '<div class="empty">Keine offenen Aufträge</div>');
  $('#main').onclick = e => { if (e.target.id === 'sw') { tech = null; store.set('tech', null); jobs = []; return render(); }
    const b = e.target.closest('[data-o]'); if (b) { openId = b.dataset.o; openUnit = null; render(); } };
}
function defaultDate(days) { const d = new Date(meta?.today || Date.now()); d.setDate(d.getDate() + days); return d.toISOString().slice(0, 10) + 'T09:00'; }

function renderJob(j) {
  if (!j) { openId = null; return render(); }
  const p = j.property;
  const head = `<button id="back">← ${openUnit ? 'Alle Einheiten' : 'Alle Aufträge'}</button>
    <div class="job"><h3>${esc(j.id)} · ${esc(p.street)}</h3><p class="small muted">${esc(p.plz)} ${esc(p.city)} · ${esc(p.kind)}, ${p.units} Einheiten · ${esc(p.access_note || '')}<br>${esc(j.case.title)} · Kunde ${esc(j.customer.name)}</p>
    ${errs[j.id] ? `<p class="q">${esc(errs[j.id])}</p>` : ''}<p class="msg" id="m"></p><div id="body"></div></div>`;
  $('#main').innerHTML = head;
  $('#back').onclick = () => { if (openUnit) openUnit = null; else openId = null; render(); };
  const msg = t => { $('#m').className = 'msg err'; $('#m').textContent = t; };
  const body = $('#body');
  if ((j.step === 6 && !j.technician_id && !j.local_accepted) || (j.step === 7 && j.status === 'Folgetermin nötig')) {
    const follow = j.step === 7;
    body.innerHTML = `${follow ? `<p>Offen: ${j.units.filter(u => !['erledigt', 'nicht_montierbar'].includes(u.status)).map(u => u.name).join(', ')}</p>` : `<p>Geräte: ${Object.entries(j.totals).map(([k, n]) => `${n} × ${esc(NAMES[k] || k)}`).join(', ')}</p>`}
      <label>${follow ? 'Folgetermin' : 'Termin'} vorschlagen<input type="datetime-local" id="appt" value="${defaultDate(follow ? 2 : 3)}"></label><button class="pri big" id="acc" style="margin-top:10px">${follow ? 'Folgetermin senden' : 'Auftrag annehmen'}</button>`;
    $('#acc').onclick = () => enqueue(j.id, 'accept', {technician_id: tech.id, appointment: $('#appt').value});
    return;
  }
  if (j.step === 6) { body.innerHTML = '<p><b>Wartet auf Terminbestätigung durch die Verwaltung.</b></p>'; return; }
  if (j.step !== 7 || j.local_finished) { body.innerHTML = `<p><b>${j.local_finished ? 'Besuch abgeschlossen, wird übertragen.' : esc(j.status)}</b></p>`; return; }
  if (openUnit) return renderUnit(j, j.units.find(u => u.name === openUnit), body, msg);
  const done = j.units.filter(u => ['erledigt', 'nicht_montierbar'].includes(u.status)).length;
  const photos = new Set(j.photos.map(x => x.unit)).size;
  body.innerHTML = `<div class="cnt"><div class="${done === j.units.length ? 'ok' : ''}"><b>${done}/${j.units.length}</b>Einheiten</div><div><b>${j.devices.filter(d => d.status === 'montiert').length}</b>Geräte</div><div><b>${photos}</b>Fotos</div></div>
    <div class="units">${j.units.map(u => `<button class="u ${u.status}" data-u="${esc(u.name)}"><b>${esc(u.name)}</b><span class="small">${esc(ST[u.status])}</span><br><span class="small muted">${Object.entries(u.plan).map(([k, n]) => `${u.scanned[k] || 0}/${n} ${k}`).join(' ')}</span></button>`).join('')}</div>
    <h4 style="margin-top:14px">Besuch abschließen</h4><p class="small muted">Jede Einheit braucht ein Ergebnis. Nicht angetroffene Einheiten erzeugen einen Folgetermin.</p>
    <canvas id="sig"></canvas><input id="signame" placeholder="Name Verwaltung oder Hausmeister" style="margin-top:6px"><button class="pri big" id="fin" style="margin-top:10px">Besuch abschließen</button>`;
  body.querySelectorAll('[data-u]').forEach(b => b.onclick = () => { openUnit = b.dataset.u; render(); });
  const cv = $('#sig'), ctx = cv.getContext('2d'); let drawing = false, drawn = false;
  cv.width = cv.clientWidth * devicePixelRatio; cv.height = cv.clientHeight * devicePixelRatio; ctx.scale(devicePixelRatio, devicePixelRatio); ctx.lineWidth = 2.2; ctx.lineCap = 'round';
  const pt = e => { const r = cv.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
  cv.onpointerdown = e => { drawing = true; cv.setPointerCapture(e.pointerId); ctx.beginPath(); ctx.moveTo(...pt(e)); };
  cv.onpointermove = e => { if (drawing) { ctx.lineTo(...pt(e)); ctx.stroke(); drawn = true; } };
  cv.onpointerup = () => drawing = false;
  $('#fin').onclick = () => {
    if (j.units.some(u => u.status === 'offen')) return msg('Für jede Einheit ein Ergebnis erfassen');
    if (!drawn || $('#signame').value.trim().length < 3) return msg('Unterschrift und Name fehlen');
    enqueue(j.id, 'finish', {signature: $('#signame').value.trim()});
  };
}

function renderUnit(j, u, body, msg) {
  const kinds = Object.keys(u.plan), devs = j.devices.filter(d => d.unit === u.name && d.status === 'montiert');
  const closed = ['erledigt', 'nicht_montierbar'].includes(u.status);
  body.innerHTML = `<h4>Einheit ${esc(u.name)} · ${esc(ST[u.status])}${u.attempts ? ` · ${u.attempts} Versuch(e)` : ''}</h4>
    <div class="cnt">${kinds.map(k => `<div class="${(u.scanned[k] || 0) >= u.plan[k] ? 'ok' : ''}"><b>${u.scanned[k] || 0}/${u.plan[k]}</b>${esc(NAMES[k] || k)}</div>`).join('')}</div>
    ${closed ? '' : `<div class="row"><select id="kind" style="flex:1">${[...kinds, 'FF'].map(k => `<option value="${k}">${esc(NAMES[k] || k)}</option>`).join('')}</select></div>
    <div class="row" style="margin-top:8px"><input id="serial" placeholder="Gerätenummer scannen oder tippen" autocomplete="off" style="flex:1"><button id="add">Erfassen</button></div>
    <label class="row" style="font-weight:500;margin-top:6px"><input type="checkbox" id="extra" style="width:auto"> Mehrmenge (zusätzlicher Heizkörper o. ä.)</label>
    <input id="reason" placeholder="Grund bei Mehrmenge oder Fernfühler" style="margin-top:6px">
    <button class="big" id="fill" style="margin-top:8px">Alle geplanten Geräte erfassen (Demo)</button>
    <label class="big" style="margin-top:8px;display:flex;align-items:center;justify-content:center;border:1px solid var(--mag);color:var(--mag);border-radius:0 0 12px 0;cursor:pointer">Foto aufnehmen<input type="file" accept="image/*" capture="environment" id="photo" hidden></label>
    <h4 style="margin-top:14px">Ergebnis</h4>
    <div class="res"><button class="pri" data-r="erledigt">Erledigt</button><button data-r="nicht_angetroffen">Nicht angetroffen</button><button data-r="verweigert">Zugang verweigert</button><button data-r="nicht_montierbar">Nicht montierbar</button></div>`}
    ${devs.length ? `<h4 style="margin-top:14px">Erfasste Geräte</h4>${devs.map(d => `<div class="dev"><span>${esc(d.serial)} · ${esc(d.kind)}</span>${closed ? '' : `<button data-def="${esc(d.serial)}">defekt</button>`}</div>`).join('')}` : ''}`;
  if (closed) return;
  const add = (serial, kind = $('#kind').value) => {
    serial = (serial || '').trim().toUpperCase();
    if (serial.length < 6) return msg('Gerätenummer zu kurz');
    if (j.devices.some(d => d.serial === serial)) return msg('Bereits erfasst');
    const extra = $('#extra').checked, reason = $('#reason').value.trim();
    if ((extra || kind === 'FF') && !reason) return msg('Grund angeben');
    if (!extra && kind !== 'FF' && (u.scanned[kind] || 0) >= u.plan[kind]) return msg('Plan erfüllt. Zusätzliches Gerät als Mehrmenge erfassen');
    enqueue(j.id, 'device', {unit: u.name, kind, serial, extra, reason});
  };
  $('#add').onclick = () => add($('#serial').value);
  $('#serial').onkeydown = e => { if (e.key === 'Enter') add(e.target.value); };
  $('#fill').onclick = () => { for (const k of kinds) for (let i = u.scanned[k] || 0; i < u.plan[k]; i++) enqueue(j.id, 'device', {unit: u.name, kind: k, serial: `${k}-${j.id.slice(-5)}-${u.name}-${i + 1}-${Date.now().toString(36).slice(-4)}`}); };
  $('#photo').onchange = e => { const f = e.target.files[0]; if (!f) return; const img = new Image(); img.onload = () => {
    const k = Math.min(1, 900 / Math.max(img.width, img.height)), cv = document.createElement('canvas'); cv.width = img.width * k; cv.height = img.height * k;
    cv.getContext('2d').drawImage(img, 0, 0, cv.width, cv.height); enqueue(j.id, 'photo', {unit: u.name, name: f.name, data: cv.toDataURL('image/jpeg', .7)}); URL.revokeObjectURL(img.src); }; img.src = URL.createObjectURL(f); };
  body.querySelectorAll('[data-r]').forEach(b => b.onclick = () => {
    const r = b.dataset.r;
    if (r === 'erledigt' && kinds.some(k => (u.scanned[k] || 0) < u.plan[k])) return msg('Noch nicht alle geplanten Geräte erfasst');
    if (r === 'nicht_montierbar' && !u.attempts && u.status !== 'verweigert') return msg('Erst nach erfolglosem Termin oder Verweigerung');
    enqueue(j.id, 'unit', {unit: u.name, result: r, note: $('#reason').value.trim()});
    if (r !== 'erledigt' || true) { openUnit = null; render(); }
  });
  body.querySelectorAll('[data-def]').forEach(b => b.onclick = () => { enqueue(j.id, 'defect', {serial: b.dataset.def});
    const d = j.devices.find(x => x.serial === b.dataset.def); if (d) { d.status = 'defekt'; if (u.scanned[d.kind]) u.scanned[d.kind]--; } store.set('jobs', jobs); render(); });
}

addEventListener('online', () => { net(); flush(); });
addEventListener('offline', net);
if ('serviceWorker' in navigator && location.protocol !== 'file:') navigator.serviceWorker.register(STEGARC.browserMode ? 'sw.js' : '/sw.js').catch(() => {});
(async () => { try { await STEGARC.ready; } catch {} if (!meta && navigator.onLine) { try { meta = await api('GET', '/api/meta'); store.set('meta', meta); } catch {} }
  await refresh(); flush(); setInterval(() => { if (!document.hidden && !openId) refresh(); }, 20000); })();
}
