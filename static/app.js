{
const $ = s => document.querySelector(s);
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const token = new URLSearchParams(location.search).get('token') || '';
const ROLE_NAME = {dispo:'Disposition', service:'Kundenservice', lead:'Leitung'};
let META = null, role = 'dispo', sel = null;
try { role = localStorage.getItem('minol_role') || 'dispo'; } catch {}

async function api(path, body) {
  const opt = {headers:{'content-type':'application/json','x-user':ROLE_NAME[role], 'x-token':token}};
  if (body !== undefined) { opt.method = 'POST'; opt.body = JSON.stringify(body); }
  const r = await fetch(path, opt);
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(j.error || j.detail || r.statusText);
  return j;
}
const sys = l => (l || []).map(s => `<span class="sys" data-s="${esc(s)}">${esc(s)}</span>`).join('');
const fmt = t => t ? new Date(t).toLocaleString('de-DE', {dateStyle:'short', timeStyle:'short'}) : '–';

/* Routing */
const views = ['start','arbeitsplatz','board','portal','abloesung','zcode','stamm'];
function show() {
  const v = views.includes(location.hash.slice(1)) ? location.hash.slice(1) : 'start';
  views.forEach(x => $('#v-' + x).hidden = x !== v);
  document.querySelectorAll('#nav a').forEach(a => a.getAttribute('href') === '#' + v ? a.setAttribute('aria-current','page') : a.removeAttribute('aria-current'));
  ({start:loadStart, arbeitsplatz:loadWork, board:loadBoard, portal:loadQuotes, abloesung:loadTransition, zcode:()=>{}, stamm:loadStamm})[v]();
}
addEventListener('hashchange', show);
$('#role').value = role;
$('#role').onchange = e => { role = e.target.value; try { localStorage.setItem('minol_role', role); } catch {} sel = null; loadWork(); };

/* Arbeitsplatz */
async function loadWork() {
  phaseBar();
  const [k, wl] = await Promise.all([api('/api/kpis'), api('/api/worklist?role=' + role)]);
  $('#kpis').innerHTML = [['Aufträge offen', k.open], ['Mit Entscheidung', wl.filter(w => w.action_needed && w.type==='order').length],
    ['Blockiert', k.blocked], ['Abgeschlossen', k.done], ['Ø Tage bis Rückmeldung', k.avg_days ?? '–']]
    .map(([l, v]) => `<div><b>${esc(v)}</b><span>${esc(l)}</span></div>`).join('');
  $('#worklist').innerHTML = wl.length ? wl.map(w => `<button class="item" data-t="${w.type}" data-id="${esc(w.id)}" aria-pressed="${sel && sel.id===w.id}">
    <span class="flag">${esc(w.prio)}</span><b>${esc(w.title)}</b><span class="small muted">${esc(w.sub)}</span><div>${sys(w.systems)}</div></button>`).join('')
    : '<div class="empty">Nichts offen. Neue Anfrage im Portal anlegen.</div>';
  if (sel) openItem(sel.type, sel.id);
}
$('#worklist').onclick = e => { const b = e.target.closest('.item'); if (b) openItem(b.dataset.t, b.dataset.id); };

async function openItem(type, id) {
  sel = {type, id};
  document.querySelectorAll('#worklist .item').forEach(b => b.setAttribute('aria-pressed', b.dataset.id === id));
  if (type === 'order') return renderOrder(await api('/api/orders/' + id));
  if (type === 'quote') { location.hash = 'portal'; return; }
  if (type === 'recon') { location.hash = 'abloesung'; return; }
  const t = await api('/api/tickets/' + id);
  $('#detail').innerHTML = `<h2>${esc(t.subject)}</h2><dl class="facts"><dt>Ticket</dt><dd>${esc(t.id)}</dd><dt>Kunde</dt><dd>${esc(t.customer)}</dd><dt>Anliegen</dt><dd>${esc(t.body)}</dd>
    <dt>Aufträge</dt><dd>${t.related_orders.map(o => esc(o.id + ' · ' + o.status)).join('<br>') || 'keine'}</dd></dl>${sys(['Zendesk','S/4HANA','Snowflake'])}
    <div class="row" style="margin-top:12px"><button class="pri" id="cp">Copilot: zusammenfassen</button></div><div id="cpout"></div>`;
  $('#cp').onclick = () => copilot('ticket', id);
}

function stepBar(o) {
  return `<div class="steps">${META.steps.map(([n, t]) => { const m = (o.systems || {})[n];
    return `<i class="${m ? 'm-' + m : n === o.step && !o.done_at ? 'c' : ''}" title="${n}. ${esc(t)}: ${esc(MODE_LABEL[m] || 'offen')}"></i>`; }).join('')}</div>
    <div class="legend" style="margin-top:4px">${['sap','parallel','stegarc','app'].map(m => `<span><i class="m-${m}"></i>${MODE_LABEL[m]}</span>`).join('')}</div>`;
}

function renderOrder(o) {
  const p = o.property;
  let act = '';
  if (o.done_at) act = `<div class="panel"><b>Abgeschlossen ${esc(fmt(o.done_at))}.</b> Rückmeldung an ${esc(o.sap_service_order)} gebucht.</div>`;
  else if (o.step === 4 && o.material_plan) {
    const mp = o.material_plan;
    act = `<div class="box"><h4>Material: ${mp.feasible ? 'Umlagerung bestätigen' : 'Bestand reicht nicht'}</h4><table><tr><th>Material</th><th>Bedarf</th><th>${esc(mp.warehouse.name)}</th><th>Vorschlag</th></tr>
    ${mp.lines.map(l => `<tr><td>${esc(l.name)}</td><td>${l.need}</td><td>${l.home_qty}</td><td>${l.transfer ? esc(l.transfer.qty + ' aus ' + l.transfer.from_name) : 'reicht'}</td></tr>`).join('')}</table>
    <div class="row" style="margin-top:10px">${mp.feasible ? '<button class="pri" data-a="transfer">Umlagerung in SAP buchen</button>' : ''}<button data-a="recheck">Bestand neu prüfen</button></div></div>`;
  } else if (o.step === 5) {
    act = `<div class="box"><h4>Servicepartner zuweisen</h4><table><tr><th>Servicepartner</th><th>Score</th><th>Auslastung frei</th><th></th></tr>
    ${o.partner_proposals.map(x => `<tr><td>${esc(x.partner.name)}<div class="small muted">Qualität ${Math.round(x.partner.quality*100)} %${x.reasons.length ? ' · ' + esc(x.reasons.join(', ')) : ''}</div></td><td>${x.score}</td><td>${Math.round(x.free_ratio*100)} %</td>
    <td>${x.eligible ? `<button class="pri" data-a="partner" data-p="${esc(x.partner.id)}">Zuweisen</button>` : '<span class="small muted">nicht zulässig</span>'}</td></tr>`).join('') || '<tr><td colspan=4>Kein Partner deckt die Region ab</td></tr>'}</table></div>`;
  } else if (o.step === 6 && !o.appointment) {
    act = `<div class="box"><h4>Wartet auf Annahme durch ${esc(o.partner?.name)}</h4><p class="small">Der Partner nimmt in der Techniker-App an und schlägt einen Termin vor.</p></div>`;
  } else if (o.step === 6) {
    const link = o.confirm_token ? `${location.origin}/api/confirm/${encodeURIComponent(o.id)}/${encodeURIComponent(o.confirm_token)}` : null;
    act = `<div class="box"><h4>Termin ${esc(fmt(o.appointment))} beim Kunden bestätigen</h4>${link ? `<p class="small">Link für die Hausverwaltung (STEGARC):<br><a href="${esc(link)}" target="_blank" rel="noopener" style="overflow-wrap:anywhere">${esc(link)}</a></p>` : '<p class="small">Terminabstimmung läuft in SAP per Anschreiben (Z_TERMIN_MAIL) und Telefon.</p>'}<div class="row"><button data-a="confirm">Telefonisch bestätigt</button></div></div>`;
  } else if (o.step === 9 && !o.done_at) {
    act = `<div class="box"><h4>Rückmeldung an SAP fehlgeschlagen</h4><p class="small">${esc(o.blocked_reason)}</p><button class="pri" data-a="resend">Erneut senden</button></div>`;
  } else if (o.step >= 7) {
    const c = o.completeness;
    act = `<div class="panel"><b>${o.step === 7 ? 'Termin bestätigt, Montage noch nicht gestartet' : 'Montage läuft'}</b>${c ? `<p class="small">Geräte ${c.devices} von ${c.devices_needed} · Fotos ${c.photos} von ${c.photos_needed}</p>` : ''}</div>`;
  }
  $('#detail').innerHTML = `<div class="row" style="justify-content:space-between"><h2>${esc(o.id)} · ${esc(p.street)}, ${esc(p.city)}</h2><span class="small muted">${esc(o.status)}</span></div>
   ${stepBar(o)}<div class="small muted">Schritt ${o.step} von 9: ${esc(o.step_name)}</div>
   <dl class="facts"><dt>Kunde</dt><dd>${esc(o.customer)}</dd><dt>Objekt</dt><dd>${esc(p.kind)}, ${p.units} Einheiten · ${esc(p.access_note || 'kein Zugangshinweis')}</dd>
   <dt>Leistung</dt><dd>${esc(o.service || '–')}</dd><dt>Geräte</dt><dd>${o.items.map(i => esc(i.qty + ' ' + META.short[i.material])).join(', ')}</dd>
   <dt>Belege</dt><dd>${o.sap_sales_order ? `<span class="sys" data-s="SAP">SAP</span> Kundenauftrag ${esc(o.sap_sales_order)}<br>` : ''}${o.st_sales_order ? `<span class="sys" data-s="STEGARC">STEGARC</span> Kundenauftrag ${esc(o.st_sales_order)}<br>` : ''}${o.sap_service_order ? `<span class="sys" data-s="SAP">SAP</span> Serviceauftrag ${esc(o.sap_service_order)}<br>` : ''}${o.st_service_order ? `<span class="sys" data-s="STEGARC">STEGARC</span> Montageauftrag ${esc(o.st_service_order)}` : ''}</dd>
   <dt>Servicepartner</dt><dd>${esc(o.partner?.name || '–')}${o.technician ? ' · ' + esc(o.technician.name) : ''}</dd><dt>Termin</dt><dd>${esc(fmt(o.appointment))}${o.appointment_confirmed ? ' (bestätigt)' : ''}</dd></dl>
   ${act}<p class="msg" id="omsg"></p>
   <div class="row"><button id="cp">Copilot: nächster Schritt</button></div><div id="cpout"></div>
   <h4 style="margin:18px 0 8px">Verlauf</h4>${o.events.slice().reverse().map(e => `<div class="ev ${esc(e.kind)}"><b>${esc(fmt(e.ts))}</b> · ${esc(e.actor)} · <span class="sys" data-s="${esc(e.system)}">${esc(e.system)}</span><br>${esc(e.text)}</div>`).join('')}`;
  $('#detail').querySelectorAll('[data-a]').forEach(b => b.onclick = async () => {
    b.disabled = true;
    try { renderOrder(await api(`/api/orders/${encodeURIComponent(o.id)}/${b.dataset.a}`, b.dataset.p ? {partner_id:b.dataset.p} : {})); loadWorkSilent(); }
    catch (e) { $('#omsg').className = 'msg err'; $('#omsg').textContent = e.message; b.disabled = false; }
  });
  $('#cp').onclick = () => copilot('order', o.id);
}
async function loadWorkSilent() { const s = sel; sel = null; await loadWork(); sel = s; document.querySelectorAll('#worklist .item').forEach(b => b.setAttribute('aria-pressed', s && b.dataset.id === s.id)); }

async function copilot(kind, id) {
  $('#cpout').innerHTML = '<div class="copilot">Wird zusammengefasst …</div>';
  try {
    const c = await api(`/api/copilot/${kind}/${encodeURIComponent(id)}`, {});
    $('#cpout').innerHTML = `<div class="copilot"><b>Copilot (${esc(c.source)}):</b> ${esc(c.text || c.hint)}${c.text ? `<br><b>Nächster Schritt:</b> ${esc(c.hint)}` : ''}</div>`;
  } catch (e) { $('#cpout').innerHTML = `<div class="copilot">${esc(e.message)}</div>`; }
}

/* Board */
async function loadBoard() {
  const os = await api('/api/orders');
  $('#board').innerHTML = META.steps.map(([n, t, s]) => {
    const here = os.filter(o => o.step === n && (n === 9 ? true : !o.done_at));
    return `<div class="col"><h4>${n}. ${esc(t)}<br><span class="sys" data-s="${esc(s)}">${esc(s)}</span></h4>${here.map(o => `<button class="item" data-id="${esc(o.id)}"><b>${esc(o.id)}</b><span class="small">${esc(o.street)}, ${esc(o.city)}</span><br><span class="small muted">${esc(o.status)}</span></button>`).join('') || '<p class="small muted" style="margin:4px">leer</p>'}</div>`;
  }).join('');
}
$('#board').onclick = e => { const b = e.target.closest('.item'); if (b) { sel = {type:'order', id:b.dataset.id}; location.hash = 'arbeitsplatz'; } };

/* Portal */
async function loadQuotes() {
  const qs = await api('/api/quotes');
  $('#quotes').innerHTML = qs.map(q => `<tr><td><b>${esc(q.id)}</b></td><td>${esc(q.customer)}<div class="small muted">${esc(q.street)}, ${esc(q.city)} · ${esc(q.kind)} ${q.units} E.</div></td>
    <td>${esc(q.service || '')}<div class="small muted">${q.items.map(i => esc(i.qty + ' ' + (META.short[i.material] || i.material))).join(', ')}</div></td><td>${esc(q.status)}</td>
    <td>${q.status === 'offen' ? `<button class="pri" data-q="${esc(q.id)}">Annehmen</button>` : ''}</td></tr>`).join('');
}
$('#quotes').onclick = async e => {
  const b = e.target.closest('[data-q]'); if (!b) return; b.disabled = true;
  try { const o = await api(`/api/quotes/${encodeURIComponent(b.dataset.q)}/accept`, {});
    $('#amsg').className = 'msg ok'; $('#amsg').textContent = `${o.id} angelegt: SAP-Auftrag ${o.sap_sales_order}, Serviceauftrag ${o.sap_service_order}. Status: ${o.status}.`;
    sel = {type:'order', id:o.id}; loadQuotes();
  } catch (err) { $('#amsg').className = 'msg err'; $('#amsg').textContent = err.message; b.disabled = false; }
};
$('#qform').onsubmit = async e => {
  e.preventDefault();
  const v = id => $('#q_' + id).value.trim();
  const items = ['HKV','RWM','WZ','WMZ','GW'].map(m => ({material:m, qty:+v(m) || 0})).filter(i => i.qty > 0);
  try { const r = await api('/api/portal/quotes', {customer:v('customer'), street:v('street'), plz:v('plz'), city:v('city'), kind:v('kind'), units:+v('units') || 0, access_note:v('access'), service:v('service'), items});
    $('#qmsg').className = 'msg ok'; $('#qmsg').textContent = `${r.id} angelegt`; loadQuotes();
  } catch (err) { $('#qmsg').className = 'msg err'; $('#qmsg').textContent = err.message; }
};

/* Z-Code */
$('#z_sample').onclick = async () => { $('#z_src').value = (await api('/api/zcode/sample')).source; };
$('#z_run').onclick = async () => {
  $('#z_out').innerHTML = '<div class="empty">Analyse läuft …</div>';
  try {
    const z = await api('/api/zcode/analyze', {source:$('#z_src').value, name:$('#z_name').value || null, use_llm:$('#z_llm').checked});
    const li = a => a.length ? a.map(esc).join(', ') : '–';
    $('#z_out').innerHTML = `<h2>${esc(z.object)}</h2><p class="small muted">${z.loc} Zeilen Code</p><p class="small muted" style="margin:12px 0 0">Empfehlung</p><div class="dec">${esc(z.decision_label)}</div>
     <h4 style="margin:14px 0 4px">Fachregel (${esc(z.rule_source)})</h4><p>${esc(z.rule)}</p>
     <h4 style="margin:14px 0 4px">Befunde</h4><ul>${z.findings.map(f => `<li>${esc(f)}</li>`).join('') || '<li>keine Auffälligkeiten</li>'}</ul>
     <dl class="facts"><dt>Liest</dt><dd>${li(z.reads)}</dd><dt>Schreibt</dt><dd>${li(z.writes)}</dd><dt>Aufrufe</dt><dd>${li(z.calls)}</dd><dt>Bedingungen</dt><dd>${z.conditions.length}</dd><dt>Abhängig von</dt><dd>${li(z.dependencies)}</dd></dl>
     <p class="small muted">Gewichtung: Standard ${z.score.std} · Clean Core ${z.score.cc} · Plattform ${z.score.st} · Stilllegen ${z.score.ret}. Ergebnis mit dem Fachbereich bestätigen.</p>`;
  } catch (e) { $('#z_out').innerHTML = `<div class="empty">${esc(e.message)}</div>`; }
};

/* Stammdaten */
async function loadStamm() {
  const st = await api('/api/stock');
  $('#stock').innerHTML = '<tr><th>Lager</th><th>Material</th><th>Bestand</th></tr>' + st.map(s => `<tr><td>${esc(s.name)}</td><td>${esc(META.materials[s.material])}</td><td>${s.qty}</td></tr>`).join('');
  META = await api('/api/meta');
  $('#partners').innerHTML = '<tr><th>Servicepartner</th><th>PLZ-Gebiete</th><th>Kapazität/Woche</th><th>Offen</th><th>Qualität</th><th>Gewerbe</th></tr>' + META.partners.map(p => `<tr><td>${esc(p.name)}</td><td>${esc(p.regions)}</td><td>${p.capacity_week}</td><td>${p.open_jobs}</td><td>${Math.round(p.quality*100)} %</td><td>${p.commercial ? 'ja' : 'nein'}</td></tr>`).join('');
}


/* ---------- Übersicht und Ablöse-Cockpit ---------- */
const MODE_LABEL = {sap:'SAP führend', parallel:'Parallelbetrieb', stegarc:'STEGARC führend', portal:'Portal', app:'STEGARC App'};
function stepMode(proc, modes) { return proc === 'portal' ? 'portal' : proc === 'app' ? 'app' : modes[proc]; }
function flowHTML(modes) {
  return META.steps.map(([n, t, proc]) => { const m = stepMode(proc, modes);
    let short = {sap:'SAP', parallel:'SAP + STEGARC', stegarc:'STEGARC', portal:'Portal', app:'STEGARC App'}[m];
    if (n === 9 && m !== 'sap') short += ' · Faktura SAP';
    return `<div class="fc"><div class="band m-${m}">${esc(short)}</div><div class="nm">${n}. ${esc(t)}<span>${esc(MODE_LABEL[m])}</span></div></div>`; }).join('');
}
const legendHTML = () => ['sap','parallel','stegarc','app','portal'].map(m => `<span><i class="m-${m}"></i>${MODE_LABEL[m]}</span>`).join('');
function modesOf(t) { const m = {}; t.processes.forEach(p => m[p.process] = p.mode); return m; }

async function loadStart() {
  const t = await api('/api/transition'); const ph = t.phases[t.phase];
  $('#s_phase').innerHTML = `<span class="small muted">Aktuelles Szenario</span><b>${esc(ph ? ph.label + ' · ' + ph.when : 'Individuell')}</b>
    <p class="small" style="margin:6px 0 10px">${esc(ph ? ph.text : 'Prozesse einzeln umgestellt.')}</p>
    <span class="big">${Math.round(t.share_stegarc * 100)} %</span><span class="small muted"> der Montageprozesse führt STEGARC · ${t.z_retired.length} von ${t.z_total.length} Z-Objekten entfallen</span>`;
  $('#s_flow').innerHTML = flowHTML(modesOf(t)); $('#s_legend').innerHTML = legendHTML();
}

async function loadTransition() {
  const t = await api('/api/transition'); const modes = modesOf(t);
  $('#t_phases').innerHTML = Object.entries(t.phases).map(([k, p]) => `<button class="ph" data-ph="${k}" aria-pressed="${t.phase === k}"><span class="w">${esc(p.when)}</span><b>${esc(p.label)}</b><p>${esc(p.text)}</p></button>`).join('');
  $('#t_flow').innerHTML = flowHTML(modes); $('#t_legend').innerHTML = legendHTML();
  const open = t.recon.filter(r => r.diff && !r.resolved).length;
  $('#t_kpis').innerHTML = [[Math.round(t.share_stegarc * 100) + ' %', 'Prozesse führt STEGARC'], [`${t.z_retired.length}/${t.z_total.length}`, 'Z-Objekte entfallen'],
    [t.sap_calls_per_order ?? '–', 'SAP-Aufrufe je Auftrag (bisher)'], [open, 'offene Abweichungen']].map(([v, l]) => `<div><b>${esc(v)}</b><span>${esc(l)}</span></div>`).join('');
  $('#t_proc').innerHTML = '<tr><th>Prozess</th><th>System of Record</th><th>Aufträge bisher</th><th>Abstimmung</th><th>Z-Objekte</th></tr>' + t.processes.map(p => `<tr>
    <td><b>${esc(p.label)}</b><div class="small muted">Schritt ${p.step}</div></td>
    <td>${p.fixed ? '<span class="sys" data-s="SAP">SAP bleibt führend</span>' : `<div class="seg">${['sap','parallel','stegarc'].map(m => `<button class="${m}" data-p="${p.process}" data-m="${m}" aria-pressed="${p.mode === m}">${{sap:'SAP', parallel:'Parallel', stegarc:'STEGARC'}[m]}</button>`).join('')}</div>`}</td>
    <td class="small">${p.fixed ? '' : `SAP ${p.runs.sap} · parallel ${p.runs.parallel} · STEGARC ${p.runs.stegarc}`}</td>
    <td class="small">${p.recon.cases ? `${p.recon.cases} Fälle, ${p.recon.diffs} Abweichung(en)${p.recon.open ? `, <b style="color:var(--mag)">${p.recon.open} offen</b>` : ''}` : '–'}</td>
    <td class="small">${p.z.map(z => `<div style="${p.mode === 'stegarc' ? 'text-decoration:line-through;color:var(--soft)' : ''}">${esc(z)}</div>`).join('') || '–'}</td></tr>`).join('');
  $('#t_recon').innerHTML = t.recon.length ? t.recon.map(r => `<div class="rc ${r.diff && !r.resolved ? 'open' : 'ok'}"><b>${esc(META.process_labels[r.process] || r.process)}</b> · ${esc(r.order_id)} · ${r.diff ? (r.resolved ? 'geklärt' : 'Abweichung') : 'Differenz 0'}
    <div class="small">${esc(r.note || '')}</div>${r.diff && !r.resolved ? `<button style="margin-top:6px" data-rc="${r.id}">STEGARC-Regel bestätigen</button>` : ''}</div>`).join('')
    : '<div class="empty">Noch keine Abstimmung. Einen Prozess auf „Parallel“ stellen und ein Angebot annehmen.</div>';
  $('#t_log').innerHTML = t.log.map(l => `<div class="ev">${esc(fmt(l.ts))} · ${esc(l.actor)} · ${esc(META.process_labels[l.process] || l.process)}: ${esc(MODE_LABEL[l.old] || '–')} → ${esc(MODE_LABEL[l.new])}${l.note ? ' · ' + esc(l.note) : ''}</div>`).join('');
}
const tmsg = (txt, ok) => { $('#t_msg').className = 'msg ' + (ok ? 'ok' : 'err'); $('#t_msg').textContent = txt; };
$('#v-abloesung').onclick = async e => {
  const b = e.target.closest('button'); if (!b) return;
  try {
    if (b.dataset.ph) { await api('/api/transition/phase/' + b.dataset.ph, {}); tmsg('Szenario geladen. Neue Aufträge laufen ab jetzt so.', true); }
    else if (b.dataset.p) { if (b.getAttribute('aria-pressed') === 'true') return; await api(`/api/transition/process/${b.dataset.p}`, {mode: b.dataset.m}); tmsg(`${META.process_labels[b.dataset.p]}: ${MODE_LABEL[b.dataset.m]}`, true); }
    else if (b.dataset.rc) { await api(`/api/transition/recon/${b.dataset.rc}/resolve`, {note: 'STEGARC-Regel (Kapazität und Qualität) bestätigt'}); tmsg('Abweichung geklärt.', true); }
    else return;
    loadTransition();
  } catch (err) { tmsg(err.message); }
};
async function phaseBar() {
  try { const t = await api('/api/transition'); const ph = t.phases[t.phase];
    $('#phasebar').innerHTML = `<b>${esc(ph ? 'Szenario ' + ph.label : 'Individuelles Szenario')}</b><span>${Math.round(t.share_stegarc * 100)} % der Montageprozesse führt STEGARC</span>${t.recon.some(r => r.diff && !r.resolved) ? '<span style="color:var(--mag);font-weight:700">Abweichung im Parallelbetrieb offen</span>' : ''}<span class="muted">Ablöse-Cockpit öffnen →</span>`;
  } catch {}
}

(async () => {
  try { META = await api('/api/meta'); $('#q_service').innerHTML = META.services.map(x => `<option>${esc(x)}</option>`).join(''); $('#status').textContent = `${META.sap} · KI: ${META.llm || 'regelbasiert'}`; show(); }
  catch (e) { $('#status').textContent = 'Server nicht erreichbar: ' + e.message; }
  setInterval(() => { if (!document.hidden && !['zcode','portal','abloesung',''].includes(location.hash.slice(1)) && location.hash !== '#start') show(); }, 15000);
})();
}
