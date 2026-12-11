const $ = s => document.querySelector(s);
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const ROLE_NAME = {ceo: 'Geschäftsführung', cfo: 'Finanzen', coo: 'Betrieb', cio: 'IT-Leitung', vertrieb: 'Vertrieb', backoffice: 'Innendienst', dispo: 'Disposition', service: 'Kundenservice', partner: 'Servicepartner', tm: 'Transformation',
  gf: 'Geschäftsführung', finanzen: 'Finanzen', lead: 'Leitung'};
const WL_ROLE = {ceo: 'lead', cfo: 'service', coo: 'dispo', cio: 'lead', vertrieb: 'service', backoffice: 'dispo', dispo: 'dispo', service: 'service', partner: 'dispo', tm: 'lead', gf: 'lead', finanzen: 'service', lead: 'lead'};
let META = null, role = 'dispo', sel = null;
try { role = localStorage.getItem('minol_role') || 'dispo'; } catch {}

async function api(path, body) {
  const r = await STEGARC.call(body === undefined ? 'GET' : 'POST', path, body, ROLE_NAME[role]);
  if (r.status !== 200) throw new Error(r.data.error || 'Fehler ' + r.status);
  return r.data;
}
const eur = v => (+v || 0).toLocaleString('de-DE', {style: 'currency', currency: 'EUR'});
const fmt = t => t ? new Date(t).toLocaleString('de-DE', {dateStyle: 'short', timeStyle: 'short'}) : '–';
const fdate = t => t ? new Date(t).toLocaleDateString('de-DE') : '–';
const sys = l => (l || []).map(s => `<span class="sys" data-s="${esc(s)}">${esc(s)}</span>`).join('');
const chip = (r, label) => `<span class="chip r-${esc(r)}">${esc(label || r)}</span>`;
const MODE_LABEL = {sap: 'Altsystem führt', parallel: 'Parallelbetrieb', stegarc: 'STEGARC führt', app: 'STEGARC App', portal: 'Portal', nachsorge: 'STEGARC'};
const UNIT_LABEL = {offen: 'offen', erledigt: 'erledigt', folgetermin: 'nicht angetroffen', verweigert: 'verweigert', nicht_montierbar: 'nicht montierbar'};

/* ---------- Routing ---------- */
const views = ['cockpit', 'start', 'cases', 'arbeitsplatz', 'board', 'finanzen', 'abloesung', 'uebergang', 'monitor', 'ki', 'protokoll', 'business', 'zcode', 'stamm'];
const loaders = {cockpit: loadCockpit, start: loadStart, cases: loadCases, arbeitsplatz: loadWork, board: loadBoard, finanzen: loadFin, abloesung: loadTransition, uebergang: loadUebergang,
  monitor: loadMonitor, ki: loadKI, protokoll: loadLedger, business: calcBC, zcode: async () => {}, stamm: loadStamm};
function current() { const h = location.hash.slice(1); return views.includes(h) ? h : 'cockpit'; }
function show() {
  const v = current();
  views.forEach(x => $('#v-' + x).hidden = x !== v);
  document.querySelectorAll('#nav a').forEach(a => a.getAttribute('href') === '#' + v ? a.setAttribute('aria-current', 'page') : a.removeAttribute('aria-current'));
  const a = document.querySelector(`#nav a[href="#${v}"]`); $('#crumb').textContent = a ? a.textContent.replace(' ↗', '') : v;
  $('#side').classList.remove('open'); window.scrollTo(0, 0);
  loaders[v]().catch(e => console.error(e));
}
addEventListener('hashchange', show);
$('#role').value = role;
if (!ROLE_NAME[role] || ['gf', 'finanzen', 'lead'].includes(role)) role = {gf: 'ceo', finanzen: 'cfo', lead: 'cio'}[role] || 'ceo';
$('#role').onchange = e => { role = e.target.value; try { localStorage.setItem('minol_role', role); } catch {} sel = null; roleBadge(); const v = current(); loaders[v]().catch(console.error); };
const open = id => { sel = {type: 'order', id}; location.hash === '#arbeitsplatz' ? loadWork() : location.hash = 'arbeitsplatz'; };
async function refreshMeta() { META = await api('/api/meta'); $('#clock').textContent = 'Demo-Datum ' + fdate(META.today) + (META.clock_offset ? ` (+${META.clock_offset} Tage)` : ''); }

/* ---------- Ablauf-Darstellung ---------- */
function stepMode(proc, modes) { return proc === 'app' ? 'app' : modes[proc]; }
function legacyName(proc) { return proc === 'app' ? '' : META.processes[proc].legacy; }
function flowHTML(modes) {
  return META.steps.map(([n, t, proc]) => { const m = stepMode(proc, modes);
    const leg = legacyName(proc);
    let short = {sap: leg === 'Dynamics 365' ? 'Dynamics' : leg, parallel: (leg === 'Dynamics 365' ? 'Dynamics' : leg) + ' + STEGARC', stegarc: 'STEGARC', app: 'STEGARC App'}[m];
    if (proc === 'finanzen') short = {sap: 'SAP FI', parallel: 'SAP FI + STEGARC', stegarc: 'STEGARC'}[m];
    if (proc === 'faktura' && m === 'stegarc' && modes.finanzen !== 'stegarc') short = 'STEGARC → SAP FI';
    return `<div class="fc"><div class="band m-${m}">${esc(short)}</div><div class="nm">${n}. ${esc(t)}<span>${esc(MODE_LABEL[m])}</span></div></div>`; }).join('');
}
const legendHTML = () => ['sap', 'parallel', 'stegarc', 'app'].map(m => `<span><i class="m-${m}"></i>${MODE_LABEL[m]}</span>`).join('');
const modesOf = t => Object.fromEntries(t.processes.map(p => [p.process, p.mode]));
function stepBar(o) {
  return `<div class="steps">${META.steps.map(([n, t]) => { const m = o.systems[n];
    return `<i class="${m ? 'm-' + m : n === o.step && !o.done_at ? 'c' : ''}" title="${n}. ${esc(t)}: ${esc(MODE_LABEL[m] || 'offen')}"></i>`; }).join('')}</div>
    <div class="legend">${['sap', 'parallel', 'stegarc', 'app'].map(m => `<span><i class="m-${m}"></i>${MODE_LABEL[m]}</span>`).join('')}</div>`;
}

/* ---------- Start ---------- */
async function loadStart() {
  const t = await api('/api/transition'); const ph = t.phases[t.phase]; const modes = modesOf(t);
  $('#s_phase').innerHTML = `<span class="small muted">Aktuelles Szenario</span><b>${esc(ph ? ph.label + ' · ' + ph.when : 'Individuell')}</b>
    <p class="small" style="margin:6px 0 10px">${esc(ph ? ph.text : 'Prozesse einzeln umgestellt.')}</p>
    <span class="big">${Math.round(t.share_stegarc * 100)} %</span><span class="small muted"> der Prozesse führt STEGARC · ${t.z_retired.length} von ${t.z_total.length} Z-Objekten entfallen</span>`;
  LANE.t = t; LANE.phase = t.phase; if (!LANE.sap) { try { const w = await api('/api/sapwissen'); LANE.sap = Object.fromEntries(w.processes.map(p => [p.process, p.logic])); } catch {} } renderLanes();
  const stepNow = {heute: 0, layer: 1, entkoppeln: 2, cleancore: 2, ziel: 3}[t.phase] ?? 2;
  document.querySelectorAll('#s_three .st3').forEach(el => { const on = +el.dataset.k === stepNow; el.classList.toggle('on', on);
    el.querySelector('.now')?.remove(); if (on) el.querySelector('h3').insertAdjacentHTML('beforeend', '<span class="now">Minol ist hier</span>'); });
  const leads = (legacy) => META.steps.filter(([, , pr]) => pr !== 'app' && (legacy ? META.processes[pr].legacy === legacy && modes[pr] !== 'stegarc' : modes[pr] !== 'sap')).map(([n]) => n);
  const lst = a => a.length ? 'führt Schritt ' + a.join(', ') : 'führt keinen Schritt';
  const SYS = [['live', 'STEGARC-Engine', 'eigenes ERP', lst(leads(null))], ['live', 'STEGARC App', 'Servicepartner vor Ort', 'führt Schritt 7'],
    ['sim', 'SAP S/4HANA und S/4HANA Service', 'simuliert', lst(leads('SAP'))], ['sim', 'Dynamics 365', 'simuliert', lst(leads('Dynamics 365'))],
    ['sim', 'Minol Connect', 'LoRaWAN, simuliert', 'Funkprüfung bei Abnahme'], ['sim', 'Snowflake', 'simuliert', 'erhält alle Daten'],
    ['src', 'Zendesk', 'Kundenservice', 'Tickets in der Inbox'], ['src', 'Minol direct', 'Kundenportal', 'Anfragen, Angebotslinks']];
  $('#s_systems').innerHTML = SYS.map(([c, n, sub, l]) => `<div class="sysbox ${c}"><b>${esc(n)}</b><span>${esc(sub)}</span><div class="lead">${esc(l)}</div></div>`).join('');
}

/* ---------- Business Cases ---------- */
async function loadCases() {
  const d = await api('/api/cases');
  $('#c_cases').innerHTML = Object.entries(d.cases).map(([k, c]) => `<div class="case"><h3>${esc(c.title)}</h3><p style="margin:0">${esc(c.why)}</p>
    <div class="bill"><b>Abrechnung:</b> ${esc(c.billing_text)}</div><b class="small">Varianten in diesem Case</b><ul>${c.variants.map(v => `<li>${esc(v)}</li>`).join('')}</ul>
    <div class="row">${k === 'eichtausch' ? '<button class="pri" data-scan="1">Eichfristen im Gerätestamm prüfen</button>' : `<button class="pri" data-newlead="${k}">Neue Anfrage für diesen Case</button>`}</div></div>`).join('');
  $('#c_leads').innerHTML = '<tr><th>Anfrage</th><th>Case</th><th>Kunde und Objekt</th><th>Quelle</th><th>Angebot</th><th>Status</th><th></th></tr>' + d.leads.map(l => {
    const q = l.quote; let act = '';
    if (l.status === 'neu') act = `<button class="pri" data-quote="${esc(l.id)}">Angebot erstellen</button>`;
    else if (q && q.status === 'offen') act = `<button class="pri" data-accept="${esc(q.id)}">Annehmen (Innendienst)</button> <a class="btn" href="angebot.html?t=${encodeURIComponent(q.link)}" target="_blank" rel="noopener">Angebotslink öffnen</a>`;
    else if (l.order) act = `<button data-open="${esc(l.order.id)}">${esc(l.order.id)} öffnen</button>`;
    return `<tr><td><b>${esc(l.id)}</b></td><td>${esc(d.cases[l.case_type].short)}</td><td>${esc(l.customer)}<div class="small muted">${esc(l.street)}, ${esc(l.city)} · ${l.units} Einheiten</div></td>
      <td class="small">${esc(l.source)}</td><td class="small">${q ? `${esc(q.id)}<br>einmalig ${eur(q.once)}${q.year ? `<br>jährlich ${eur(q.year)}` : ''}` : '–'}</td>
      <td>${chip(l.order ? (l.order.done_at ? 'bezahlt' : 'offen') : 'offen', l.order ? (l.order.done_at ? 'abgeschlossen' : 'Schritt ' + l.order.step) : l.status)}</td><td>${act}</td></tr>`; }).join('');
}
$('#v-cases').onclick = async e => {
  const b = e.target.closest('button'); if (!b) return;
  const msg = (t, ok) => { $('#c_msg').className = 'msg ' + (ok ? 'ok' : 'err'); $('#c_msg').textContent = t; };
  try {
    if (b.dataset.newlead) { const r = await api('/api/leads', {case_type: b.dataset.newlead}); msg(`Anfrage ${r.id} angelegt`, true); }
    else if (b.dataset.quote) { const r = await api(`/api/leads/${b.dataset.quote}/quote`, {}); msg(`Angebot ${r.id} erstellt`, true); }
    else if (b.dataset.accept) { const o = await api(`/api/quotes/${b.dataset.accept}/accept`, {}); msg(`Auftrag ${o.id} angelegt: ${o.status}`, true); }
    else if (b.dataset.scan) { const r = await api('/api/calibration/scan', {}); msg(r.orders.length ? `Eichtausch-Auftrag ${r.orders.join(', ')} aus dem Gerätestamm erzeugt` : 'Keine ablaufenden Eichfristen ohne Auftrag', true); }
    else if (b.dataset.open) return open(b.dataset.open);
    else return;
    loadCases();
  } catch (err) { msg(err.message); }
};
$('#pform').onsubmit = async e => {
  e.preventDefault(); const v = id => $('#p_' + id).value.trim();
  const items = ['HKV', 'WZK', 'WZW', 'RWM', 'WMZ'].map(m => ({material: m, per_unit: +v(m) || 0})).filter(i => i.per_unit > 0);
  try { const r = await api('/api/portal/leads', {case_type: v('case'), customer: v('customer'), street: v('street'), plz: v('plz'), city: v('city'),
      units: +v('units'), heating: v('heating'), payment: v('payment'), items});
    $('#p_msg').className = 'msg ok'; $('#p_msg').textContent = `Anfrage ${r.id} angelegt`; loadCases();
  } catch (err) { $('#p_msg').className = 'msg err'; $('#p_msg').textContent = err.message; }
};

