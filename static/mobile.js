{
/* Techniker-App: offline zuerst. Aktionen landen in einer Warteschlange und werden
   über /api/sync idempotent übertragen, sobald Netz da ist. */
const $ = s => document.querySelector(s);
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const token = new URLSearchParams(location.search).get('token') || '';
const store = {
  get(k, d) { try { return JSON.parse(localStorage.getItem('mt_' + k)) ?? d; } catch { return d; } },
  set(k, v) { try { localStorage.setItem('mt_' + k, JSON.stringify(v)); } catch {} }
};
let meta = store.get('meta', null), tech = store.get('tech', null), jobs = store.get('jobs', []), queue = store.get('queue', []);
let clientId = store.get('client', null);
if (!clientId) { clientId = 'c' + Math.random().toString(36).slice(2, 10); store.set('client', clientId); }
let openId = null, lastErr = store.get('errs', {});
const MAT = {HKV:'Heizkostenverteiler', RWM:'Rauchwarnmelder', WZ:'Wasserzähler', WMZ:'Wärmezähler', GW:'Gateway'};

async function api(path, body) {
  const r = await fetch(path, {method: body ? 'POST' : 'GET', body: body && JSON.stringify(body),
    headers: {'content-type':'application/json', 'x-user': tech?.name || 'Techniker', 'x-token': token}});
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(j.error || r.statusText);
  return j;
}

function net() {
  const on = navigator.onLine;
  $('#net').className = 'net ' + (on ? 'on' : 'off');
  $('#net').textContent = on ? 'Online' : 'Offline';
  $('#qinfo').textContent = queue.length ? `${queue.length} Aktion(en) warten auf Übertragung` : '';
}

function enqueue(order, action, body = {}) {
  queue.push({id: Date.now().toString(36) + Math.random().toString(36).slice(2, 6), order, action, body: {...body, ts: new Date().toISOString().slice(0,19)}, actor: tech.name});
  store.set('queue', queue);
  applyLocal(order, action, body);
  net(); render(); flush();
}

/* Lokale Sicht sofort aktualisieren, Server bleibt maßgeblich */
function applyLocal(oid, action, body) {
  const j = jobs.find(x => x.id === oid); if (!j) return;
  j.local = j.local || {devices: [], photos: []};
  if (action === 'start') j.step = 8;
  if (action === 'device') j.local.devices.push(body);
  if (action === 'photo') j.local.photos.push(body.unit);
  if (action === 'complete') j.local.completed = true;
  if (action === 'accept') { j.appointment = body.appointment; j.technician_id = tech.id; }
  store.set('jobs', jobs);
}

let flushing = false;
async function flush() {
  if (flushing || !queue.length || !navigator.onLine) return;
  flushing = true;
  try {
    const batch = queue.slice(0, 25);
    const res = await api('/api/sync', {client_id: clientId, actions: batch});
    for (const r of res.results) {
      const a = batch.find(b => b.id === r.id);
      if (!r.ok) lastErr[a.order] = r.error; else delete lastErr[a.order];
    }
    queue = queue.slice(batch.length); store.set('queue', queue); store.set('errs', lastErr);
    await refresh();
  } catch (e) { /* bleibt in der Warteschlange */ }
  flushing = false; net();
  if (queue.length && navigator.onLine) setTimeout(flush, 1500);
}

async function refresh() {
  if (!navigator.onLine || !tech) return render();
  try {
    meta = await api('/api/meta'); store.set('meta', meta);
    const [mine, offers] = await Promise.all([api('/api/orders?technician=' + tech.id), api('/api/orders?step=6&partner=' + tech.partner_id)]);
    const ids = new Set();
    const full = [];
    for (const o of [...offers.filter(o => !o.appointment), ...mine]) {
      if (ids.has(o.id)) continue; ids.add(o.id);
      full.push(await api('/api/orders/' + o.id));
    }
    jobs = full; store.set('jobs', jobs);
  } catch (e) {}
  render();
}

function pickTech() {
  const ts = meta?.technicians || [];
  $('#title').textContent = 'Servicepartner';
  $('#main').innerHTML = `<div class="job"><h3>Wer bist du?</h3><p class="small muted">Testzugang, später Anmeldung über Entra ID oder Partnerkonto.</p>
   ${ts.map(t => `<button class="big" data-t="${esc(t.id)}" style="margin-top:8px">${esc(t.name)} · ${esc(meta.partners.find(p => p.id === t.partner_id)?.name)}</button>`).join('') || '<p>Bitte einmal online öffnen.</p>'}</div>`;
  $('#main').onclick = e => { const b = e.target.closest('[data-t]'); if (!b) return; tech = ts.find(t => t.id === b.dataset.t); store.set('tech', tech); refresh(); };
}

function counts(j) {
  const l = j.local || {devices: [], photos: []};
  const devs = (j.devices?.length || 0) + l.devices.filter(d => !(j.devices || []).some(x => x.serial === d.serial.toUpperCase())).length;
  const need = j.items.reduce((s, i) => s + i.qty, 0);
  const units = new Set([...(j.photos || []).map(p => p.unit), ...l.photos]);
  const needP = j.property.kind === 'MFH' ? Math.min(j.property.units, 3) : 1;
  return {devs, need, photos: units.size, needP};
}

function render() {
  net();
  if (!tech) return pickTech();
  $('#title').textContent = tech.name;
  if (openId) return renderJob(jobs.find(j => j.id === openId));
  const list = jobs.filter(j => !j.done_at);
  $('#main').innerHTML = `<div class="row" style="justify-content:space-between"><b>${list.length} Aufträge</b><button id="sw">Benutzer wechseln</button></div>` +
   (list.map(j => `<button class="job" data-o="${esc(j.id)}" style="text-align:left;font-weight:500">
     <h3>${esc(j.id)} · ${esc(j.property.street)}</h3><span class="small muted">${esc(j.property.plz)} ${esc(j.property.city)} · ${j.items.map(i => i.qty + ' ' + MAT[i.material]).join(', ')}</span><br>
     <b class="small">${j.step === 6 && !j.appointment ? 'Neues Angebot: annehmen' : j.appointment ? new Date(j.appointment).toLocaleString('de-DE', {dateStyle:'short', timeStyle:'short'}) : ''}</b>
     ${lastErr[j.id] ? `<div class="q">${esc(lastErr[j.id])}</div>` : ''}</button>`).join('') || '<div class="empty">Keine offenen Aufträge</div>') +
   (jobs.some(j => j.done_at) ? `<p class="small muted">${jobs.filter(j => j.done_at).length} heute abgeschlossen</p>` : '');
  $('#main').onclick = e => { if (e.target.id === 'sw') { tech = null; store.set('tech', null); jobs = []; return render(); }
    const b = e.target.closest('[data-o]'); if (b) { openId = b.dataset.o; render(); } };
}

function renderJob(j) {
  if (!j) { openId = null; return render(); }
  const p = j.property, c = counts(j), l = j.local || {};
  let body = '';
  if (j.step === 6 && !j.appointment) {
    const d = new Date(Date.now() + 2 * 864e5); d.setHours(9, 0, 0, 0);
    const v = new Date(d - d.getTimezoneOffset() * 6e4).toISOString().slice(0, 16);
    body = `<label>Termin vorschlagen<input type="datetime-local" id="appt" value="${v}"></label><button class="pri big" id="acc" style="margin-top:10px">Auftrag annehmen</button>`;
  } else if (j.step === 6) body = '<p><b>Wartet auf Terminbestätigung durch den Kunden.</b></p>';
  else if (j.step === 7) body = `<button class="pri big" id="start">Montage starten</button>`;
  else if (j.step === 8 && !l.completed) {
    const kinds = j.items.map(i => i.material);
    body = `<div class="cnt"><div class="${c.devs >= c.need ? 'ok' : ''}"><b>${c.devs}/${c.need}</b>Geräte</div><div class="${c.photos >= c.needP ? 'ok' : ''}"><b>${c.photos}/${c.needP}</b>Fotos</div><div><b>${queue.filter(q => q.order === j.id).length}</b>in Warteschlange</div></div>
     <label>Einheit / Wohnung<input id="unit" value="${esc(store.get('unit', 'Whg 1'))}"></label>
     <div class="row" style="margin-top:8px"><select id="kind" style="flex:1">${kinds.map(k => `<option value="${k}">${MAT[k]}</option>`).join('')}</select></div>
     <div class="row" style="margin-top:8px"><input id="serial" placeholder="Gerätenummer scannen oder tippen" autocomplete="off" style="flex:1"><button id="add">Erfassen</button></div>
     <button class="big" id="cam" style="margin-top:8px">Kamera-Scan</button><video id="vid" hidden playsinline></video>
     <label class="big" style="margin-top:8px;display:flex;align-items:center;justify-content:center;border:1px solid var(--line);border-radius:8px;cursor:pointer;color:var(--ink)">Foto für diese Einheit<input type="file" accept="image/*" capture="environment" id="photo" hidden></label>
     <h4 style="margin-top:14px">Unterschrift Kunde</h4><canvas id="sig"></canvas>
     <input id="signame" placeholder="Name in Druckbuchstaben" style="margin-top:6px">
     <button class="pri big" id="fin" style="margin-top:10px">Auftrag abschließen</button>`;
  } else body = `<p><b>${j.done_at || l.completed ? 'Abgeschlossen' + (j.done_at ? ', an SAP gemeldet.' : ', wird übertragen.') : esc(j.status)}</b></p>`;
  $('#main').innerHTML = `<button id="back">← Alle Aufträge</button><div class="job"><h3>${esc(j.id)} · ${esc(p.street)}</h3>
   <p class="small muted">${esc(p.plz)} ${esc(p.city)} · ${esc(p.kind)}, ${p.units} Einheiten<br>${esc(p.access_note || '')}<br>Kunde: ${esc(j.customer)}</p>
   <p class="small"><b>${esc(j.service || '')}</b><br>${j.items.map(i => i.qty + ' ' + MAT[i.material]).join(', ')}</p>
   ${lastErr[j.id] ? `<p class="q">${esc(lastErr[j.id])}</p>` : ''}<p class="msg" id="m"></p>${body}</div>
   ${[...(j.devices || []), ...((l.devices) || [])].length ? `<div class="job"><h4>Erfasste Geräte</h4>${[...(j.devices || []), ...(l.devices || [])].slice(-12).reverse().map(d => `<div class="dev"><span>${esc(d.serial)}</span><span class="muted">${esc(d.unit || '')}</span></div>`).join('')}</div>` : ''}`;
  $('#back').onclick = () => { openId = null; render(); };
  const msg = (t, ok) => { $('#m').className = 'msg ' + (ok ? 'ok' : 'err'); $('#m').textContent = t; };
  $('#acc') && ($('#acc').onclick = () => enqueue(j.id, 'accept', {technician_id: tech.id, appointment: $('#appt').value}));
  $('#start') && ($('#start').onclick = () => enqueue(j.id, 'start'));
  if (!$('#add')) return;
  $('#unit').onchange = e => store.set('unit', e.target.value);
  const addSerial = s => {
    s = (s || '').trim().toUpperCase();
    if (s.length < 6) return msg('Gerätenummer zu kurz');
    if ([...(j.devices || []), ...(l.devices || [])].some(d => d.serial.toUpperCase() === s)) return msg('Bereits erfasst');
    enqueue(j.id, 'device', {kind: $('#kind').value, serial: s, unit: $('#unit').value});
    setTimeout(() => $('#serial')?.focus(), 50);
  };
  $('#add').onclick = () => addSerial($('#serial').value);
  $('#serial').onkeydown = e => { if (e.key === 'Enter') addSerial(e.target.value); };
  $('#cam').onclick = async () => {
    if (!('BarcodeDetector' in window)) return msg('Kamera-Scan wird von diesem Browser nicht unterstützt. Nummer eintippen oder Bluetooth-Scanner nutzen.');
    try {
      const v = $('#vid'), stream = await navigator.mediaDevices.getUserMedia({video: {facingMode: 'environment'}});
      v.hidden = false; v.srcObject = stream; await v.play();
      const det = new BarcodeDetector();
      const loop = async () => { if (v.hidden) return; const r = await det.detect(v).catch(() => []);
        if (r[0]) { stream.getTracks().forEach(t => t.stop()); v.hidden = true; addSerial(r[0].rawValue); } else requestAnimationFrame(loop); };
      loop();
    } catch (e) { msg('Kamera nicht verfügbar: ' + e.message); }
  };
  $('#photo').onchange = e => {
    const f = e.target.files[0]; if (!f) return;
    const img = new Image(); img.onload = () => {
      const k = Math.min(1, 900 / Math.max(img.width, img.height)), cv = document.createElement('canvas');
      cv.width = img.width * k; cv.height = img.height * k; cv.getContext('2d').drawImage(img, 0, 0, cv.width, cv.height);
      enqueue(j.id, 'photo', {unit: $('#unit').value, name: f.name, data: cv.toDataURL('image/jpeg', .7)}); URL.revokeObjectURL(img.src);
    }; img.src = URL.createObjectURL(f);
  };
  const cv = $('#sig'), ctx = cv.getContext('2d'); let drawing = false, drawn = false;
  const size = () => { cv.width = cv.clientWidth * devicePixelRatio; cv.height = cv.clientHeight * devicePixelRatio; ctx.scale(devicePixelRatio, devicePixelRatio); ctx.lineWidth = 2.2; ctx.lineCap = 'round'; ctx.strokeStyle = getComputedStyle(document.body).color; };
  size();
  const pt = e => { const r = cv.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
  cv.onpointerdown = e => { drawing = true; cv.setPointerCapture(e.pointerId); ctx.beginPath(); ctx.moveTo(...pt(e)); };
  cv.onpointermove = e => { if (drawing) { ctx.lineTo(...pt(e)); ctx.stroke(); drawn = true; } };
  cv.onpointerup = () => drawing = false;
  $('#fin').onclick = () => {
    const c2 = counts(j);
    if (c2.devs < c2.need) return msg(`Noch ${c2.need - c2.devs} Geräte scannen`);
    if (c2.photos < c2.needP) return msg(`Noch ${c2.needP - c2.photos} Foto(s) aus weiteren Einheiten`);
    if (!drawn || $('#signame').value.trim().length < 3) return msg('Unterschrift und Name fehlen');
    enqueue(j.id, 'complete', {signature: $('#signame').value.trim()});
  };
}

addEventListener('online', () => { net(); flush(); });
addEventListener('offline', net);
if ('serviceWorker' in navigator) navigator.serviceWorker.register('/sw.js').catch(() => {});
(async () => { if (!meta && navigator.onLine) { try { meta = await api('/api/meta'); store.set('meta', meta); } catch {} } await refresh(); flush(); setInterval(() => { if (!document.hidden && !openId) refresh(); }, 20000); })();
}