/* ---------- Inbox ---------- */
async function loadWork() {
  phaseBar();
  const [k, wl] = await Promise.all([api('/api/kpis'), api('/api/worklist?role=' + WL_ROLE[role])]);
  $('#kpis').innerHTML = [['Aufträge offen', k.open], ['Entscheidung nötig', k.decisions], ['dringend', k.urgent], ['Abgeschlossen', k.done], ['Offene Posten', eur(k.open_items)]]
    .map(([l, v]) => `<div><b>${esc(v)}</b><span>${esc(l)}</span></div>`).join('');
  $('#worklist').innerHTML = wl.length ? wl.map(w => `<button class="item" data-t="${w.type}" data-id="${esc(w.id)}" aria-pressed="${!!sel && sel.id === w.id}">
    <span class="flag ${w.prio === 'dringend' ? 'dr' : ''}">${esc(w.prio)}</span><b>${esc(w.title)}</b><span class="small muted">${esc(w.sub)}</span><div>${sys(w.systems)}</div></button>`).join('')
    : '<div class="empty">Nichts offen. Unter „Business Cases“ eine Anfrage anlegen.</div>';
  if (sel) openItem(sel.type, sel.id);
}
$('#worklist').onclick = e => { const b = e.target.closest('.item'); if (b) openItem(b.dataset.t, b.dataset.id); };

async function openItem(type, id) {
  sel = {type, id};
  document.querySelectorAll('#worklist .item').forEach(b => b.setAttribute('aria-pressed', b.dataset.id === id));
  if (type === 'order') return renderOrder(await api('/api/orders/' + id));
  if (type === 'lead') { location.hash = 'cases'; return; }
  if (type === 'recon') { location.hash = 'abloesung'; return; }
  const t = await api('/api/tickets/' + id);
  $('#detail').innerHTML = `<h2>${esc(t.subject)}</h2><dl class="facts"><dt>Ticket</dt><dd>${esc(t.id)} (Zendesk)</dd><dt>Kunde</dt><dd>${esc(t.customer)}</dd><dt>Anliegen</dt><dd>${esc(t.body)}</dd>
    <dt>Aufträge</dt><dd>${t.related_orders.map(o => `<a href="#" data-open="${esc(o.id)}">${esc(o.id)}</a> Schritt ${o.step}: ${esc(o.status)}`).join('<br>') || 'keine'}</dd></dl>
    <div class="row"><button class="pri" id="cp">STEGARC-Assistent: zusammenfassen</button></div><div id="cpout"></div>`;
  $('#cp').onclick = () => copilot('ticket', id);
}
$('#detail').addEventListener('click', e => { const a = e.target.closest('[data-open]'); if (a) { e.preventDefault(); open(a.dataset.open); } });

function techOptions(o) { return META.technicians.filter(t => t.partner_id === o.partner_id).map(t => `<option value="${t.id}">${esc(t.name)}</option>`).join(''); }
function defaultDate(days = 3) { const d = new Date(META.today); d.setDate(d.getDate() + days); return d.toISOString().slice(0, 10) + 'T09:00'; }

function actionBox(o) {
  if (o.done_at && o.step === 4) return `<div class="box">${chip('abgelehnt', 'abgelehnt')} Auftrag wegen Bonität abgelehnt.</div>`;
  if (o.done_at) return `<div class="box calm"><h4>Abgeschlossen am ${fdate(o.done_at)}</h4>Alle Rechnungen bezahlt, Folgeprozesse geplant.</div>`;
  const s = o.step;
  if (s === 4) return `<div class="box"><h4>Prüfungen</h4><table>${o.checks.map(c => `<tr><td><b>${esc(c.label)}</b><div class="small muted">${esc(c.note)}</div></td>
    <td>${chip(c.result)}<div class="small muted">${sys([c.system])}</div></td><td>${['ok', 'freigegeben'].includes(c.result) ? '' :
    Object.entries(META.decisions[c.code] || {}).map(([k, l]) => `<button data-decide="${c.code}" data-d="${k}" class="${k === 'reject' ? '' : 'pri'}" style="margin:2px">${esc(l)}</button>`).join('')}</td></tr>`).join('')}</table></div>`;
  if (s === 6 && !o.partner_id) return `<div class="box"><h4>Servicepartner wählen</h4><p class="small">Regel: Region, Gewerbe nur zertifiziert, Rauchwarnmelder nur mit DIN-14676-Fachkraft, Score aus Qualität und freier Kapazität.</p>
    <table><tr><th>Servicepartner</th><th>Score</th><th>frei</th><th></th></tr>${o.partner_proposals.map(x => `<tr><td>${esc(x.partner.name)}<div class="small muted">Qualität ${Math.round(x.partner.quality * 100)} %${x.reasons.length ? ' · ' + esc(x.reasons.join(', ')) : ''}</div></td>
    <td>${x.score}</td><td>${Math.round(x.free_ratio * 100)} %</td><td>${x.eligible ? `<button class="pri" data-partner="${x.partner.id}">Zuweisen</button>` : '<span class="small muted">nicht zulässig</span>'}</td></tr>`).join('') || '<tr><td colspan=4>Kein Partner in der Region</td></tr>'}</table></div>`;
  if ((s === 6 && !o.appointment) || (s === 7 && o.status === 'Folgetermin nötig') || (s === 6 && o.appointment && !o.confirm_token && false))
    return `<div class="box"><h4>${s === 7 ? 'Folgetermin vereinbaren' : 'Wartet auf Annahme durch ' + esc(o.partner?.name)}</h4><p class="small">${s === 7 ? 'Offene Einheiten: ' + o.units.filter(u => !['erledigt', 'nicht_montierbar'].includes(u.status)).map(u => u.name).join(', ') + '. ' : ''}Normalerweise in der Servicepartner-App. Für die Demo hier erfassen:</p>
    <div class="row"><select id="a_tech" style="width:auto">${techOptions(o)}</select><input id="a_date" type="datetime-local" value="${defaultDate(s === 7 ? 2 : 3)}" style="width:auto"><button class="pri" data-acceptpartner="1">${s === 7 ? 'Folgetermin vorschlagen' : 'Annahme und Termin erfassen'}</button></div></div>`;
  if (s === 6) { const link = o.confirm_token ? new URL(`termin.html?o=${encodeURIComponent(o.id)}&t=${encodeURIComponent(o.confirm_token)}`, location.href).href : null;
    return `<div class="box"><h4>Termin ${fmt(o.appointment)} beim Kunden bestätigen</h4>${link ? `<p class="small">Bestätigungslink an die Verwaltung (STEGARC), Mieterankündigung als Aushang und Mail:<br><a href="${esc(link)}" target="_blank" rel="noopener" style="overflow-wrap:anywhere">${esc(link)}</a></p>` : '<p class="small">Altprozess: Anschreiben aus SAP (Z_TERMIN_MAIL), Bestätigung per Telefon.</p>'}
    <button data-a="confirm">Telefonisch bestätigt</button></div>`; }
  if (s === 7) return `<div class="box"><h4>Montage vor Ort · Besuch ${o.visits || 1} · ${esc(o.technician?.name || '')}</h4><p class="small">Erfassung je Einheit in der Servicepartner-App. Für die Demo kann der Besuch mit typischen Varianten durchgespielt werden: eine Einheit nicht angetroffen, Mehrmenge, Fernfühler, defektes Gerät.</p>
    <div class="row"><a class="btn pri" href="mobile.html" target="_blank" rel="noopener">Servicepartner-App öffnen</a><button data-a="simulate">Besuch durchspielen (Demo)</button></div></div>`;
  if (s === 9) return `<div class="box"><h4>${esc(o.status)}</h4><p class="small">${esc(o.blocked_reason || '')}</p><div class="row"><button class="pri" data-rework="gateway">Gateway nachrüsten (Nachtrag)</button><button data-rework="relearn">Geräte neu anlernen</button></div></div>`;
  if (s === 11) return `<div class="box"><h4>Zahlung offen</h4>${o.invoices.map(invRow).join('')}<a class="small" href="#finanzen">Alle Rechnungen und Demo-Uhr →</a></div>`;
  return `<div class="box calm"><b>${esc(o.status)}</b></div>`;
}
function invRow(i) {
  return `<div class="small" style="margin:6px 0"><b>${esc(i.id)}</b> ${eur(i.gross)} brutto · bezahlt ${eur(i.paid)} · ${chip(i.status)} · fällig ${fdate(i.due)} · ${esc(i.method)} · ${esc(i.einvoice)}
    <div class="row" style="margin-top:4px">${i.status !== 'bezahlt' ? `<button data-pay="${esc(i.id)}" data-amt="${(i.gross - i.paid).toFixed(2)}">Zahlungseingang buchen</button><button data-paypart="${esc(i.id)}" data-amt="${((i.gross - i.paid) / 2).toFixed(2)}">Teilzahlung 50 %</button>` : ''}
    ${i.payments?.some(p => p.method === 'SEPA-Lastschrift') && i.status === 'bezahlt' ? `<button data-return="${esc(i.id)}">Rücklastschrift</button>` : ''}</div></div>`;
}

function renderOrder(o) {
  const p = o.property, devs = o.devices.filter(d => d.status === 'montiert');
  const plan = Object.entries(o.totals).map(([k, n]) => `${n} × ${esc(k)}`).join(', ');
  const ist = Object.entries(devs.reduce((a, d) => (a[d.kind] = (a[d.kind] || 0) + 1, a), {})).map(([k, n]) => `${n} × ${esc(k)}`).join(', ');
  const docs = [o.sap_sales_order && `<span class="sys" data-s="SAP">SAP</span> Kundenauftrag ${esc(o.sap_sales_order)}`, o.st_sales_order && `<span class="sys" data-s="STEGARC">STEGARC</span> Kundenauftrag ${esc(o.st_sales_order)}`,
    o.sap_service_order && `<span class="sys" data-s="SAP">SAP</span> Serviceauftrag ${esc(o.sap_service_order)}`, o.st_service_order && `<span class="sys" data-s="STEGARC">STEGARC</span> Montageauftrag ${esc(o.st_service_order)}`,
    ...o.contracts.map(c => `${esc(c.kind)} ${esc(c.id)} (${esc(c.status)}${c.annual ? ', ' + eur(c.annual) + ' je Jahr' : ''})`),
    ...o.invoices.map(i => `Rechnung ${esc(i.id)} ${eur(i.gross)}`), ...o.credit_notes.map(c => `Gutschrift ${esc(c.id)} an Servicepartner ${eur(c.net)}`)].filter(Boolean).join('<br>');
  $('#detail').innerHTML = `<div class="row" style="justify-content:space-between"><h2>${esc(o.id)} · ${esc(p.street)}, ${esc(p.city)}</h2><span>${o.priority === 'dringend' ? chip('fehlt', 'dringend') : ''} ${chip('offen', o.case.short)}</span></div>
   ${stepBar(o)}<div class="small muted">Schritt ${o.step} von 12: ${esc(o.step_name)} · ${esc(o.status)}</div>
   ${actionBox(o)}<p class="msg" id="omsg"></p>
   <dl class="facts"><dt>Kunde</dt><dd>${esc(o.customer.name)} · ${o.customer.existing ? 'Bestandskunde' : 'Neukunde'} · ${esc(o.customer.payment)}</dd>
   <dt>Objekt</dt><dd>${esc(p.kind)}, ${p.units} Nutzeinheiten, ${esc(p.heating)}, Funk ${p.radio_coverage || p.has_gateway ? 'vorhanden' : 'nicht vorhanden'} · ${esc(p.access_note || '')}</dd>
   <dt>Abrechnung</dt><dd>${esc(META.billing[o.billing])}${o.maintenance ? ' mit Wartung' : ''}</dd>
   <dt>Geräte</dt><dd>Plan ${plan}${devs.length ? `<br>Ist ${ist}` : ''}</dd>
   <dt>Servicepartner</dt><dd>${esc(o.partner?.name || '–')}${o.technician ? ' · ' + esc(o.technician.name) : ''}${o.appointment ? ' · Termin ' + fmt(o.appointment) : ''}</dd>
   <dt>Belege</dt><dd>${docs || '–'}</dd></dl>
   ${o.units.length && o.step >= 7 ? `<details ${o.step === 7 ? 'open' : ''}><summary>Einheiten (${o.units.filter(u => u.status === 'erledigt').length}/${o.units.length} erledigt)</summary><div class="unitgrid">${o.units.map(u => `<div class="ug"><b>${esc(u.name)}</b>${chip(u.status, UNIT_LABEL[u.status])}<div class="muted">${Object.entries(u.plan).map(([k, n]) => `${u.scanned[k] || 0}/${n} ${k}`).join(' · ')}</div>${u.note ? `<div class="muted">${esc(u.note)}</div>` : ''}</div>`).join('')}</div></details>` : ''}
   ${o.followups.length ? `<h4 style="margin:14px 0 6px">Folgeprozesse</h4>${o.followups.map(f => `<div class="small">${fdate(f.due)} · <b>${esc(f.kind)}</b> · ${esc(f.note)} ${sys([f.system])}</div>`).join('')}` : ''}
   ${o.invoices.length && o.step !== 11 ? `<h4 style="margin:14px 0 6px">Rechnungen</h4>${o.invoices.map(invRow).join('')}` : ''}
   <div class="row" style="margin-top:12px"><button id="cp">STEGARC-Assistent: nächster Schritt</button></div><div id="cpout"></div>
   <details style="margin-top:14px"><summary>Verlauf (${o.events.length})</summary>${o.events.slice().reverse().map(e => `<div class="ev ${esc(e.kind)}"><b>${fmt(e.ts)}</b> · ${esc(e.actor)} · <span class="sys" data-s="${esc(e.system)}">${esc(e.system)}</span><br>${esc(e.text)}</div>`).join('')}</details>`;
  const d = $('#detail'), msg = t => { $('#omsg').className = 'msg err'; $('#omsg').textContent = t; };
  const run = async (path, body) => { try { renderOrder(await api(path, body)); loadWorkSilent(); } catch (err) { msg(err.message); } };
  const runPlain = async (path, body) => { try { await api(path, body); renderOrder(await api('/api/orders/' + o.id)); loadWorkSilent(); } catch (err) { msg(err.message); } };
  d.querySelectorAll('[data-decide]').forEach(b => b.onclick = () => run(`/api/orders/${o.id}/decide`, {code: b.dataset.decide, decision: b.dataset.d}));
  d.querySelectorAll('[data-partner]').forEach(b => b.onclick = () => run(`/api/orders/${o.id}/partner`, {partner_id: b.dataset.partner}));
  d.querySelectorAll('[data-a]').forEach(b => b.onclick = () => { b.disabled = true; run(`/api/orders/${o.id}/${b.dataset.a}`, {}); });
  d.querySelectorAll('[data-rework]').forEach(b => b.onclick = () => run(`/api/orders/${o.id}/rework`, {action: b.dataset.rework}));
  d.querySelectorAll('[data-acceptpartner]').forEach(b => b.onclick = () => run(`/api/orders/${o.id}/accept`, {technician_id: $('#a_tech').value, appointment: $('#a_date').value}));
  d.querySelectorAll('[data-pay],[data-paypart]').forEach(b => b.onclick = () => runPlain(`/api/invoices/${b.dataset.pay || b.dataset.paypart}/pay`, {amount: +b.dataset.amt, method: 'Überweisung'}));
  d.querySelectorAll('[data-return]').forEach(b => b.onclick = () => runPlain(`/api/invoices/${b.dataset.return}/return`, {}));
  $('#cp').onclick = () => copilot('order', o.id);
}
async function loadWorkSilent() { const s = sel; sel = null; await loadWork(); sel = s; document.querySelectorAll('#worklist .item').forEach(b => b.setAttribute('aria-pressed', !!s && b.dataset.id === s.id)); refreshMeta(); }
async function copilot(kind, id) {
  $('#cpout').innerHTML = '<div class="copilot">Wird zusammengefasst …</div>';
  try { const c = await api(`/api/copilot/${kind}/${encodeURIComponent(id)}`, {});
    $('#cpout').innerHTML = `<div class="copilot"><b>STEGARC-Assistent (${esc(c.source)}):</b> ${esc(c.text || c.hint)}${c.text ? `<br><b>Nächster Schritt:</b> ${esc(c.hint)}` : ''}</div>`;
  } catch (e) { $('#cpout').innerHTML = `<div class="copilot">${esc(e.message)}</div>`; }
}
async function phaseBar() {
  try { const t = await api('/api/transition'); const ph = t.phases[t.phase];
    $('#phasebar').innerHTML = `<b>${esc(ph ? 'Szenario ' + ph.label : 'Individuelles Szenario')}</b><span>${Math.round(t.share_stegarc * 100)} % der Prozesse führt STEGARC</span>${t.recon.some(r => r.diff && !r.resolved) ? '<span style="color:var(--dark);font-weight:700">Abweichung im Parallelbetrieb offen</span>' : ''}<span class="muted">Ablöse-Cockpit →</span>`;
  } catch {}
}

/* ---------- Prozessboard ---------- */
async function loadBoard() {
  const [os, t] = await Promise.all([api('/api/orders'), api('/api/transition')]); const modes = modesOf(t);
  $('#board').innerHTML = META.steps.map(([n, title, proc]) => { const m = stepMode(proc, modes);
    const here = os.filter(o => o.step === n && (n === 12 || !o.done_at));
    return `<div class="col" style="border-top-color:${{sap: '#3a5f8f', parallel: '#6a45f0', stegarc: '#6a45f0', app: '#6a45f0'}[m]}"><h4>${n}. ${esc(title)}<br><span class="small muted">${esc(MODE_LABEL[m])}</span></h4>
      ${here.map(o => `<button class="item" data-open="${esc(o.id)}"><b>${esc(o.id)}</b><span class="small">${esc(o.case_short)} · ${esc(o.city)}</span><br><span class="small muted">${esc(o.status)}</span>${o.priority === 'dringend' ? ' ' + chip('fehlt', 'dringend') : ''}</button>`).join('') || '<p class="small muted" style="margin:4px">leer</p>'}</div>`; }).join('');
}
$('#board').onclick = e => { const b = e.target.closest('[data-open]'); if (b) open(b.dataset.open); };

/* ---------- Finanzen ---------- */
async function loadFin() {
  await refreshMeta();
  const [inv, sap] = await Promise.all([api('/api/invoices'), api('/api/sap')]);
  $('#f_today').textContent = 'Demo-Datum ' + fdate(META.today);
  const open_ = inv.filter(i => i.status !== 'bezahlt');
  $('#f_kpis').innerHTML = [['Rechnungen', inv.length], ['offen', open_.length], ['offene Posten', eur(open_.reduce((a, i) => a + i.gross - i.paid, 0))],
    ['in Mahnung', inv.filter(i => i.dunning).length], ['bezahlt', eur(inv.reduce((a, i) => a + Math.max(i.paid, 0), 0))]].map(([l, v]) => `<div><b>${esc(v)}</b><span>${esc(l)}</span></div>`).join('');
  $('#f_inv').innerHTML = '<tr><th>Rechnung</th><th>Kunde</th><th>Art</th><th>Brutto</th><th>Bezahlt</th><th>Fällig</th><th>Zahlweise</th><th>Format</th><th>Status</th><th></th></tr>' + inv.map(i => `<tr>
    <td><b>${esc(i.id)}</b><div class="small"><a href="#" data-open="${esc(i.order_id)}">${esc(i.order_id)}</a> · ${sys([i.system === 'stegarc' ? 'STEGARC' : 'SAP'])}</div></td><td>${esc(i.customer)}</td><td>${esc(i.kind)}</td>
    <td>${eur(i.gross)}</td><td>${eur(i.paid)}</td><td>${fdate(i.due)}</td><td>${esc(i.method)}</td><td class="small">${esc(i.einvoice)}</td><td>${chip(i.status)}</td>
    <td>${i.status !== 'bezahlt' ? `<button data-pay="${esc(i.id)}" data-amt="${(i.gross - i.paid).toFixed(2)}">Zahlung buchen</button> <button data-pay="${esc(i.id)}" data-amt="${((i.gross - i.paid) / 2).toFixed(2)}">50 %</button>` : (i.method === 'Lastschrift' ? `<button data-return="${esc(i.id)}">Rücklastschrift</button>` : '')}</td></tr>`).join('');
  $('#f_fi').innerHTML = '<tr><th>Beleg</th><th>Art</th><th>Referenz</th><th>Betrag</th><th>Zeit</th></tr>' + sap.fi.map(f => `<tr><td>${esc(f.id)}</td><td>${esc(f.kind)}</td><td>${esc(f.ref)}</td><td>${eur(f.amount)}</td><td class="small">${fmt(f.created_at)}</td></tr>`).join('');
}
$('#v-finanzen').onclick = async e => {
  const a = e.target.closest('[data-open]'); if (a) { e.preventDefault(); return open(a.dataset.open); }
  const b = e.target.closest('button'); if (!b) return;
  const msg = (t, ok) => { $('#f_msg').className = 'msg ' + (ok ? 'ok' : 'err'); $('#f_msg').textContent = t; };
  try {
    if (b.dataset.clock) { const r = await api('/api/clock', b.dataset.clock === 'reset' ? {reset: true} : {days: +b.dataset.clock}); msg(`Demo-Datum ${fdate(r.today)}, ${r.processed} Vorgänge im Zahl- und Mahnlauf`, true); }
    else if (b.id === 'f_run') { const r = await api('/api/finance/run', {}); msg(`${r.processed} Vorgänge im Zahl- und Mahnlauf`, true); }
    else if (b.dataset.pay) { await api(`/api/invoices/${b.dataset.pay}/pay`, {amount: +b.dataset.amt}); msg('Zahlung gebucht', true); }
    else if (b.dataset.return) { await api(`/api/invoices/${b.dataset.return}/return`, {}); msg('Rücklastschrift gebucht', true); }
    loadFin();
  } catch (err) { msg(err.message); }
};

/* ---------- Ablöse-Cockpit ---------- */
async function loadTransition() {
  const t = await api('/api/transition'); const modes = modesOf(t);
  $('#t_phases').innerHTML = Object.entries(t.phases).map(([k, p]) => `<button class="ph" data-ph="${k}" aria-pressed="${t.phase === k}"><span class="w">${esc(p.when)}</span><b>${esc(p.label)}</b><p>${esc(p.text)}</p></button>`).join('');
  $('#t_flow').innerHTML = flowHTML(modes); $('#t_legend').innerHTML = legendHTML();
  const open_ = t.recon.filter(r => r.diff && !r.resolved).length;
  $('#t_kpis').innerHTML = [[Math.round(t.share_stegarc * 100) + ' %', 'Prozesse führt STEGARC'], [`${t.z_retired.length}/${t.z_total.length}`, 'Z-Objekte entfallen'],
    [t.sap_calls_per_order ?? '–', 'Altsystem-Zugriffe je Auftrag'], [open_, 'offene Abweichungen']].map(([v, l]) => `<div><b>${esc(v)}</b><span>${esc(l)}</span></div>`).join('');
  $('#t_proc').innerHTML = '<tr><th>Prozess</th><th>System of Record</th><th>Aufträge</th><th>Abstimmung</th><th>Z-Objekte</th></tr>' + t.processes.map(p => `<tr>
    <td><b>${esc(p.label)}</b><div class="small muted">${p.steps.length ? 'Schritt ' + p.steps.join(', ') : (p.chain === 'einkauf' ? 'Einkauf' : 'Abrechnungskette')} · heute ${esc(p.legacy)}</div></td>
    <td>${p.fixed ? '<span class="sys" data-s="SAP">SAP FI bleibt führend</span>' : `<div class="seg">${['sap', 'parallel', 'stegarc'].map(m => `<button class="${m}" data-p="${p.process}" data-m="${m}" aria-pressed="${p.mode === m}">${{sap: p.legacy === 'Dynamics 365' ? 'Dynamics' : 'SAP', parallel: 'Parallel', stegarc: 'STEGARC'}[m]}</button>`).join('')}</div>`}</td>
    <td class="small">${p.fixed ? '' : `Alt ${p.runs.sap} · par. ${p.runs.parallel} · STEGARC ${p.runs.stegarc}`}</td>
    <td class="small">${p.recon.cases ? `${p.recon.cases} Fälle, ${p.recon.diffs} Abw.${p.recon.open ? `, <b style="color:var(--mag)">${p.recon.open} offen</b>` : ''}` : '–'}</td>
    <td class="small">${p.z.map(z => `<div style="${p.mode === 'stegarc' ? 'text-decoration:line-through;color:var(--soft)' : ''}">${esc(z)}</div>`).join('') || '–'}</td></tr>`).join('');
  $('#t_recon').innerHTML = t.recon.length ? t.recon.map(r => `<div class="rc ${r.diff && !r.resolved ? 'open' : 'ok'}"><b>${esc(META.processes[r.process]?.label || r.process)}</b> · ${esc(r.order_id || '')} · ${r.diff ? (r.resolved ? 'geklärt' : 'Abweichung') : 'Differenz 0'}
    <div class="small">${esc(r.note || '')}</div>${r.diff && !r.resolved ? `<button style="margin-top:6px" data-rc="${r.id}">STEGARC-Regel bestätigen</button>` : ''}</div>`).join('')
    : '<div class="empty">Noch keine Abstimmung. Einen Prozess auf „Parallel“ stellen und einen Auftrag durchspielen.</div>';
  $('#t_log').innerHTML = t.log.map(l => `<div class="ev">${fmt(l.ts)} · ${esc(l.actor)} · ${esc(META.processes[l.process]?.label || l.process)}: ${esc(MODE_LABEL[l.old] || '–')} → ${esc(MODE_LABEL[l.new])}${l.note ? ' · ' + esc(l.note) : ''}</div>`).join('');
}
$('#v-abloesung').onclick = async e => {
  const b = e.target.closest('button'); if (!b) return;
  const msg = (t, ok) => { $('#t_msg').className = 'msg ' + (ok ? 'ok' : 'err'); $('#t_msg').textContent = t; };
  try {
    if (b.dataset.ph) { await api('/api/transition/phase/' + b.dataset.ph, {}); msg('Szenario geladen. Neue Aufträge laufen ab jetzt so.', true); }
    else if (b.dataset.p) { if (b.getAttribute('aria-pressed') === 'true') return; await api(`/api/transition/process/${b.dataset.p}`, {mode: b.dataset.m}); msg(`${META.processes[b.dataset.p].label}: ${MODE_LABEL[b.dataset.m]}`, true); }
    else if (b.dataset.rc) { await api(`/api/transition/recon/${b.dataset.rc}/resolve`, {note: 'STEGARC-Regel bestätigt'}); msg('Abweichung geklärt.', true); }
    else return;
    META = await api('/api/meta'); loadTransition();
  } catch (err) { msg(err.message); }
};

/* ---------- Monitoring ---------- */
async function loadMonitor() {
  const m = await api('/api/monitor');
  $('#m_infra').innerHTML = m.infra.map(s => `<div class="inf ${s.status}"><div class="row" style="justify-content:space-between"><b>${esc(s.name)}</b>${s.simulated ? '<span class="sim">simuliert</span>' : '<span class="sim" style="color:#6a45f0">live</span>'}</div>
    <div class="small muted">${esc(s.role)}</div><div class="lat">${s.latency_ms != null ? s.latency_ms + ' ms' : '–'}</div><div class="small">${esc(s.note)}</div></div>`).join('');
  const k = m.process.kpi;
  $('#m_kpi').innerHTML = [['offene Aufträge', k.open_orders], ['abgeschlossen', k.done_orders], ['Ø Durchlauf (Tage)', k.avg_cycle_days ?? '–'],
    ['Erstbesuch-Quote', k.first_visit_rate != null ? Math.round(k.first_visit_rate * 100) + ' %' : '–'], ['Funkquote', k.radio_rate != null ? (k.radio_rate * 100).toFixed(1) + ' %' : '–'],
    ['offene Posten', eur(k.open_items)]].map(([l, v]) => `<div><b>${esc(v)}</b><span>${esc(l)}</span></div>`).join('');
  const max = Math.max(1, ...m.process.by_step.map(s => s.count));
  $('#m_steps').innerHTML = m.process.by_step.map(s => `<div class="hb" style="grid-template-columns:190px minmax(0,1fr) auto"><span class="small">${s.step}. ${esc(s.name)}</span><div class="bar"><i style="width:${s.count / max * 100}%;background:#6a45f0"></i></div><span class="small">${s.count}${s.max_age_h ? ` · max ${s.max_age_h} h` : ''}</span></div>`).join('');
  $('#m_alerts').innerHTML = m.process.alerts.length ? m.process.alerts.map(a => `<div class="alert"><span class="sev ${a.severity}">${esc(a.severity)}</span><div><b>${esc(a.title)}</b><div class="small">${esc(a.text)}</div></div>${a.order ? `<button data-open="${esc(a.order)}">öffnen</button>` : ''}</div>`).join('') : '<div class="empty">Keine Alarme</div>';
  const sf = m.snowflake;
  $('#m_sfconn').textContent = sf.connection;
  $('#m_sftables').innerHTML = '<tr><th>Tabelle</th><th>Zeilen</th></tr>' + sf.tables.map(t => `<tr><td>${esc(t.name)}</td><td>${t.rows}</td></tr>`).join('');
  $('#m_sfviews').innerHTML = sf.views.map(v => `<details><summary class="small">${esc(v.name)}</summary><pre class="sql">${esc(v.sql)}</pre></details>`).join('');
  $('#m_sfsyncs').innerHTML = sf.syncs.length ? sf.syncs.map(s => `<div class="small">${fmt(s.ts)} · ${s.rows} Zeilen · ${s.ms} ms</div>`).join('') : '<div class="empty">Noch kein Export</div>';
  $('#m_sfin').innerHTML = sf.inbound.map(i => `<b>${esc(i.name)}</b><br>${esc(i.text)}`).join('<br>');
}
$('#v-monitor').onclick = async e => {
  const b = e.target.closest('button'); if (!b) return;
  if (b.dataset.open) return open(b.dataset.open);
  if (b.id === 'm_sfsync') { b.disabled = true; await api('/api/snowflake/sync', {}); b.disabled = false; loadMonitor(); }
};

/* ---------- Protokoll ---------- */
let LEDGER = null;
async function loadLedger() { LEDGER = await api('/api/ledger'); renderLedger(); }
function renderLedger() {
  if (!LEDGER) return;
  const price = Math.max(0, +$('#l_price').value || 0);
  const n = s => (LEDGER.by_system.find(r => r.system === s) || {n: 0}).n;
  const total = LEDGER.by_system.reduce((a, r) => a + r.n, 0), alt = n('SAP') + n('Dynamics 365');
  const da = LEDGER.rows.filter(r => r.system === 'SAP' && /angelegt|gebucht|erzeugt/.test(r.text)).length;
  $('#l_kpis').innerHTML = [[total, 'Aktionen'], [alt, 'Zugriffe auf Altsysteme'], [da, 'SAP-Belege aus Fremdsystemen: Digital Access prüfen'], [n('STEGARC') + n('STEGARC App'), 'in STEGARC'], [eur(alt * price), 'Beispielkosten Altsystem-Zugriffe']].map(([v, l]) => `<div><b>${esc(v)}</b><span>${esc(l)}</span></div>`).join('');
  const max = Math.max(1, ...LEDGER.per_order.map(o => (o.sap || 0) + (o.stegarc || 0)));
  $('#l_orders').innerHTML = LEDGER.per_order.length ? LEDGER.per_order.map(o => `<div class="hb"><span>${esc(o.id)}</span><div class="bar"><i style="width:${(o.sap || 0) / max * 100}%;background:#3a5f8f"></i><i style="width:${(o.stegarc || 0) / max * 100}%;background:#6a45f0"></i></div><span class="small">Alt ${o.sap || 0} · STEGARC ${o.stegarc || 0}</span></div>`).join('')
    + '<div class="legend"><span><i class="m-sap"></i>Altsysteme</span><span><i class="m-stegarc"></i>STEGARC</span></div>' : '<div class="empty">Noch keine Aufträge</div>';
  $('#l_sys').innerHTML = `<table><tr><th>System</th><th>Weg</th><th>Aktionen</th></tr>${LEDGER.by_system.map(r => `<tr><td><span class="sys" data-s="${esc(r.system)}">${esc(r.system)}</span></td><td>${esc(LEDGER.paths[r.system] || r.system)}</td><td>${r.n}</td></tr>`).join('')}</table>`;
  $('#l_rows').innerHTML = '<tr><th>Zeit</th><th>Auftrag</th><th>Person</th><th>System</th><th>Weg</th><th>Aktion</th></tr>' + LEDGER.rows.slice(0, 150).map(r => `<tr><td class="small">${fmt(r.ts)}</td><td>${esc(r.order_id || '')}</td><td>${esc(r.actor)}</td><td><span class="sys" data-s="${esc(r.system)}">${esc(r.system)}</span></td><td class="small">${esc(r.path)}</td><td>${esc(r.text)}</td></tr>`).join('');
}
$('#l_price').oninput = renderLedger;

/* ---------- Kosten über zehn Jahre (Modell aus dem Faktencheck) ---------- */
let BC_CASE = 'best';
function bcDefaults() { document.querySelectorAll('#bc input[data-best]').forEach(i => i.value = i.dataset[BC_CASE]); }
async function calcBC() {
  if (!$('#b_rate').value) bcDefaults();
  $('#b_sm').disabled = !$('#b_smon').checked;
  const g = id => +$('#' + id).value || 0;
  const years = Array.from({length: 10}, (_, i) => 2027 + i);
  const rest = BC_CASE === 'best' ? {2027: 1, 2028: .8, 2029: .5, 2030: .25} : {2027: 1, 2028: 1, 2029: .8, 2030: .6};
  const restAfter = g('b_rest') / 100, ny = Math.max(1, g('b_implyears')), per = g('b_impl') / ny;
  let delivered = 0; const rise = [], op = [], st = [];
  years.forEach((y, i) => {
    let r = g('b_fue') * (1 + g('b_over') / 100) * g('b_rate') * 12 * Math.pow(1 + g('b_esc') / 100, i);
    if (i === 0) r *= 1 - g('b_credit') / 100;
    rise.push(r);
    const m = g('b_maint') * Math.pow(1 + g('b_idx') / 100, i);
    op.push(m);
    const inv = i < ny ? per : 0, sm = $('#b_smon').checked ? g('b_sm') / 100 * delivered : 0; delivered += inv;
    st.push(inv + sm + g('b_infra') + (y in rest ? rest[y] : restAfter) * m);
  });
  const cum = a => a.reduce((o, v) => (o.push((o.length ? o[o.length - 1] : 0) + v), o), []);
  const cr = cum(rise), co = cum(op), cs = cum(st);
  const be = years.find((y, i) => cs[i] < cr[i]);
  const mio = v => (v / 1e6).toLocaleString('de-DE', {minimumFractionDigits: 1, maximumFractionDigits: 1}) + ' Mio. €';
  $('#b_kpis').innerHTML = [[mio(cr[9]), 'RISE, 10 Jahre'], [mio(cs[9]), 'STEGARC, 10 Jahre'], [Math.round((1 - cs[9] / cr[9]) * 100) + ' %', 'STEGARC unter RISE'], [be || 'nach 2036', 'STEGARC kumuliert günstiger ab']]
    .map(([v, l]) => `<div><b>${esc(v)}</b><span>${esc(l)}</span></div>`).join('');
  const W = 640, H = 320, L = 58, R = 12, T = 22, B = 34, max = Math.max(...cr, ...cs, ...co) * 1.05;
  const x = i => L + i * (W - L - R) / 9, yv = v => T + (H - T - B) * (1 - v / max);
  const line = (a, c, w) => `<polyline fill="none" stroke="${c}" stroke-width="${w}" points="${a.map((v, i) => `${x(i)},${yv(v)}`).join(' ')}"/>`;
  $('#b_chart').innerHTML = [0, .25, .5, .75, 1].map(f => f * max).map(t => `<line x1="${L}" x2="${W - R}" y1="${yv(t)}" y2="${yv(t)}" stroke="#e3e3e3"/><text x="${L - 6}" y="${yv(t) + 4}" text-anchor="end" font-size="11" fill="#6b6b6b">${(t / 1e6).toFixed(1)}</text>`).join('')
    + years.map((y, i) => i % 2 === 0 ? `<text x="${x(i)}" y="${H - 12}" text-anchor="middle" font-size="11" fill="#6b6b6b">${y}</text>` : '').join('')
    + `<text x="${L}" y="12" font-size="11" fill="#6b6b6b">Mio. €, kumuliert</text>`
    + line(co, '#9aa7bd', 2) + line(cr, '#3a5f8f', 3) + line(cs, '#6a45f0', 3)
    + (be ? `<line x1="${x(years.indexOf(be))}" x2="${x(years.indexOf(be))}" y1="${T}" y2="${H - B}" stroke="#6a45f0" stroke-dasharray="4 4"/><text x="${x(years.indexOf(be)) - 4}" y="${T + 12}" text-anchor="end" font-size="11" fill="#6a45f0">ab ${be} günstiger als RISE</text>` : '');
  const k = v => Math.round(v / 1000).toLocaleString('de-DE');
  $('#b_table').innerHTML = `<tr><th>Tsd. € je Jahr</th>${years.map(y => `<th>${y}</th>`).join('')}</tr>`
    + [['RISE', rise], ['SAP on-premise (Wartung)', op], ['STEGARC inkl. Betrieb und SAP-Rest', st]].map(([n, a]) => `<tr><td><b>${n}</b></td>${a.map(v => `<td>${k(v)}</td>`).join('')}</tr>`).join('');
}
$('#bc').oninput = calcBC;
$('#b_case').onclick = e => { const b = e.target.closest('button'); if (!b) return; BC_CASE = b.dataset.c;
  document.querySelectorAll('#b_case button').forEach(x => x.setAttribute('aria-pressed', x === b)); bcDefaults(); calcBC(); };

/* ---------- Z-Code ---------- */
$('#z_sample').onclick = async () => { $('#z_src').value = (await api('/api/zcode/sample')).source; };
$('#z_run').onclick = async () => {
  try { const z = await api('/api/zcode/analyze', {source: $('#z_src').value, name: $('#z_name').value || null, use_llm: true});
    const li = a => a.length ? a.map(esc).join(', ') : '–';
    $('#z_out').innerHTML = `<h2>${esc(z.object)}</h2><p class="small muted">${z.loc} Zeilen</p><p class="small muted" style="margin:10px 0 0">Empfehlung</p><div style="font:700 24px 'Source Sans 3';color:var(--mag)">${esc(z.decision_label)}</div>
     <h4 style="margin:12px 0 4px">Fachregel (${esc(z.rule_source)})</h4><p>${esc(z.rule)}</p><h4 style="margin:12px 0 4px">Befunde</h4><ul>${z.findings.map(f => `<li>${esc(f)}</li>`).join('')}</ul>
     <dl class="facts"><dt>Liest</dt><dd>${li(z.reads)}</dd><dt>Schreibt</dt><dd>${li(z.writes)}</dd><dt>Aufrufe</dt><dd>${li(z.calls)}</dd><dt>Abhängig von</dt><dd>${li(z.dependencies)}</dd></dl>`;
  } catch (e) { $('#z_out').innerHTML = `<div class="empty">${esc(e.message)}</div>`; }
};

/* ---------- Stammdaten ---------- */
async function loadStamm() {
  const s = await api('/api/stamm');
  $('#s_cat').innerHTML = '<tr><th>Code</th><th>Produkt</th><th>Kauf</th><th>Miete/Jahr</th><th>Montage</th><th>Service/Jahr</th><th>Eichfrist</th></tr>' + s.catalog.map(c => `<tr><td>${esc(c.code)}</td><td>${esc(c.name)}</td><td>${eur(c.price_buy)}</td><td>${c.rent_year ? eur(c.rent_year) : '–'}</td><td>${c.install ? eur(c.install) : '–'}</td><td>${c.service_year ? eur(c.service_year) : '–'}</td><td>${c.calib_years ? c.calib_years + ' J.' : '–'}</td></tr>`).join('');
  $('#s_inst').innerHTML = '<tr><th>Objekt</th><th>Gerät</th><th>Anzahl</th><th>Nächste Eichfrist</th></tr>' + s.installed.map(i => `<tr><td>${esc(i.property_id)}</td><td>${esc(i.kind)}</td><td>${i.n}</td><td>${i.next_calib ? fdate(i.next_calib) : '–'}</td></tr>`).join('');
  $('#s_fu').innerHTML = '<tr><th>Fällig</th><th>Folgeprozess</th><th>Hinweis</th><th>System</th></tr>' + s.followups.map(f => `<tr><td>${fdate(f.due)}</td><td>${esc(f.kind)}</td><td class="small">${esc(f.note)}</td><td>${sys([f.system])}</td></tr>`).join('');
  $('#s_partners').innerHTML = '<tr><th>Servicepartner</th><th>PLZ</th><th>Kap.</th><th>offen</th><th>Qual.</th><th>Gewerbe</th><th>DIN 14676</th></tr>' + s.partners.map(p => `<tr><td>${esc(p.name)}</td><td>${esc(p.regions)}</td><td>${p.capacity_week}</td><td>${p.open_jobs}</td><td>${Math.round(p.quality * 100)} %</td><td>${p.commercial ? 'ja' : 'nein'}</td><td>${p.rwm_cert ? 'ja' : 'nein'}</td></tr>`).join('');
  $('#s_props').innerHTML = '<tr><th>Objekt</th><th>Kunde</th><th>Einheiten</th><th>Heizung</th><th>Funk</th></tr>' + s.properties.map(p => `<tr><td>${esc(p.street)}, ${esc(p.city)}</td><td>${esc((s.customers.find(c => c.id === p.customer_id) || {}).name)}</td><td>${p.units}</td><td>${esc(p.heating)}</td><td>${p.radio_coverage || p.has_gateway ? 'ja' : 'nein'}</td></tr>`).join('');
  $('#s_stock').innerHTML = '<tr><th>Lager</th><th>Material</th><th>Bestand</th></tr>' + s.stock.map(x => `<tr><td>${esc(x.name)}</td><td>${esc(x.material)}</td><td>${x.qty}</td></tr>`).join('');
}
$('#s_reset').onclick = async () => { await api('/api/admin/reset', {}); await refreshMeta(); $('#s_msg').className = 'msg ok'; $('#s_msg').textContent = 'Demo zurückgesetzt'; loadStamm(); };

/* ---------- Betriebsort ---------- */
const SITES = {
  rz: ['Eigenes Rechenzentrum', 'STEGARC läuft auf Minol-Servern neben dem heutigen SAP. Keine Daten verlassen das Haus, Betrieb durch die Minol-IT oder einen Partner. Passt, wenn das Rechenzentrum ohnehin bleibt.'],
  cloud: ['Cloud', 'STEGARC läuft bei einem Cloud-Anbieter Ihrer Wahl, etwa in einem deutschen oder europäischen Rechenzentrum. Kein eigener Hardwarebetrieb, gleiche Funktion und gleicher Code wie on-premise.'],
  hybrid: ['Hybrid', 'Kernprozesse und Daten im eigenen Rechenzentrum, Servicepartner-App und Kundenlinks in der Cloud. Ein Umzug zwischen den Varianten ist jederzeit möglich, weil es dieselbe Software ist.']
};
function renderSite(k) { const [t, d] = SITES[k]; $('#m_sitetext').innerHTML = `<h4 style="margin-bottom:6px">${esc(t)}</h4><p class="small" style="margin:0">${esc(d)}</p>`;
  document.querySelectorAll('#m_site button').forEach(b => b.setAttribute('aria-pressed', b.dataset.s === k)); }
$('#m_site').onclick = e => { const b = e.target.closest('button'); if (b) renderSite(b.dataset.s); };
renderSite('rz');


/* ---------- Minol-KI ---------- */
const K_EX = ['Was tun, wenn der Mieter nicht da ist?', 'Welcher Partner darf Rauchwarnmelder montieren?', 'Neubau mit Fußbodenheizung', 'Wann wird ein Auftrag wegen Kreditlimit gesperrt?', 'Wie entsteht das Erlöskonto?', 'Was passiert bei der Endrückmeldung?', 'Bis wann gilt die Funkpflicht?'];
async function loadKI() {
  const o = await api('/api/wissen');
  $('#k_sources').innerHTML = Object.entries(o.sources).map(([k, n]) => `<div class="ksrc"><span>${esc(k)}</span><b>${n}</b></div>`).join('');
  $('#k_count').textContent = o.entries + ' Einträge';
  $('#k_model').innerHTML = o.model ? `Angebunden: <b>${esc(o.model)}</b>` : 'In der Demo: ohne Sprachmodell, Antwort aus dem besten Treffer';
  const ag = await api('/api/agents');
  const yn = v => v ? '<span class="dot1">●</span>' : '<span class="dot0">–</span>';
  $('#a_tab').innerHTML = '<tr><th>Agent</th><th>Aufgabe</th><th>Lesen</th><th>Vorschlagen</th><th>Buchen</th><th>Zahlen</th><th>Freigabe durch</th><th>Kennzahl</th><th>Welle</th><th>Vorgänge</th></tr>'
    + ag.agents.map(a => `<tr><td><b>${esc(a.name)}</b><div class="small muted">Schritt ${a.steps.join(', ')}</div></td><td class="small">${esc(a.task)}</td><td>${yn(a.read)}</td><td>${yn(a.propose)}</td><td>${a.book ? '<span class="dot1">nach Regel</span>' : yn(0)}</td><td>${yn(0)}</td><td class="small">${esc(a.approver)}</td><td class="small">${esc(a.kpi)}</td><td>${a.wave}</td><td>${a.events}${a.decisions ? ` <span class="small muted">(${a.decisions} zur Freigabe)</span>` : ''}</td></tr>`).join('');
  $('#a_log').innerHTML = ag.log.length ? '<tr><th>Zeit</th><th>Zuständig</th><th>Vorgang</th><th>Status</th></tr>' + ag.log.map(l => `<tr><td class="small">${fmt(l.ts)}</td><td class="small"><b>${esc(l.agent)}</b></td><td class="small">${esc(l.order || '')} ${esc(l.text)}</td><td class="small">${esc(l.status)}</td></tr>`).join('')
    : '<tr><td class="small muted">Noch keine Vorgänge. Unter Business Cases einen Fall starten.</td></tr>';
  $('#a_rules').innerHTML = ag.rules.map((r, i) => `<div class="rule"><b>${i + 1}. ${esc(r.title)}</b> ${esc(r.text)}</div>`).join('');
  $('#a_waves').innerHTML = ag.waves.map(w => `<div><span class="small muted">Welle ${w.n} · ${esc(w.when)}</span><b>${esc(w.title)}</b><span class="small">${esc(w.text)}</span></div>`).join('');
  $('#k_examples').innerHTML = K_EX.map(q => `<button class="stegarc" data-q="${esc(q)}">${esc(q)}</button>`).join('');
}
async function askKI(q) {
  if (!q.trim()) return;
  $('#k_q').value = q; $('#k_out').innerHTML = '<div class="copilot">Minol-Modell sucht …</div>';
  const a = await api('/api/wissen?q=' + encodeURIComponent(q) + (window.I18N && I18N.lang === 'en' ? '&lang=en' : ''));
  $('#k_out').innerHTML = `<div class="copilot"><b>Minol-Modell${a.model ? ' (' + esc(a.model) + ')' : ''}:</b> ${esc(a.text)}</div>`
    + a.hits.map(h => `<div class="khit"><b>${esc(h.title)}</b> · ${esc(h.kind)} · Quelle: ${esc(h.source)}</div>`).join('');
}
$('#k_go').onclick = () => askKI($('#k_q').value);
$('#k_examples').onclick = e => { const b = e.target.closest('button'); if (b) askKI(b.dataset.q); };

/* ---------- Prozessfluss als Schwimmbahnen ---------- */
const LANE = {t: null, phase: null, cur: 0, timer: null, sap: null};
const LANES = ['Kunde und Verwaltung', 'Vertrieb und Innendienst', 'Disposition', 'Servicepartner vor Ort', 'Finanzen'];
// Schritt: Bahn, Kurztext zweizeilig, Erklärung
const LSTEP = {
  1: [0, ['Anfrage'], 'Die Verwaltung fragt im Portal oder per Mail an. Objektdaten kommen strukturiert mit.'],
  2: [1, ['Angebot'], 'Angebot aus Objektdaten und Preisregeln, per Link an den Kunden.'],
  3: [0, ['Auftrag und', 'Vertrag'], 'Der Kunde nimmt per Link an. Kundenauftrag und Vertrag (Kauf, Miete, Wartung) entstehen.'],
  4: [1, ['Prüfungen'], 'Bonität, Objektdaten, Funkabdeckung und Material. Auffälliges geht zur Entscheidung an den Innendienst.'],
  5: [2, ['Montage-', 'auftrag'], 'Aus dem Kundenauftrag entsteht der Montageauftrag mit Geräteplan je Wohnung.'],
  6: [2, ['Disposition', 'und Termin'], 'Servicepartner nach Qualität, Kapazität und Region. Termin per Link an die Verwaltung.'],
  7: [3, ['Montage', 'vor Ort'], 'Die STEGARC App führt den Servicepartner Wohnung für Wohnung, auch offline im Keller.'],
  8: [3, ['Rückmeldung'], 'Geräte gescannt, Fotos, Unterschrift. Unvollständiges geht nicht durch.'],
  9: [2, ['Abnahme und', 'Funkprüfung'], 'Alle Geräte senden? Dann Abnahme. Gutschrift an den Servicepartner.'],
  10: [4, ['Rechnung'], 'Rechnung und XRechnung aus Auftrag, Mehrmengen und Folgeterminen.'],
  11: [4, ['Zahlungs-', 'eingang'], 'Zahlung, Teilzahlung oder Lastschrift. Mahnwesen bei Verzug. SAP FI bis zur Vollablösung, danach STEGARC-Hauptbuch.'],
  12: [2, ['Folge-', 'prozesse'], 'Eichtausch, Ferninspektion, erste Heizkostenabrechnung, Jahresrechnung für den Vertrag.'],
};
const LVAR = [[7, 6, 'nicht angetroffen: Folgetermin', 'b'], [9, 7, 'Funk fehlt: Nacharbeit', 'a'], [4, 4, 'Bonität knapp: Freigabe', 'e'], [11, 11, 'Rücklastschrift, Mahnung', 'b']];
const LCOL = {sap: '#3a5f8f', parallel: '#3a5f8f', stegarc: '#6a45f0', app: '#6a45f0'};
function laneModes() {
  const t = LANE.t, ph = t.phases[LANE.phase];
  const m = Object.fromEntries(t.processes.map(p => [p.process, p.fixed || 'sap']));
  if (ph) Object.assign(m, ph.modes); else Object.assign(m, modesOf(t));
  return m;
}
function renderLanes() {
  const t = LANE.t; if (!t) return;
  const modes = laneModes(), W = 1200, L = 150, top = 8, lh = 92, nw = 80, nh = 48;
  const x = n => L + 6 + (n - 1) * ((W - L - nw - 12) / 11), y = n => top + LSTEP[n][0] * lh + 12;
  const modeOf = n => { const proc = META.steps[n - 1][2]; return proc === 'app' ? 'app' : modes[proc]; };
  let g = `<defs><pattern id="lpar" width="12" height="12" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="6" height="12" fill="#3a5f8f"/><rect x="6" width="6" height="12" fill="#6a45f0"/></pattern>
    <marker id="la" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M0 0L10 5L0 10z" fill="#282828"/></marker>
    <marker id="lv" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M0 0L10 5L0 10z" fill="#dd181e"/></marker></defs>`;
  LANES.forEach((l, i) => { g += `<rect x="0" y="${top + i * lh}" width="${W}" height="${lh}" fill="${i % 2 ? '#fafafa' : '#f2f2f2'}"/><text x="12" y="${top + i * lh + lh / 2 + 5}" font-size="14" font-weight="600" fill="#282828">${esc(l)}</text>`; });
  for (let n = 1; n < 12; n++) {
    const x1 = x(n) + nw, y1 = y(n) + nh / 2, x2 = x(n + 1), y2 = y(n + 1) + nh / 2, mx = (x1 + x2) / 2;
    g += `<path d="M${x1} ${y1} H${mx} V${y2} H${x2 - 2}" fill="none" stroke="#282828" stroke-width="1.6" marker-end="url(#la)"/>`;
  }
  LVAR.forEach(([a, b, lab, pos]) => {
    if (a !== b) {
      const d = a > b && LSTEP[a][0] > LSTEP[b][0] ? `M${x(a) + 12} ${y(a)} C${x(a) + 12} ${y(a) - 34} ${x(b) + nw / 2} ${y(b) + nh + 34} ${x(b) + nw / 2} ${y(b) + nh + 3}`
        : `M${x(a) + nw / 2} ${y(a) + nh} C${x(a) + nw / 2} ${y(a) + nh + 40} ${x(b) + nw - 12} ${y(b) - 40} ${x(b) + nw - 12} ${y(b) - 3}`;
      g += `<path d="${d}" fill="none" stroke="#dd181e" stroke-width="1.6" stroke-dasharray="5 4" marker-end="url(#lv)"/>`;
    }
    const tx = pos === 'e' ? x(a) + nw - 2 : x(a) + nw / 2, ty = pos === 'a' ? y(a) - 6 : y(a) + nh + 17;
    g += `<text x="${tx}" y="${ty}" text-anchor="${pos === 'e' ? 'end' : 'middle'}" font-size="11.5" font-weight="600" fill="#9c0f0d">↺ ${esc(lab)}</text>`;
  });
  for (let n = 1; n <= 12; n++) {
    const m = modeOf(n), [, lines] = LSTEP[n], cx = x(n) + nw / 2, cy = y(n);
    g += `<g class="lnode${LANE.cur === n ? ' on' : ''}" data-n="${n}"><rect x="${x(n)}" y="${cy}" width="${nw}" height="${nh}" rx="0" fill="${LCOL[m]}" stroke="#fff" stroke-width="1.5"/>
      ${m === 'parallel' ? `<rect x="${x(n)}" y="${cy + nh - 9}" width="${nw}" height="9" fill="#6a45f0"/><text x="${cx}" y="${cy + nh + 0}" font-size="0"></text>` : ''}
      <text x="${x(n) + 6}" y="${cy + 14}" font-size="11" font-weight="700" fill="#fff">${n}</text>
      ${lines.map((ln, i) => `<text x="${cx}" y="${cy + (lines.length === 1 ? 32 : 26 + i * 13)}" text-anchor="middle" font-size="11.5" font-weight="600" fill="#fff">${esc(ln)}</text>`).join('')}</g>`;
  }
  $('#s_flow').innerHTML = `<svg viewBox="0 0 ${W} ${top + LANES.length * lh + 8}" role="img" aria-label="Prozessfluss in Schwimmbahnen">${g}</svg>`;
  $('#s_legend').innerHTML = ['sap', 'parallel', 'stegarc', 'app'].map(m => `<span><i class="m-${m}"></i>${MODE_LABEL[m]}</span>`).join('') + '<span><i style="background:none;border-top:2px dashed #dd181e;height:0"></i>Variante</span>';
  $('#s_lanephase').innerHTML = Object.entries(t.phases).map(([k, p]) => `<button data-p="${k}" class="stegarc" aria-pressed="${k === LANE.phase}">${esc(p.label)}</button>`).join('');
  laneNote();
}
function laneNote() {
  const n = LANE.cur, ph = LANE.t.phases[LANE.phase];
  if (!n) { $('#s_note').innerHTML = `<b>${esc(ph ? ph.label + ' · ' + ph.when : '')}:</b> ${esc(ph ? ph.text : '')} Auf einen Schritt klicken für Details.`; return; }
  const proc = META.steps[n - 1][2], m = proc === 'app' ? 'app' : laneModes()[proc];
  const who = {sap: (proc === 'app' ? '' : META.processes[proc].legacy) + ' führt, STEGARC ist die Oberfläche', parallel: 'Parallelbetrieb: das Altsystem führt, STEGARC rechnet mit und gleicht ab', stegarc: proc === 'finanzen' ? 'SAP FI führt' : 'STEGARC führt', app: 'STEGARC App'}[m];
  const sapTxt = proc !== 'app' && LANE.sap && LANE.sap[proc] ? `<div class="small" style="margin-top:6px"><b>So macht es SAP heute:</b> ${esc(LANE.sap[proc])}</div>` : '';
  $('#s_note').innerHTML = `<b>${n}. ${esc(META.steps[n - 1][1])}</b> · ${esc(LANES[LSTEP[n][0]])} · ${esc(who)}<br>${esc(LSTEP[n][2])}${sapTxt}`;
}
$('#s_flow').onclick = e => { const g = e.target.closest('.lnode'); if (!g) return; clearInterval(LANE.timer); LANE.cur = +g.dataset.n; renderLanes(); };
$('#s_lanephase').onclick = e => { const b = e.target.closest('button'); if (!b) return; LANE.phase = b.dataset.p; renderLanes(); };
$('#s_play').onclick = () => { clearInterval(LANE.timer); LANE.cur = 1; renderLanes();
  LANE.timer = setInterval(() => { if (LANE.cur >= 12) { clearInterval(LANE.timer); return; } LANE.cur++; renderLanes(); }, matchMedia('(prefers-reduced-motion:reduce)').matches ? 600 : 1700); };

/* ---------- SAP-Übergang ---------- */
function archSVG() {
  const box = (x, y, w, h, fill, title, lines, tc = '#fff') => `<rect x="${x}" y="${y}" width="${w}" height="${h}" fill="${fill}"/><text x="${x + 14}" y="${y + 24}" font-size="16" font-weight="700" fill="${tc}">${esc(title)}</text>`
    + lines.map((l, i) => `<text x="${x + 14}" y="${y + 48 + i * 19}" font-size="13" fill="${tc}">${esc(l)}</text>`).join('');
  const ln = (d, c = '#6a45f0') => `<path d="${d}" fill="none" stroke="${c}" stroke-width="3" class="flowln" marker-end="url(#ua)"/>`;
  return `<defs><marker id="ua" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto"><path d="M0 0L10 5L0 10z" fill="#6a45f0"/></marker>
     <marker id="ub" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto"><path d="M0 0L10 5L0 10z" fill="#3a5f8f"/></marker></defs>`
    + box(10, 20, 230, 300, '#3a5f8f', 'SAP S/4HANA', ['Vertrieb (SD)', 'S/4HANA Service', 'Material (MM)', 'Finanzen (FI)', 'Customizing', 'Z-Programme', 'Änderungsbelege', 'Belegfluss', '', 'führt im Übergang'])
    + box(300, 20, 230, 300, '#f2f2f2', 'Extraktoren', ['CDS-Views über ODP', 'SLT-Replikation', 'Customizing-Leser', 'Code-Analyse der Z-Programme', 'Process Mining aus', 'Änderungsbelegen', '', 'lesen nur, ändern nichts'], '#282828')
    + box(590, 20, 230, 300, '#29b5e8', 'Data Lake (Snowflake)', ['Belege und Stammdaten', 'mit Historie', 'Konfiguration als Daten', 'Code und Verwendung', 'Ereignisprotokolle', '', 'gehört Minol'])
    + box(880, 20, 300, 140, '#f5f3ff', 'Minol-Wissensmodell', ['Prozesse und Varianten', 'Abhängigkeiten zwischen Belegen', 'Regeln aus Konfiguration und Code'], '#282828')
    + box(880, 180, 300, 140, '#6a45f0', 'STEGARC', ['Engine übernimmt Prozess für Prozess', 'Minol-KI und Agenten', 'Arbeitsplatz und Servicepartner-App'])
    + ln('M240 120 H296') + ln('M530 120 H586') + ln('M820 90 H876') + `<path d="M1030 160 V176" stroke="#6a45f0" stroke-width="3" fill="none" class="flowln" marker-end="url(#ua)"/>`
    + `<path d="M1030 320 V380 H125 V324" fill="none" stroke="#3a5f8f" stroke-width="3" class="flowln" marker-end="url(#ub)"/>`
    + `<text x="580" y="404" text-anchor="middle" font-size="14" font-weight="600" fill="#3a5f8f">STEGARC steuert SAP im Übergang: Aufträge anlegen, Rückmeldungen buchen, Rechnungen auslösen (OData-APIs, BAPI, IDoc)</text>`;
}
async function loadUebergang() {
  const o = await api('/api/sapwissen');
  $('#u_arch').innerHTML = archSVG();
  $('#u_tools').innerHTML = o.tools.map(t => `<div><b>${esc(t.name)}</b><p class="small" style="margin:4px 0 0">${esc(t.text)}</p></div>`).join('');
  $('#u_logic').innerHTML = o.processes.map(p => `<details class="ulogic"><summary><b>${esc(p.label)}</b></summary><div class="split2" style="margin-top:8px"><div><span class="small muted">So macht es SAP heute</span><p style="margin:4px 0">${esc(p.logic)}</p></div><div><span class="small muted">Das übernimmt STEGARC</span><p style="margin:4px 0">${esc(p.carry)}</p></div></div></details>`).join('');
  LANE.sap = Object.fromEntries(o.processes.map(p => [p.process, p.logic]));
  const lead = o.processes.filter(p => p.mode !== 'stegarc' && p.process !== 'finanzen').length;
  $('#u_kpis').innerHTML = [[o.mapped + ' von ' + o.total, 'Prozessen vollständig kartiert'], [lead, 'Prozesse, in denen STEGARC SAP noch steuert'],
    [o.processes.reduce((s, p) => s + p.z.length, 0), 'Z-Objekte in der Analyse'], [o.extractors.length, 'Extraktoren']].map(([v, l]) => `<div><b>${esc(v)}</b><span>${esc(l)}</span></div>`).join('');
  const li = a => a.map(x => `<div>${esc(x)}</div>`).join('');
  $('#u_tab').innerHTML = '<tr><th>Prozess</th><th>Führt heute</th><th>Belege und Stammdaten</th><th>Konfiguration</th><th>Z-Objekte</th><th>Extraktion</th><th>STEGARC steuert SAP über</th><th>Wissensstand</th></tr>'
    + o.processes.map(p => `<tr><td><b>${esc(p.label)}</b>${p.depends_on ? `<div class="small muted">hängt an: ${esc(o.processes.find(x => x.process === p.depends_on).label)}</div>` : ''}${p.deps.map(d => `<div class="small muted">${esc(d)}</div>`).join('')}</td>
      <td><span class="sys m-${p.mode}" style="color:#fff;padding:2px 8px;display:inline-block">${esc(MODE_LABEL[p.mode])}</span></td><td class="small">${li(p.objects)}</td><td class="small">${li(p.config)}</td><td class="small"><code>${p.z.map(esc).join('<br>') || '–'}</code></td>
      <td class="small">${li(p.extract)}</td><td class="small">${esc(p.control)}</td>
      <td style="min-width:150px"><div class="stg4">${[1, 2, 3].map(i => `<i class="${p.stage >= i ? 'on' : ''}"></i>`).join('')}</div><div class="small">${esc(p.stage_label)}</div>
      ${p.warn ? '<div class="small" style="color:#dd181e">STEGARC führt, Wissen noch nicht vollständig</div>' : ''}${p.stage < 3 ? `<button class="stegarc" data-x="${p.process}" style="margin-top:6px">Nächster Schritt</button>` : ''}</td></tr>`).join('');
}
$('#u_tab').onclick = async e => { const b = e.target.closest('button[data-x]'); if (!b) return; await api('/api/sapwissen/' + b.dataset.x, {}); loadUebergang(); };

/* ---------- App-Hülle: Icons, Menü, Suche ---------- */
const ICONS = {grid: '<rect x="3" y="3" width="7" height="9" rx="1.5"/><rect x="14" y="3" width="7" height="5" rx="1.5"/><rect x="14" y="12" width="7" height="9" rx="1.5"/><rect x="3" y="16" width="7" height="5" rx="1.5"/>',
  inbox: '<path d="M3 13h5l2 3h4l2-3h5"/><path d="M5 5h14l2 8v6H3v-6z"/>', board: '<rect x="3" y="4" width="5" height="16" rx="1.5"/><rect x="10" y="4" width="5" height="10" rx="1.5"/><rect x="17" y="4" width="4" height="13" rx="1.5"/>',
  euro: '<path d="M17 6.5A7 7 0 1 0 17 17.5"/><path d="M4 10h10M4 14h10"/>', play: '<circle cx="12" cy="12" r="9"/><path d="M10 8.5l5 3.5-5 3.5z"/>',
  spark: '<path d="M12 3l2 5 5 2-5 2-2 5-2-5-5-2 5-2z"/><path d="M19 15l.8 2 2 .8-2 .8-.8 2-.8-2-2-.8 2-.8z"/>', pulse: '<path d="M3 12h4l3-7 4 14 3-7h4"/>',
  list: '<path d="M8 6h13M8 12h13M8 18h13"/><circle cx="4" cy="6" r="1"/><circle cx="4" cy="12" r="1"/><circle cx="4" cy="18" r="1"/>',
  switch: '<path d="M4 7h13l-3-3M20 17H7l3 3"/>', db: '<ellipse cx="12" cy="5.5" rx="8" ry="2.5"/><path d="M4 5.5v13c0 1.4 3.6 2.5 8 2.5s8-1.1 8-2.5v-13M4 12c0 1.4 3.6 2.5 8 2.5s8-1.1 8-2.5"/>',
  code: '<path d="M8 7l-5 5 5 5M16 7l5 5-5 5"/>', chart: '<path d="M4 20V10M10 20V4M16 20v-7M22 20H2"/>', info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v6M12 7.5v.5"/>',
  stack: '<path d="M12 3l9 5-9 5-9-5z"/><path d="M3 13l9 5 9-5"/>', phone: '<rect x="7" y="2.5" width="10" height="19" rx="2.5"/><path d="M11 18h2"/>'};
$('#menuBtn').onclick = () => $('#side').classList.toggle('open');
function roleBadge() { $('#ravatar').textContent = {gf: 'GF', service: 'VK', dispo: 'DI', finanzen: 'FI', lead: 'IT'}[role] || 'DI'; }
let GQ = null;

/* ---------- Cockpit je Rolle ---------- */
const ROLES = {
  gf: {hello: 'Geschäftsführung', sub: 'Wie läuft das Geschäft, wo hakt es, und was bringt STEGARC?', primary: ['#business', 'Kosten über zehn Jahre']},
  service: {hello: 'Vertrieb und Kundenservice', sub: 'Anfragen, Angebote und Kundenanliegen auf einen Blick.', primary: ['#cases', 'Neue Anfrage anlegen']},
  dispo: {hello: 'Disposition und Innendienst', sub: 'Was heute entschieden, geplant und nachgefasst werden muss.', primary: ['#board', 'Zum Prozessboard']},
  finanzen: {hello: 'Finanzen', sub: 'Rechnungen, Zahlungseingang und Mahnwesen.', primary: ['#finanzen', 'Rechnung und Zahlung']},
  lead: {hello: 'IT und Transformation', sub: 'Welche Prozesse STEGARC führt, was SAP noch macht und wie der Betrieb läuft.', primary: ['#abloesung', 'Zum Ablöse-Cockpit']},
};
const eur0 = v => (+v || 0).toLocaleString('de-DE', {style: 'currency', currency: 'EUR', maximumFractionDigits: 0});
const tile = (label, value, hint, tone, href) => `<a class="tile ${tone || ''}" href="${href || '#cockpit'}"><span class="bar"></span><div class="tl">${esc(label)}</div><div class="tv">${esc(value)}</div><div class="th">${esc(hint || '')}</div></a>`;
const hbars = (rows, max) => { max = max || Math.max(1, ...rows.map(r => r.v)); return rows.map(r => `<div class="hb"><span>${esc(r.l)}${r.s ? `<br><small class="muted">${esc(r.s)}</small>` : ''}</span><div class="tr"><i style="width:${Math.max(r.v ? 3 : 0, r.v / max * 100)}%;background:${r.c || 'var(--stg)'}"></i></div><span class="v">${esc(r.t ?? r.v)}</span></div>`).join(''); };
const MODEC = {sap: '#3a5f8f', parallel: '#8b78d9', stegarc: '#6a45f0', app: '#6a45f0'};
async function loadCockpit() {
  const R = ROLES[role] || ROLES.dispo;
  const [k, orders, wl, inv, t, mon, ag, cs, sw] = await Promise.all([api('/api/kpis'), api('/api/orders'), api('/api/worklist?role=' + WL_ROLE[role]), api('/api/invoices'),
    api('/api/transition'), api('/api/monitor'), api('/api/agents'), api('/api/cases'), api('/api/sapwissen')]);
  GQ = orders;
  if (!orders.length && !loadCockpit.auto) { loadCockpit.auto = true; $('#c_sub').textContent = 'Beispieltag wird geladen …'; await api('/api/admin/demoday', {}); await refreshMeta(); return loadCockpit(); }
  const h = new Date().getHours();
  $('#c_hello').textContent = (h < 11 ? 'Guten Morgen' : h < 18 ? 'Guten Tag' : 'Guten Abend') + ', ' + R.hello;
  const need = wl.filter(w => w.action_needed).length;
  $('#c_sub').textContent = `${R.sub} ${need ? need + (need === 1 ? ' Vorgang wartet' : ' Vorgänge warten') + ' auf Sie.' : 'Nichts wartet auf Sie.'}`;
  $('#c_primary').href = R.primary[0]; $('#c_primary').textContent = R.primary[1];
  $('#c_demo').hidden = orders.length > 0;
  const today = META.today.slice(0, 10), open = orders.filter(o => !o.done_at);
  const openInv = inv.filter(i => i.status !== 'bezahlt'), overdue = openInv.filter(i => i.due && i.due.slice(0, 10) < today);
  const sum = (a, f) => a.reduce((x, y) => x + f(y), 0);
  const leads = cs.leads, partners = META.partners;
  const T = {
    gf: [tile('Aufträge in Arbeit', open.length, `${orders.length - open.length} abgeschlossen`, '', '#board'),
      tile('Fakturiert', eur0(sum(inv, i => i.gross)), `${inv.length} Rechnungen`, 'good', '#finanzen'),
      tile('Offene Posten', eur0(k.open_items), overdue.length ? `${overdue.length} überfällig` : 'nichts überfällig', overdue.length ? 'bad' : '', '#finanzen'),
      tile('Prozesse auf STEGARC', Math.round(t.share_stegarc * 100) + ' %', `${t.processes.filter(p => p.mode === 'parallel').length} im Parallelbetrieb · ${t.phases[t.phase]?.label || 'individuell'}`, '', '#abloesung'),
      tile('Z-Objekte abgelöst', `${t.z_retired.length} von ${t.z_total.length}`, 'Clean Core für das Upgrade', '', '#uebergang')],
    service: [tile('Neue Anfragen', leads.filter(l => l.status === 'neu').length, 'aus Portal und Minol direct', 'warn', '#cases'),
      tile('Offene Angebote', leads.filter(l => l.status === 'Angebot').length, 'warten auf Annahme per Link', '', '#cases'),
      tile('Offene Tickets', wl.filter(w => w.type === 'ticket').length, 'Zendesk, im Arbeitsplatz', '', '#arbeitsplatz'),
      tile('Aufträge in Arbeit', open.length, 'Status für Kundenanfragen', '', '#board')],
    dispo: [tile('Entscheidungen offen', need, 'Prüfungen, Partner, Nacharbeit', need ? 'bad' : 'good', '#arbeitsplatz'),
      tile('Zu planen', open.filter(o => o.step === 6).length, 'Partner und Termin', '', '#board'),
      tile('Montage läuft', open.filter(o => o.step === 7).length, `${open.filter(o => (o.status || '').startsWith('Folgetermin')).length} mit Folgetermin`, open.some(o => (o.status || '').startsWith('Folgetermin')) ? 'warn' : '', '#board'),
      tile('Erstbesuch erfolgreich', mon.process.kpi.first_visit_rate == null || !mon.process.kpi.done_orders ? '–' : Math.round(mon.process.kpi.first_visit_rate * 100) + ' %', mon.process.kpi.done_orders ? 'abgeschlossene Aufträge' : 'noch kein Auftrag abgeschlossen', '', '#monitor')],
    finanzen: [tile('Offene Posten', eur0(sum(openInv, i => i.gross - i.paid)), `${openInv.length} Rechnungen`, '', '#finanzen'),
      tile('Davon überfällig', eur0(sum(overdue, i => i.gross - i.paid)), `${overdue.length} Rechnungen`, overdue.length ? 'bad' : 'good', '#finanzen'),
      tile('Im Mahnwesen', openInv.filter(i => i.dunning > 0).length, 'Mahnstufe 1 oder 2', openInv.some(i => i.dunning) ? 'warn' : '', '#finanzen'),
      tile('Zahlungseingang', eur0(sum(inv, i => i.paid)), 'bisher eingegangen', 'good', '#finanzen')],
    lead: [tile('Prozesse auf STEGARC', Math.round(t.share_stegarc * 100) + ' %', `${t.processes.filter(p => p.mode === 'parallel').length} im Parallelbetrieb · ${t.phases[t.phase]?.label || 'individuell'}`, '', '#abloesung'),
      tile('SAP-Zugriffe je Auftrag', t.sap_calls_per_order ?? '–', 'sinkt mit jedem Prozess', '', '#protokoll'),
      tile('Offene Abweichungen', k.open_diffs, 'aus dem Parallelbetrieb', k.open_diffs ? 'warn' : 'good', '#abloesung'),
      tile('SAP-Wissen kartiert', `${sw.mapped} von ${sw.total}`, 'Prozesse im Data Lake', '', '#uebergang'),
      tile('Hinweise im Betrieb', mon.process.alerts.length, 'Systeme und Prozesse', mon.process.alerts.length ? 'warn' : 'good', '#monitor')],
  };
  $('#c_tiles').innerHTML = (T[role] || T.dispo).join('');
  // Aufgaben
  let tasks = (role === 'gf' ? wl.filter(w => w.prio === 'dringend' || w.type === 'recon') : wl).slice(0, 6).map(w => ({id: w.id, type: w.type, t: w.title, s: w.sub, p: w.prio, need: w.action_needed}));
  if (role === 'finanzen') tasks = openInv.sort((a, b) => (a.due || '').localeCompare(b.due || '')).slice(0, 7).map(i => ({id: i.order_id, type: 'order', t: `${i.id} · ${i.customer || ''}`,
    s: `${eur(i.gross - i.paid)} offen · fällig ${fdate(i.due)}${i.dunning ? ' · Mahnstufe ' + i.dunning : ''}`, p: i.due && i.due.slice(0, 10) < today ? 'überfällig' : 'offen', need: !!(i.due && i.due.slice(0, 10) < today)}));
  $('#c_tasks').innerHTML = tasks.length ? tasks.map(x => `<div class="task"><span class="dot ${x.p === 'dringend' || x.p === 'überfällig' ? 'd' : x.need ? 'e' : ''}"></span><div><b>${esc(x.t)}</b><small>${esc(x.s)}</small></div>
      <button data-type="${esc(x.type)}" data-id="${esc(x.id)}">${x.need ? 'Bearbeiten' : 'Öffnen'}</button></div>`).join('')
    : `<div class="emptyc">Keine offenen Vorgänge.${orders.length ? '' : ' Mit „Beispieltag laden“ füllen Sie das Cockpit mit laufenden Minol-Aufträgen.'}</div>`;
  // Diagramm je Rolle
  const byStep = META.steps.map(([n, title, proc]) => ({l: `${n}. ${title}`, v: open.filter(o => o.step === n).length, c: MODEC[proc === 'app' ? 'app' : t.processes.find(p => p.process === proc)?.mode || 'sap']}));
  const CH = {
    gf: ['Aufträge entlang des Prozesses', '#board', 'Prozessboard →', hbars(byStep)],
    dispo: ['Auslastung der Servicepartner', '#stamm', 'Stammdaten →', hbars(partners.map(p => ({l: p.name, s: `${p.rwm_cert ? 'mit' : 'ohne'} DIN-14676-Fachkraft · Qualität ${Math.round(p.quality * 100)} %`, v: p.open_jobs, t: `${Math.round(p.open_jobs / p.capacity_week * 100)} %`, c: p.open_jobs / p.capacity_week > .85 ? 'var(--mag)' : 'var(--stg)'})), Math.max(...partners.map(p => p.capacity_week)))],
    service: ['Vom Lead zum Auftrag', '#cases', 'Business Cases →', hbars([{l: 'Anfragen', v: leads.length}, {l: 'Angebote', v: leads.filter(l => l.quote).length}, {l: 'Aufträge', v: orders.length}, {l: 'Abgeschlossen', v: orders.length - open.length, c: 'var(--good)'}])],
    finanzen: ['Offene Posten nach Fälligkeit', '#finanzen', 'Rechnung und Zahlung →', (() => { const age = i => Math.floor((new Date(today) - new Date((i.due || today).slice(0, 10))) / 864e5);
      const b = [['noch nicht fällig', i => age(i) < 1, 'var(--good)'], ['1 bis 7 Tage', i => age(i) >= 1 && age(i) <= 7, '#f0a020'], ['8 bis 21 Tage', i => age(i) > 7 && age(i) <= 21, '#e06a1a'], ['über 21 Tage', i => age(i) > 21, 'var(--mag)']];
      return hbars(b.map(([l, f, c]) => { const a = openInv.filter(f); return {l, s: `${a.length} Rechnungen`, v: sum(a, i => i.gross - i.paid), t: eur0(sum(a, i => i.gross - i.paid)), c}; })); })()],
    lead: ['Wer führt welchen Prozess', '#abloesung', 'Ablöse-Cockpit →', hbars(t.processes.map(p => { const st = sw.processes.find(x => x.process === p.process);
      return {l: p.label, s: `Wissen: ${st ? st.stage_label : '–'}`, v: {sap: 1, parallel: 2, stegarc: 3}[p.mode] || 1, t: MODE_LABEL[p.mode], c: MODEC[p.mode]}; }), 3)],
  };
  const [ct, cl, clt, chtml] = CH[role] || CH.dispo;
  $('#c_charttitle').textContent = ct; $('#c_chartlink').href = cl; $('#c_chartlink').textContent = clt;
  $('#c_chart').innerHTML = orders.length || role === 'lead' || role === 'dispo' ? chtml : '<div class="emptyc">Noch keine Aufträge.</div>';
  // Mehrwert
  const totalEv = sum(ag.agents, a => a.events), decisions = sum(ag.agents, a => a.decisions);
  $('#c_value').innerHTML = [
    [totalEv ? Math.round((1 - t.sap_calls / Math.max(1, totalEv)) * 100) + ' %' : '–', 'der Arbeitsschritte ohne Wechsel ins Altsystem', `${t.sap_calls} von ${totalEv} Schritten brauchten SAP oder Dynamics`],
    [decisions, 'Vorschläge der Agenten zur Freigabe', 'Agenten bereiten vor, Menschen entscheiden'],
    [`${t.z_retired.length}/${t.z_total.length}`, 'Z-Objekte durch lesbare Regeln ersetzt', 'jedes weniger macht das Upgrade leichter'],
    ['~50 %', 'geringere Betriebskosten als RISE', 'Modell über 10 Jahre, Best bis Worst Case 49–54 %'],
  ].map(([n, t1, t2]) => `<div class="vrow"><div class="vn">${esc(n)}</div><div class="vt">${esc(t1)}<small>${esc(t2)}</small></div></div>`).join('');
  // Hinweise und Agenten
  const fe = mon.process.alerts.slice(0, 4).map(a => `<div class="fi"><span class="fsev ${a.severity === 'hoch' ? 'hoch' : 'mittel'}">${esc(a.severity)}</span><b>${esc(a.title)}</b><br><span class="small muted">${esc(a.text)}</span></div>`)
    .concat(ag.log.slice(0, 4).map(l => `<div class="fi"><span class="fsev agent">${esc(l.agent)}</span>${esc(l.text)}<br><span class="small muted">${esc(l.order || '')} · ${esc(l.status)}</span></div>`));
  $('#c_feed').innerHTML = `<div class="feed">${fe.join('') || '<div class="emptyc">Alles ruhig.</div>'}</div>`;
}
$('#c_tasks').onclick = e => { const b = e.target.closest('button[data-id]'); if (!b) return;
  if (b.dataset.type === 'order') return open(b.dataset.id);
  sel = {type: b.dataset.type, id: b.dataset.id}; location.hash = 'arbeitsplatz'; };
$('#c_demo').onclick = async () => { $('#c_demo').disabled = true; $('#c_demo').textContent = 'Beispieltag wird geladen …';
  try { await api('/api/admin/demoday', {}); await refreshMeta(); GQ = null; await loadCockpit(); } finally { $('#c_demo').disabled = false; $('#c_demo').textContent = 'Beispieltag laden'; } };

(async () => {
  try { await STEGARC.ready; await refreshMeta(); $('#status').textContent = `${META.sap}${STEGARC.browserMode ? ' · Engine im Browser' : ''}`; show(); calcBC(); }
  catch (e) { $('#status').textContent = 'Engine nicht erreichbar: ' + e.message; }
})();

/* Barrierefreiheit: scrollbare Bereiche per Tastatur erreichbar */
(function () { const fix = () => document.querySelectorAll('main .scroll:not([tabindex]), main .twin:not([tabindex])').forEach(e => { e.tabIndex = 0; if (!e.getAttribute('role')) e.setAttribute('role', 'region'); if (!e.getAttribute('aria-label')) e.setAttribute('aria-label', 'Tabelle, seitlich scrollbar'); });
  new MutationObserver(fix).observe(document.querySelector('main') || document.body, {childList: true, subtree: true}); fix(); })();
