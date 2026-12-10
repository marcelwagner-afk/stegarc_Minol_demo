/* STEGARC Experience: Rollen-Engine, App-Hülle, Cockpits, Assistent, Suche, Benachrichtigungen,
   Mehrwert-Einblendung, geführte Präsentation. Baut auf app.js auf (api, META, views, loaders, role, sel). */

/* ---------- Zustand ---------- */
const XS = {mode: 'work', bv: false, ctx: {order: null, customer: null}, lastWork: 'cockpit', tour: null, data: null};
try { XS.mode = localStorage.getItem('minol_mode') || 'work'; XS.bv = localStorage.getItem('minol_bv') === '1'; } catch {}
const keep = (k, v) => { try { localStorage.setItem(k, v); } catch {} };

/* ---------- Rollen-Engine: eine Konfiguration steuert Navigation, Cockpit, Fragen und Aktionen ---------- */
const ROLE_CFG = {
  ceo: {name: 'Geschäftsführung (CEO)', short: 'CEO', layout: 'exec', nav: ['cockpit', 'value', 'zwilling', 'arch', 'abloesung', 'board', 'filme'],
    hello: 'Geschäftsführung', focus: 'Unternehmensentwicklung und strategischer Mehrwert', primary: ['#value', 'Business Value'],
    ask: ['Welche wirtschaftlichen Potenziale bestehen im aktuellen Szenario?', 'Wo hakt es gerade im Geschäft?', 'Was bringt STEGARC gegenüber RISE?']},
  cfo: {name: 'Finanzen (CFO)', short: 'CFO', layout: 'cfo', nav: ['cockpit', 'finanzen', 'value', 'business', 'kunde'],
    hello: 'Finanzen', focus: 'Liquidität, Profitabilität und TCO', primary: ['#finanzen', 'Rechnung und Zahlung'],
    ask: ['Welche Leistungen sind erbracht, aber noch nicht fakturiert?', 'Welche Forderungen sind kritisch?', 'Wie entsteht das Erlöskonto?']},
  coo: {name: 'Betrieb (COO)', short: 'COO', layout: 'coo', nav: ['cockpit', 'board', 'zwilling', 'arbeitsplatz', 'monitor', 'ki'],
    hello: 'Betrieb', focus: 'Operative Performance und Prozesssteuerung', primary: ['#board', 'Prozessboard'],
    ask: ['Welche Aufträge gefährden die Termintreue?', 'Wo ist der Engpass in der Kette?', 'Was passiert, wenn ein Mieter nicht da ist?']},
  cio: {name: 'IT-Leitung (CIO)', short: 'CIO', layout: 'cio', nav: ['cockpit', 'arch', 'monitor', 'uebergang', 'abloesung', 'protokoll'],
    hello: 'IT-Leitung', focus: 'Technologie, Integration und Transformation', primary: ['#arch', 'Architektur'],
    ask: ['Welche Prozesse können als Nächstes aus SAP herausgelöst werden?', 'Wie oft greifen wir noch auf SAP zu?', 'Wie läuft der Betrieb?']},
  vertrieb: {name: 'Vertrieb', short: 'VT', layout: 'sales', nav: ['cockpit', 'cases', 'kunde', 'arbeitsplatz'],
    hello: 'Vertrieb', focus: 'Kunden, Angebote und Aufträge', primary: ['#cases', 'Anfragen und Angebote'],
    ask: ['Welche Angebote sollte ich heute priorisieren?', 'Bis wann gilt die Funkpflicht?', 'Neubau mit Fußbodenheizung']},
  backoffice: {name: 'Innendienst (Backoffice)', short: 'ID', layout: 'backoffice', nav: ['cockpit', 'arbeitsplatz', 'board', 'stamm'],
    hello: 'Innendienst', focus: 'Vorgangsbearbeitung und Datenqualität', primary: ['#arbeitsplatz', 'Zur Inbox'],
    ask: ['Welche Vorgänge brauchen eine Prüfung?', 'Wann wird ein Auftrag wegen Kreditlimit gesperrt?', 'Wie funktioniert die Kopiersteuerung?']},
  dispo: {name: 'Disposition', short: 'DI', layout: 'dispo', nav: ['cockpit', 'arbeitsplatz', 'board', 'stamm'],
    hello: 'Disposition', focus: 'Kapazitäten, Termine und Servicepartner', primary: ['#board', 'Prozessboard'],
    ask: ['Welcher qualifizierte Servicepartner ist verfügbar?', 'Welche Termine stehen diese Woche an?', 'Welcher Partner darf Rauchwarnmelder montieren?']},
  service: {name: 'Kundenservice', short: 'KS', layout: 'service', nav: ['cockpit', 'kunde', 'arbeitsplatz', 'board'],
    hello: 'Kundenservice', focus: 'Kundenanliegen und Eskalationen', primary: ['#kunde', 'Kunde 360'],
    ask: ['Wie ist der Stand beim ausgewählten Kunden?', 'Welche Anliegen sind offen?', 'Was tun, wenn der Mieter nicht da ist?']},
  partner: {name: 'Servicepartner', short: 'SP', layout: 'partner', nav: ['cockpit', 'board'], app: true,
    hello: 'Servicepartner', focus: 'Mobile Auftragsabwicklung vor Ort', primary: ['mobile.html', 'App öffnen'],
    ask: ['Was steht heute an?', 'Was passiert bei der Endrückmeldung?', 'Was tun, wenn der Mieter nicht da ist?']},
  tm: {name: 'Transformation', short: 'TM', layout: 'tm', nav: ['cockpit', 'zwilling', 'abloesung', 'uebergang', 'zcode', 'business', 'protokoll'],
    hello: 'Transformation', focus: 'Migration, Fortschritt und Risiken', primary: ['#abloesung', 'Transformation Control Center'],
    ask: ['Welche Prozesse können als Nächstes aus SAP herausgelöst werden?', 'Wo fehlt noch SAP-Wissen?', 'Welche Z-Objekte entfallen?']},
};
const VIEW = {
  cockpit: ['Übersicht', 'grid'], arbeitsplatz: ['Inbox', 'inbox'], board: ['Aufträge', 'board'], kunde: ['Kunde 360', 'user'], cases: ['Anfragen und Angebote', 'play'],
  finanzen: ['Rechnung und Zahlung', 'euro'], stamm: ['Stammdaten', 'stack'], ki: ['KI-Agenten und Wissen', 'spark'], monitor: ['IT-Betrieb und Sicherheit', 'pulse'],
  protokoll: ['Protokoll', 'list'], value: ['Business Value', 'value'], abloesung: ['Transformation Control Center', 'switch'], uebergang: ['SAP-Übergang und Daten', 'db'],
  zwilling: ['Digitaler Zwilling', 'twin'], zcode: ['Z-Code-Analyse', 'code'], business: ['TCO 10 Jahre', 'chart'], arch: ['Architektur', 'arch'], filme: ['Filme', 'play'], start: ['STEGARC im Überblick', 'info'],
};
const GROUPS = [['Arbeitsplatz', ['cockpit', 'arbeitsplatz']], ['Geschäftsbetrieb', ['cases', 'board', 'kunde', 'finanzen', 'stamm', 'APP']],
  ['Intelligence', ['ki', 'monitor', 'protokoll']], ['Strategie und Transformation', ['zwilling', 'value', 'abloesung', 'uebergang', 'zcode', 'business', 'arch', 'filme']]];
const EXPLORE = ['start', 'zwilling', 'arch', 'value', 'business', 'uebergang', 'cases', 'filme'];
Object.assign(ICONS, {user: '<circle cx="12" cy="8" r="4"/><path d="M4 21c1.5-4 4.5-6 8-6s6.5 2 8 6"/>', value: '<path d="M3 17l6-6 4 4 8-8"/><path d="M15 7h6v6"/>',
  arch: '<rect x="3" y="3" width="7" height="6" rx="1.5"/><rect x="14" y="3" width="7" height="6" rx="1.5"/><rect x="8.5" y="15" width="7" height="6" rx="1.5"/><path d="M6.5 9v3h11V9M12 12v3"/>',
  tour: '<path d="M5 4v16M5 5h11l-2 4 2 4H5"/>',
  twin: '<rect x="2.5" y="5" width="8" height="14" rx="2"/><rect x="13.5" y="5" width="8" height="14" rx="2"/><path d="M10.5 9h3M10.5 15h3"/>'});
views.push('value', 'arch', 'kunde', 'zwilling', 'filme');
const icon = k => `<svg viewBox="0 0 24 24" aria-hidden="true">${ICONS[k] || ''}</svg>`;
const navLink = v => v === 'APP' ? `<a href="mobile.html" target="_blank" rel="noopener">${icon('phone')}Servicepartner-App ↗</a>` : `<a href="#${v}">${icon(VIEW[v][1])}${esc(VIEW[v][0])}</a>`;

function renderNav() {
  const R = ROLE_CFG[role];
  let h;
  if (XS.mode === 'explore') {
    h = `<div class="ngrp">Entdecken</div>${EXPLORE.map(navLink).join('')}<a href="#" data-act="tour">${icon('tour')}Geführte Präsentation</a>`;
  } else {
    const mine = R.nav.concat(R.app ? ['APP'] : []);
    h = `<div class="ngrp">Für Ihre Rolle</div>${mine.map(navLink).join('')}`
      + GROUPS.map(([g, items]) => { const rest = items.filter(v => !mine.includes(v)); return rest.length ? `<div class="ngrp">${esc(g)}</div>${rest.map(navLink).join('')}` : ''; }).join('');
  }
  $('#nav').innerHTML = h;
  const v = current();
  document.querySelectorAll('#nav a').forEach(a => a.getAttribute('href') === '#' + v ? a.setAttribute('aria-current', 'page') : a.removeAttribute('aria-current'));
  $('#m_work').setAttribute('aria-selected', XS.mode === 'work'); $('#m_explore').setAttribute('aria-selected', XS.mode === 'explore');
}
$('#nav').addEventListener('click', e => { const a = e.target.closest('[data-act=tour]'); if (a) { e.preventDefault(); startTour(); } });

$('#role').innerHTML = Object.entries(ROLE_CFG).map(([k, r]) => `<option value="${k}">${esc(r.name)}</option>`).join('');
$('#role').value = role;
roleBadge = () => { $('#ravatar').textContent = ROLE_CFG[role].short; };
function setRole(r) {
  role = r; $('#role').value = r; keep('minol_role', r); sel = null; roleBadge(); renderNav();
  document.querySelector('main').classList.remove('fadein'); void document.querySelector('main').offsetWidth; document.querySelector('main').classList.add('fadein');
  const v = current(); loaders[v]().catch(console.error); refreshBell(); if (!$('#intel').hidden) renderIntel();
}
$('#role').onchange = e => setRole(e.target.value);
function setMode(m) {
  if (m === XS.mode) return;
  if (m === 'explore') XS.lastWork = current();
  XS.mode = m; keep('minol_mode', m); renderNav();
  location.hash = m === 'explore' ? 'start' : XS.lastWork || 'cockpit';
}
$('#m_work').onclick = () => setMode('work'); $('#m_explore').onclick = () => setMode('explore');

/* ---------- Szenario, Systemstatus ---------- */
async function loadScenario() {
  const t = await api('/api/transition');
  $('#scenario').innerHTML = Object.entries(t.phases).map(([k, p]) => `<option value="${k}" ${k === t.phase ? 'selected' : ''}>${esc(p.label)}</option>`).join('')
    + (t.phase ? '' : '<option selected disabled>individuell</option>');
}
$('#scenario').onchange = async e => { await api('/api/transition/phase/' + e.target.value, {}); const v = current(); await loaders[v](); refreshBell(); renderCtx(); };

/* ---------- Kontextleiste: der Geschäftsvorfall bleibt über Rollen hinweg erhalten ---------- */
async function setCtx(orderId) {
  if (!orderId) { XS.ctx = {order: null, customer: null}; return renderCtx(); }
  const o = await api('/api/orders/' + encodeURIComponent(orderId));
  XS.ctx = {order: o.id, customer: o.customer_id, o};
  renderCtx();
}
function renderCtx() {
  const o = XS.ctx.o;
  if (!o) { $('#ctxbar').hidden = true; return; }
  const sysL = (o.systems && o.systems[o.step]) ? MODE_LABEL[o.systems[o.step]] : '';
  $('#ctxbar').innerHTML = `<span class="small muted">Vorgang</span><b>${esc(o.id)}</b><span class="cxt">${esc(o.case?.short || o.case_type)} · ${esc(o.customer?.name || '')}</span>
    <span class="pill">Schritt ${o.step}: ${esc(o.step_name)}</span><span class="pill ${o.priority === 'dringend' ? 'bad' : ''}">${esc(o.status)}</span>${sysL ? `<span class="small muted">${esc(sysL)}</span>` : ''}
    <span class="sp"></span><button class="lnk" data-c="open">Vorgang öffnen</button><button class="lnk" data-c="kunde">Kunde 360</button><button class="lnk" data-c="x" aria-label="Kontext schließen">✕</button>`;
  $('#ctxbar').hidden = false;
}
$('#ctxbar').onclick = e => { const b = e.target.closest('button[data-c]'); if (!b) return;
  if (b.dataset.c === 'open') open(XS.ctx.order); else if (b.dataset.c === 'kunde') location.hash = 'kunde'; else setCtx(null); };
const _openItem = openItem;
openItem = function (type, id) { if (type === 'order' && XS.ctx.order !== id) setCtx(id); return _openItem(type, id); };

/* ---------- Bausteine ---------- */
const TAG = {sim: ['simuliert', 'Aus den Vorgängen dieser Demo'], ber: ['berechnet', 'Aus Daten und Regeln abgeleitet'], ann: ['Annahme', 'Konfigurierbare Annahme, keine Ist-Zahl'], mod: ['Modell', 'Kostenmodell, Best bis Worst Case']};
const tagH = k => `<span class="tag ${k}" title="${esc(TAG[k][1])}">${esc(TAG[k][0])}</span>`;
function kpi({l, v, u = '', hint = '', tone = '', href = '', basis = '', target = '', tag = 'sim'}) {
  return `<div class="kpi ${tone}"><div class="kh"><span>${esc(l)}</span>${tagH(tag)}</div><div class="kv">${esc(v)}<small>${esc(u)}</small></div>
    <div class="kf">${hint ? `<span>${esc(hint)}</span>` : ''}${target ? `<span class="tgt">Ziel: ${esc(target)}</span>` : ''}</div>
    <div class="kx">${basis ? `<details><summary>Berechnung</summary><p>${esc(basis)}</p></details>` : '<span></span>'}${href ? `<a href="${href}">Details →</a>` : ''}</div></div>`;
}
const card = (title, body, extra = '') => `<section class="card2"><div class="chd"><h2 class="h3">${title}</h2>${extra}</div>${body}</section>`;
const sum = (a, f) => a.reduce((x, y) => x + (+f(y) || 0), 0);
const dayDiff = (a, b) => Math.round((new Date(a.slice(0, 10)) - new Date(b.slice(0, 10))) / 864e5);
const STEP_ROLE = {1: 'Vertrieb', 2: 'Vertrieb', 3: 'Vertrieb', 4: 'Innendienst', 5: 'Disposition', 6: 'Disposition', 7: 'Servicepartner', 8: 'Servicepartner', 9: 'Disposition', 10: 'Finanzen', 11: 'Finanzen', 12: 'Disposition'};

async function loadData() {
  const [k, orders, wl, inv, t, mon, ag, cs, sw, cust] = await Promise.all([api('/api/kpis'), api('/api/orders'), api('/api/worklist?role=' + WL_ROLE[role]),
    api('/api/invoices'), api('/api/transition'), api('/api/monitor'), api('/api/agents'), api('/api/cases'), api('/api/sapwissen'), api('/api/customers')]);
  const today = META.today.slice(0, 10), open_ = orders.filter(o => !o.done_at);
  const openInv = inv.filter(i => i.status !== 'bezahlt'), overdue = openInv.filter(i => i.due && i.due.slice(0, 10) < today);
  const invoicedOrders = new Set(inv.map(i => i.order_id));
  const unbilled = open_.filter(o => o.step >= 8 && o.step <= 10 && !invoicedOrders.has(o.id));
  const totalEv = sum(ag.agents, a => a.events);
  const blocked = open_.filter(o => /^(Nacharbeit|Folgetermin|Fehler|Duldung)/.test(o.status || '') || o.step === 4);
  const D = {k, orders, wl, inv, t, mon, ag, cs, sw, cust, today, open: open_, openInv, overdue, unbilled, blocked, totalEv,
    noSwitch: totalEv ? Math.round((1 - t.sap_calls / totalEv) * 100) : null, tco: tcoModel()};
  XS.data = D; GQ = orders;
  return D;
}

/* TCO-Modell: dieselbe Rechnung wie „Kosten 10 Jahre“, mit den dort hinterlegten Best- und Worst-Werten */
function tcoModel(sm = false) {
  const get = (id, c) => { const el = $('#' + id); return +(el.dataset[c] ?? el.value) || 0; };
  const run = c => { let delivered = 0, cr = 0, cs = 0, co = 0, be = null; const ny = Math.max(1, get('b_implyears', c)), per = get('b_impl', c) / ny;
    const rest = c === 'best' ? {0: 1, 1: .8, 2: .5, 3: .25} : {0: 1, 1: 1, 2: .8, 3: .6};
    for (let i = 0; i < 10; i++) {
      let r = get('b_fue', c) * (1 + get('b_over', c) / 100) * get('b_rate', c) * 12 * Math.pow(1 + get('b_esc', c) / 100, i); if (!i) r *= 1 - get('b_credit', c) / 100;
      const m = get('b_maint', c) * Math.pow(1 + get('b_idx', c) / 100, i), inv = i < ny ? per : 0, s = sm ? get('b_sm', c) / 100 * delivered : 0; delivered += inv;
      cr += r; co += m; cs += inv + s + get('b_infra', c) + (i in rest ? rest[i] : get('b_rest', c) / 100) * m; if (be === null && cs < cr) be = 2027 + i;
    }
    return {rise: cr, onprem: co, st: cs, save: 1 - cs / cr, be, impl: get('b_impl', c)}; };
  return {best: run('best'), worst: run('worst')};
}
const mio = v => (v / 1e6).toLocaleString('de-DE', {minimumFractionDigits: 1, maximumFractionDigits: 1}) + ' Mio. €';
const pct = v => Math.round(v * 100) + ' %';
const mioR = (a, b) => `${(a / 1e6).toLocaleString('de-DE', {minimumFractionDigits: 1, maximumFractionDigits: 1})}–${mio(b)}`;

/* ---------- Prozesskette (COO, CEO) ---------- */
function chainHTML(D, compact) {
  const modes = modesOf(D.t);
  return `<div class="chain">${META.steps.map(([n, title, proc]) => { const here = D.open.filter(o => o.step === n);
    const m = proc === 'app' ? 'app' : modes[proc], urg = here.filter(o => o.priority === 'dringend').length, blk = here.filter(o => D.blocked.includes(o)).length;
    const age = here.length ? Math.round(sum(here, o => Math.max(0, dayDiff(D.today, o.updated_at || D.today))) / here.length) : null;
    return `<button class="cstep ${here.length ? 'has' : ''} ${blk ? 'blk' : ''}" data-step="${n}" aria-label="${n}. ${esc(title)}: ${here.length} Vorgänge">
      <span class="cn">${n}</span><span class="ct">${esc(title)}</span><span class="cc">${here.length}</span>
      ${compact ? '' : `<span class="cm"><i class="m-${m}"></i>${esc(MODE_LABEL[m])}</span><span class="cr">${esc(STEP_ROLE[n])}${age ? ' · Ø ' + age + ' T.' : ''}</span>`}
      ${blk ? `<span class="cb">${blk} blockiert</span>` : urg ? `<span class="cb u">${urg} dringend</span>` : ''}</button>`; }).join('')}</div><div id="chainlist"></div>`;
}
document.addEventListener('click', e => { const b = e.target.closest('.cstep'); if (!b || !XS.data) return;
  const n = +b.dataset.step, here = XS.data.open.filter(o => o.step === n);
  document.querySelectorAll('.cstep').forEach(x => x.classList.toggle('sel', x === b));
  const box = $('#chainlist'); if (!box) return;
  box.innerHTML = here.length ? `<table><tr><th>Vorgang</th><th>Fall</th><th>Ort</th><th>Status</th><th>seit</th><th></th></tr>${here.map(o => `<tr><td><b>${esc(o.id)}</b></td><td>${esc(o.case_short)}</td><td>${esc(o.city)}</td><td>${esc(o.status)}</td><td>${dayDiff(XS.data.today, o.updated_at || XS.data.today)} T.</td><td><button class="lnk" data-open="${esc(o.id)}">Öffnen</button></td></tr>`).join('')}</table>`
    : `<p class="small muted">In Schritt ${n} liegt gerade kein offener Vorgang.</p>`; });
document.addEventListener('click', e => { const b = e.target.closest('[data-open]'); if (!b) return; setCtx(b.dataset.open);
  if (!b.closest('#board, #detail, #v-finanzen, #v-monitor, #v-cases')) { e.preventDefault(); open(b.dataset.open); } });

/* ---------- Cockpits ---------- */
function hello(R, D, extra) {
  const h = new Date().getHours(), need = D.wl.filter(w => w.action_needed).length;
  return `<div class="phead"><div><h1>${h < 11 ? 'Guten Morgen' : h < 18 ? 'Guten Tag' : 'Guten Abend'}, ${esc(R.hello)}</h1><p class="muted">${esc(R.focus)} · ${need ? need + (need === 1 ? ' Vorgang wartet' : ' Vorgänge warten') + ' auf Sie' : 'nichts wartet auf Sie'} · Rollenansicht zur Demonstration, keine Zugriffskontrolle</p></div>
    <div class="row">${extra || ''}<a class="btn pri" href="${R.primary[0]}" ${R.primary[0].endsWith('.html') ? 'target="_blank" rel="noopener"' : ''}>${esc(R.primary[1])}</a></div></div>`;
}
function tasksHTML(items, empty) {
  return items.length ? items.map(x => `<div class="task"><span class="dot ${x.p === 'dringend' || x.p === 'überfällig' ? 'd' : x.need ? 'e' : ''}" aria-hidden="true"></span><div><b>${esc(x.t)}</b><small>${esc(x.s)}</small></div>
    ${x.type === 'order' ? `<button data-open="${esc(x.id)}">${x.need ? 'Bearbeiten' : 'Öffnen'}</button>` : `<button data-wl="${esc(x.type)}|${esc(x.id)}">Bearbeiten</button>`}</div>`).join('') : `<div class="emptyc">${esc(empty || 'Keine offenen Vorgänge.')}</div>`;
}
document.addEventListener('click', e => { const b = e.target.closest('[data-wl]'); if (!b) return; const [type, id] = b.dataset.wl.split('|'); sel = {type, id}; location.hash = 'arbeitsplatz'; });
const wlTasks = (D, f) => D.wl.filter(f || (() => true)).slice(0, 6).map(w => ({id: w.id, type: w.type, t: w.title, s: w.sub, p: w.prio, need: w.action_needed}));

function execBrief(D) {
  const urg = D.open.filter(o => o.priority === 'dringend').length, ph = D.t.phases[D.t.phase];
  const ready = D.t.processes.filter(p => p.mode === 'parallel' && !p.recon.open && (p.runs.parallel || 0) > 0);
  const parts = [`${D.open.length} Aufträge sind in Arbeit${urg ? `, davon ${urg} dringend wegen der Funkpflicht zum 31.12.2026` : ''}.`,
    D.openInv.length ? `${eur0(sum(D.openInv, i => i.gross - i.paid))} sind offen, ${D.overdue.length ? D.overdue.length + ' Rechnungen überfällig' : 'nichts davon überfällig'}.` : 'Es gibt keine offenen Forderungen.',
    D.k.open_diffs ? `${D.k.open_diffs} Abweichungen aus dem Parallelbetrieb brauchen eine Entscheidung, bevor Prozesse umschalten.` : 'Der Parallelbetrieb läuft ohne offene Abweichung.',
    `Im Szenario ${ph ? ph.label : 'individuell'} führt STEGARC ${D.t.processes.filter(p => p.mode === 'stegarc').length} von ${D.t.processes.filter(p => !p.fixed).length} Prozessen${ready.length ? `; bereit zum Umschalten: ${ready.map(p => p.label).join(', ')}` : ''}.`];
  return `<div class="brief"><span class="tag ber">aus den aktuellen Daten</span><p>${parts.map(esc).join(' ')}</p></div>`;
}
function decisions(D) {
  const out = [];
  const seenP = new Set();
  D.t.recon.filter(r => r.diff && !r.resolved && !seenP.has(r.process) && seenP.add(r.process)).slice(0, 3).forEach(r => out.push({k: 'Risiko', t: `Abweichung ${D.t.processes.find(p => p.process === r.process)?.label || r.process}`, b: r.note, imp: 'Blockiert das Umschalten dieses Prozesses', a: ['#abloesung', 'Klären']}));
  D.mon.process.alerts.filter(a => a.severity === 'hoch').slice(0, 2).forEach(a => out.push({k: 'Termin', t: a.title, b: a.text, imp: 'Gesetzliche Frist, Bußgeld- und Abrechnungsrisiko', a: a.order ? ['open:' + a.order, 'Vorgang öffnen'] : ['#monitor', 'Ansehen']}));
  const unmapped = D.sw.processes.filter(p => p.mode === 'parallel' && p.stage < 3);
  if (unmapped.length) out.push({k: 'Transformation', t: 'SAP-Wissen vor dem Umschalten vervollständigen', b: unmapped.map(p => p.label).join(', '), imp: 'Ohne kartiertes Wissen gehen Regeln beim Wechsel verloren', a: ['#uebergang', 'Zum SAP-Übergang']});
  out.push({k: 'Potenzial', t: 'Kostenpfad festlegen: RISE oder STEGARC', b: `Modell: STEGARC ${pct(D.tco.best.save)} bis ${pct(D.tco.worst.save)} unter RISE über 10 Jahre, ohne Wartungsvertrag`, imp: 'Größter finanzieller Hebel', a: ['#value', 'Business Value']});
  return out.map(d => `<div class="dec"><span class="dk">${esc(d.k)}</span><div><b>${esc(d.t)}</b><small>${esc(d.b)}</small><small class="imp">Auswirkung: ${esc(d.imp)}</small></div>
    ${d.a[0].startsWith('open:') ? `<button data-open="${esc(d.a[0].slice(5))}">${esc(d.a[1])}</button>` : `<a class="btn" href="${d.a[0]}">${esc(d.a[1])}</a>`}</div>`).join('');
}
function valueSummary(D) {
  const z = D.t.z_total.length, zr = D.t.z_retired.length;
  const cols = [['Nachgewiesen in der Demo', 'sim', [[D.noSwitch != null ? D.noSwitch + ' %' : '–', 'Arbeitsschritte ohne Wechsel ins Altsystem'], [sum(D.ag.agents, a => a.decisions), 'Agentenvorschläge zur Freigabe']]],
    ['Erwartet', 'mod', [[`${pct(D.tco.best.save)}–${pct(D.tco.worst.save)}`, 'weniger Kosten als RISE in 10 Jahren'], [`ab ${D.tco.worst.be}–${D.tco.best.be}`, 'kumuliert günstiger']]],
    ['Zusätzliches Potenzial', 'ber', [[`${z - zr} von ${z}`, 'Z-Objekte noch abzulösen'], [D.sw.total - D.sw.mapped, 'Prozesse mit offenem SAP-Wissen']]],
    ['Investition', 'ann', [[mioR(D.tco.best.impl, D.tco.worst.impl), 'Entwicklung und Implementierung, einmalig'], ['optional', 'Service und Wartung']]],
    ['Risiken', 'ber', [[D.k.open_diffs, 'offene Abweichungen im Parallelbetrieb'], [D.mon.process.alerts.filter(a => a.severity === 'hoch').length, 'Warnungen mit hoher Priorität']]]];
  return `<div class="vsum">${cols.map(([t, tg, rows]) => `<div><div class="vh">${esc(t)} ${tagH(tg)}</div>${rows.map(([v, l]) => `<div class="vv"><b>${esc(v)}</b><span>${esc(l)}</span></div>`).join('')}</div>`).join('')}</div>`;
}

const LAYOUT = {
  exec(R, D) {
    return hello(R, D) + execBrief(D) + `<div class="kgrid">${[
      kpi({l: 'Aufträge in Arbeit', v: D.open.length, hint: `${D.orders.length - D.open.length} abgeschlossen`, href: '#board', basis: 'Alle Aufträge ohne Abschlussdatum.'}),
      kpi({l: 'Fakturiert', v: eur0(sum(D.inv, i => i.gross)), hint: `${D.inv.length} Rechnungen`, href: '#finanzen', basis: 'Summe der Bruttobeträge aller Rechnungen.'}),
      kpi({l: 'Automatisierungsgrad', v: D.noSwitch ?? '–', u: D.noSwitch != null ? ' %' : '', tag: 'ber', hint: 'Schritte ohne Altsystem', href: '#protokoll', basis: `Anteil der protokollierten Arbeitsschritte, die ohne SAP oder Dynamics auskamen: ${D.t.sap_calls} von ${D.totalEv} brauchten ein Altsystem.`}),
      kpi({l: 'Transformationsfortschritt', v: pct(D.t.share_stegarc), tag: 'ber', hint: `${D.t.processes.filter(p => p.mode === 'parallel').length} im Parallelbetrieb`, href: '#abloesung', basis: 'Anteil der umstellbaren Prozesse, die STEGARC führt (Finanzen bleibt in SAP).'}),
      kpi({l: 'TCO-Potenzial', v: `${pct(D.tco.best.save)}–${pct(D.tco.worst.save)}`, tag: 'mod', hint: 'unter RISE, 10 Jahre', href: '#value', basis: 'Modell „Kosten 10 Jahre“ ohne Wartungsvertrag, Best bis Worst Case.'})].join('')}</div>`
      + `<div class="cgrid"><div class="ccol">${card('Entscheidungsbedarf', decisions(D))}${card('Wertschöpfungskette', chainHTML(D, true), '<a href="#board">Aufträge →</a>')}</div>`
      + `<div class="ccol">${card('Business Value', valueSummary(D), '<a href="#value">Details →</a>')}</div></div>`;
  },
  cfo(R, D) {
    const age = i => dayDiff(D.today, (i.due || D.today));
    const buckets = [['nicht fällig', i => age(i) < 1, 'var(--good)'], ['1–7 Tage', i => age(i) >= 1 && age(i) <= 7, '#f0a020'], ['8–21 Tage', i => age(i) > 7 && age(i) <= 21, '#e06a1a'], ['> 21 Tage', i => age(i) > 21, 'var(--mag)']];
    const paid = D.inv.filter(i => i.status === 'bezahlt');
    const byKind = Object.entries(D.inv.reduce((a, i) => (a[i.kind] = (a[i.kind] || 0) + i.gross, a), {}));
    const pipe = [[8, 'Rückmeldung'], [9, 'Abnahme'], [10, 'Rechnung'], [11, 'Zahlung']].map(([n, l]) => ({l, v: D.open.filter(o => o.step === n).length}));
    return hello(R, D) + `<div class="kgrid">${[
      kpi({l: 'Umsatz fakturiert', v: eur0(sum(D.inv, i => i.gross)), href: '#finanzen', basis: 'Summe aller Rechnungen brutto, aus SAP SD oder STEGARC.'}),
      kpi({l: 'Offene Forderungen', v: eur0(sum(D.openInv, i => i.gross - i.paid)), hint: `${D.openInv.length} Rechnungen`, href: '#finanzen', basis: 'Brutto minus Zahlungen aller nicht bezahlten Rechnungen.'}),
      kpi({l: 'Überfällig', v: eur0(sum(D.overdue, i => i.gross - i.paid)), tone: D.overdue.length ? 'bad' : 'good', hint: `${D.overdue.length} Rechnungen`, href: '#finanzen', basis: 'Offene Rechnungen mit Fälligkeit vor dem Demo-Datum.'}),
      kpi({l: 'Erbracht, nicht fakturiert', v: D.unbilled.length, u: ' Aufträge', tone: D.unbilled.length ? 'warn' : '', tag: 'ber', href: '#board', basis: 'Aufträge in Rückmeldung, Abnahme oder Rechnung ohne Rechnung.'}),
      kpi({l: 'Zahlungsziel Ø', v: D.openInv.length ? Math.round(sum(D.openInv, i => Math.max(0, dayDiff(i.due || D.today, i.issued || D.today))) / D.openInv.length) : '–', u: D.openInv.length ? ' Tage' : '', tag: 'ber', hint: 'offene Rechnungen', basis: 'Tage von Rechnungsdatum bis Fälligkeit, Mittel über offene Rechnungen. DSO folgt, sobald Zahlungen mit Datum vorliegen.'}),
      kpi({l: 'TCO 10 Jahre STEGARC', v: mioR(D.tco.best.st, D.tco.worst.st), tag: 'mod', hint: `RISE: ${mioR(D.tco.best.rise, D.tco.worst.rise)}`, href: '#business', basis: 'Modell „Kosten 10 Jahre“, ohne Wartungsvertrag.'})].join('')}</div>`
      + `<div class="cgrid"><div class="ccol">${card('Forderungen nach Fälligkeit', hbars(buckets.map(([l, f, c]) => { const a = D.openInv.filter(f); return {l, s: `${a.length} Rechnungen`, v: sum(a, i => i.gross - i.paid), t: eur0(sum(a, i => i.gross - i.paid)), c}; })))}
        ${card('Offene Posten bis zum Auftrag', D.openInv.length ? `<table><tr><th>Rechnung</th><th>Kunde</th><th>offen</th><th>fällig</th><th>Mahnung</th><th>Auftrag</th></tr>${D.openInv.map(i => `<tr><td><b>${esc(i.id)}</b></td><td>${esc(i.customer || '')}</td><td>${eur(i.gross - i.paid)}</td><td>${fdate(i.due)}</td><td>${i.dunning ? 'Stufe ' + i.dunning : '–'}</td><td><button class="lnk" data-open="${esc(i.order_id)}">${esc(i.order_id)} →</button></td></tr>`).join('')}</table>` : '<div class="emptyc">Keine offenen Posten.</div>')}</div>
        <div class="ccol">${card('Rechnungs-Pipeline', hbars(pipe) + `<p class="small muted">Aufträge kurz vor und nach der Rechnung. ${D.unbilled.length ? `<b>${D.unbilled.length}</b> erbracht, noch ohne Rechnung.` : ''}</p>`)}
        ${card('Umsatz nach Vertragsart', byKind.length ? hbars(byKind.map(([l, v]) => ({l, v, t: eur0(v)}))) : '<div class="emptyc">Noch kein Umsatz.</div>')}</div></div>`;
  },
  coo(R, D) {
    const partners = META.partners, util = partners.length ? sum(partners, p => p.open_jobs / p.capacity_week) / partners.length : 0;
    return hello(R, D) + `<div class="kgrid">${[
      kpi({l: 'Aktive Aufträge', v: D.open.length, href: '#board', basis: 'Aufträge ohne Abschluss.'}),
      kpi({l: 'Blockiert', v: D.blocked.length, tone: D.blocked.length ? 'warn' : 'good', tag: 'ber', basis: 'In Prüfung, Nacharbeit, Folgetermin oder Duldung.'}),
      kpi({l: 'Abgeschlossen', v: D.orders.length - D.open.length}),
      kpi({l: 'Erstbesuch erfolgreich', v: D.mon.process.kpi.done_orders ? pct(D.mon.process.kpi.first_visit_rate) : '–', tag: 'ber', hint: D.mon.process.kpi.done_orders ? '' : 'noch kein Abschluss', basis: 'Anteil abgeschlossener Aufträge ohne Folgetermin (First-Time-Fix).'}),
      kpi({l: 'Partner-Auslastung', v: pct(util), tag: 'ber', href: '#stamm', basis: 'Offene Aufträge geteilt durch Wochenkapazität, Mittel über alle Partner.'}),
      kpi({l: 'Eskalationen', v: D.mon.process.alerts.filter(a => a.severity === 'hoch').length, tone: D.mon.process.alerts.some(a => a.severity === 'hoch') ? 'bad' : 'good', href: '#monitor', basis: 'Warnungen mit hoher Priorität aus der Prozessüberwachung.'})].join('')}</div>`
      + card('Wertschöpfungskette: Schritt anklicken für die Vorgänge', chainHTML(D), '<a href="#board">Prozessboard →</a>')
      + `<div class="cgrid" style="margin-top:16px"><div class="ccol">${card('Für Sie jetzt', tasksHTML(wlTasks(D)), '<a href="#arbeitsplatz">Inbox →</a>')}</div><div class="ccol">${card('Hinweise aus dem Betrieb', feedHTML(D), '<a href="#monitor">Monitoring →</a>')}</div></div>`;
  },
  cio(R, D) {
    const ok = D.mon.infra.filter(s => s.status === 'ok').length;
    return hello(R, D) + `<div class="kgrid">${[
      kpi({l: 'Systeme verfügbar', v: `${ok} von ${D.mon.infra.length}`, tone: ok === D.mon.infra.length ? 'good' : 'warn', tag: 'sim', href: '#monitor', basis: 'Status der angebundenen Systeme; SAP und Drittsysteme sind in der Demo simuliert.'}),
      kpi({l: 'SAP-Zugriffe je Auftrag', v: D.t.sap_calls_per_order ?? '–', tag: 'ber', href: '#protokoll', basis: 'Protokollierte Zugriffe auf SAP oder Dynamics geteilt durch Aufträge.'}),
      kpi({l: 'Offene Abweichungen', v: D.k.open_diffs, tone: D.k.open_diffs ? 'warn' : 'good', href: '#abloesung', basis: 'Abgleich Altsystem gegen STEGARC im Parallelbetrieb.'}),
      kpi({l: 'SAP-Wissen kartiert', v: `${D.sw.mapped} von ${D.sw.total}`, tag: 'ber', href: '#uebergang', basis: 'Prozesse mit vollständig extrahiertem Wissen (Belege, Konfiguration, Code, Abläufe).'}),
      kpi({l: 'Z-Objekte abgelöst', v: `${D.t.z_retired.length} von ${D.t.z_total.length}`, tag: 'ber', href: '#zcode'})].join('')}</div>`
      + `<div class="cgrid"><div class="ccol">${card('Systeme und Schnittstellen', `<div class="infra">${D.mon.infra.map(s => `<div class="isys ${s.status}"><b>${esc(s.name)}</b><span class="small muted">${esc(s.role)}</span><span class="small">${s.status === 'ok' ? '● verfügbar' : '▲ ' + esc(s.status)} · ${s.latency_ms != null ? s.latency_ms + ' ms' : '–'} ${s.simulated ? '· simuliert' : ''}</span></div>`).join('')}</div>`, '<a href="#arch">Architektur →</a>')}
        ${card('Wer führt welchen Prozess', hbars(D.t.processes.map(p => { const st = D.sw.processes.find(x => x.process === p.process); return {l: p.label, s: `Wissen: ${st ? st.stage_label : '–'}`, v: {sap: 1, parallel: 2, stegarc: 3}[p.mode] || 1, t: MODE_LABEL[p.mode], c: MODEC[p.mode]}; }), 3), '<a href="#abloesung">Transformation →</a>')}</div>
        <div class="ccol">${card('Datenplattform', `<div class="vv"><b>${esc(D.mon.snowflake.connection?.status || D.mon.snowflake.connection?.mode || 'simuliert')}</b><span>Snowflake-Verbindung</span></div><div class="vv"><b>${D.mon.snowflake.tables.length}</b><span>Tabellen im Export</span></div><div class="vv"><b>${D.mon.snowflake.syncs.length}</b><span>Synchronisierungen</span></div>`, '<a href="#monitor">Details →</a>')}${card('Hinweise', feedHTML(D))}</div></div>`;
  },
  sales(R, D) {
    const L = D.cs.leads, quotes = L.filter(l => l.quote), vol = sum(quotes, l => (l.quote.once || 0) + (l.quote.year || 0));
    const prio = c => ({umruestung: 0, rwm: 1, neubau: 2, eichtausch: 3}[c] ?? 4);
    const openL = L.filter(l => ['neu', 'Angebot'].includes(l.status)).sort((a, b) => prio(a.case_type) - prio(b.case_type));
    return hello(R, D) + `<div class="kgrid">${[
      kpi({l: 'Neue Anfragen', v: L.filter(l => l.status === 'neu').length, tone: L.some(l => l.status === 'neu') ? 'warn' : '', href: '#cases'}),
      kpi({l: 'Offene Angebote', v: L.filter(l => l.status === 'Angebot').length, href: '#cases'}),
      kpi({l: 'Angebotsvolumen', v: eur0(vol), tag: 'ber', hint: 'einmalig plus erstes Jahr', basis: 'Summe der Angebote: Montage einmalig plus Jahresbetrag Miete, Service oder Wartung.'}),
      kpi({l: 'Conversion', v: L.length ? pct(D.orders.length / L.length) : '–', tag: 'ber', basis: 'Aufträge geteilt durch Anfragen in dieser Demo.'})].join('')}</div>`
      + `<div class="cgrid"><div class="ccol">${card('Anfragen und Angebote, nach Priorität', openL.length ? `<table><tr><th>Anfrage</th><th>Kunde</th><th>Fall</th><th>Status</th><th>Aktion</th></tr>${openL.map(l => `<tr><td><b>${esc(l.id)}</b></td><td>${esc(l.customer)}</td><td>${esc(META.cases[l.case_type]?.short || l.case_type)}</td><td>${esc(l.status)}</td>
          <td>${l.status === 'neu' ? `<button class="lnk" data-quote="${esc(l.id)}">Angebot erstellen</button>` : `<button class="lnk" data-accept="${esc(l.quote.id)}">Annahme buchen</button>`}</td></tr>`).join('')}</table><p class="msg" id="salesmsg"></p>` : '<div class="emptyc">Keine offenen Anfragen.</div>', '<a href="#cases">Alle →</a>')}</div>
        <div class="ccol">${card('Vom Lead zum Auftrag', hbars([{l: 'Anfragen', v: L.length}, {l: 'Angebote', v: quotes.length}, {l: 'Aufträge', v: D.orders.length}, {l: 'Abgeschlossen', v: D.orders.length - D.open.length, c: 'var(--good)'}]))}${card('Kunden', D.cust.slice(0, 6).map(c => `<div class="vv"><b>${c.orders}</b><span><a href="#kunde" data-cust="${esc(c.id)}">${esc(c.name)}</a></span></div>`).join(''), '<a href="#kunde">Kunde 360 →</a>')}</div></div>`;
  },
  backoffice(R, D) {
    const checks = D.open.filter(o => o.step === 4);
    return hello(R, D) + `<div class="kgrid">${[
      kpi({l: 'Prüfungen offen', v: checks.length, tone: checks.length ? 'warn' : 'good', href: '#arbeitsplatz', basis: 'Aufträge in Schritt 4 mit offener Entscheidung.'}),
      kpi({l: 'Entscheidungen', v: D.wl.filter(w => w.action_needed).length, href: '#arbeitsplatz'}),
      kpi({l: 'Abweichungen', v: D.k.open_diffs, href: '#abloesung', basis: 'Parallelbetrieb: Altsystem und STEGARC kommen zu unterschiedlichen Ergebnissen.'}),
      kpi({l: 'Kunden ohne E-Rechnung', v: '–', tag: 'ann', hint: 'Prüfung ab 2027', basis: 'In den Stammdaten der Demo hinterlegt; Auswertung folgt.'})].join('')}</div>`
      + `<div class="cgrid"><div class="ccol">${card('Für Sie jetzt', tasksHTML(wlTasks(D)), '<a href="#arbeitsplatz">Inbox →</a>')}</div><div class="ccol">${card('Agenten und Hinweise', feedHTML(D), '<a href="#ki">KI →</a>')}</div></div>`;
  },
  dispo(R, D) {
    const P = META.partners, rwmOpen = D.open.filter(o => o.case_type === 'rwm' && o.step <= 7);
    const exc = [];
    P.filter(p => p.open_jobs / p.capacity_week > .85).forEach(p => { const alt = P.filter(x => x.id !== p.id && x.open_jobs / x.capacity_week < .6).sort((a, b) => b.quality - a.quality)[0];
      exc.push({w: `${p.name} ist zu ${pct(p.open_jobs / p.capacity_week)} ausgelastet`, y: 'Neue Termine dort verzögern Montage und Abrechnung', i: 'Termintreue sinkt, Funkpflicht-Aufträge rutschen', alt: alt ? `${alt.name}: ${pct(alt.open_jobs / alt.capacity_week)} ausgelastet, Qualität ${pct(alt.quality)}` : 'kein Partner unter 60 %', a: ['#board', 'Aufträge umplanen']}); });
    const seenO = new Set();
    D.t.recon.filter(r => r.diff && !r.resolved && r.process === 'disposition' && !seenO.has(r.order_id) && seenO.add(r.order_id)).forEach(r => exc.push({w: 'Altprozess wählt Partner ohne Qualifikation', y: r.note, i: 'Rauchwarnmelder dürfen nur Fachkräfte nach DIN 14676-1 montieren', alt: P.filter(p => p.rwm_cert).map(p => p.name).slice(0, 2).join(', '), a: r.order_id ? ['open:' + r.order_id, 'Partner tauschen'] : ['#abloesung', 'Klären']}));
    D.open.filter(o => (o.status || '').startsWith('Folgetermin')).forEach(o => exc.push({w: `${o.id}: Mieter nicht angetroffen`, y: 'Einheiten offen, Abnahme und Rechnung warten', i: 'Folgetermin wird als Position FT berechnet', alt: 'Termin am frühen Abend, Aushang zwei Wochen vorher (Erfahrungswissen)', a: ['open:' + o.id, 'Folgetermin planen']}));
    const days = [...Array(7)].map((_, i) => { const d = new Date(D.today); d.setDate(d.getDate() + i); return d.toISOString().slice(0, 10); });
    const appts = D.open.filter(o => o.appointment);
    return hello(R, D) + `<div class="kgrid">${[
      kpi({l: 'Zu planen', v: D.open.filter(o => o.step === 6).length, href: '#board', basis: 'Aufträge in Schritt 6 (Partner und Termin).'}),
      kpi({l: 'Montage läuft', v: D.open.filter(o => o.step === 7).length, href: '#board'}),
      kpi({l: 'Folgetermine', v: D.open.filter(o => (o.status || '').startsWith('Folgetermin')).length, tone: D.open.some(o => (o.status || '').startsWith('Folgetermin')) ? 'warn' : 'good'}),
      kpi({l: 'Rauchwarnmelder offen', v: rwmOpen.length, hint: 'nur mit Fachkraft', basis: 'Offene Aufträge Rauchwarnmelderservice bis zur Montage.'})].join('')}</div>`
      + card('Ausnahmen mit Lösungsvorschlag', exc.length ? exc.map(x => `<div class="exc"><div><span class="xq">Was ist passiert</span><b>${esc(x.w)}</b></div><div><span class="xq">Warum relevant</span>${esc(x.y)}</div><div><span class="xq">Auswirkung</span>${esc(x.i)}</div><div><span class="xq">Alternative</span>${esc(x.alt)}</div>
        <div>${x.a[0].startsWith('open:') ? `<button data-open="${esc(x.a[0].slice(5))}">${esc(x.a[1])}</button>` : `<a class="btn" href="${x.a[0]}">${esc(x.a[1])}</a>`}</div></div>`).join('') : '<div class="emptyc">Keine Ausnahmen.</div>', `${tagH('ber')}`)
      + `<div class="cgrid" style="margin-top:16px"><div class="ccol">${card('Einsatzplanung, nächste 7 Tage', `<div class="cal">${days.map(d => { const a = appts.filter(o => o.appointment.slice(0, 10) === d);
          return `<div class="cday ${a.length ? 'has' : ''}"><b>${new Date(d).toLocaleDateString('de-DE', {weekday: 'short', day: '2-digit', month: '2-digit'})}</b>${a.map(o => `<button class="capp" data-open="${esc(o.id)}">${esc(o.appointment.slice(11, 16))} ${esc(o.id)}<small>${esc(o.city)}</small></button>`).join('') || '<small class="muted">frei</small>'}</div>`; }).join('')}</div>`)}
        ${card('Auslastung der Servicepartner', hbars(P.map(p => ({l: p.name, s: `Regionen ${p.regions}`, v: p.open_jobs, t: pct(p.open_jobs / p.capacity_week), c: p.open_jobs / p.capacity_week > .85 ? 'var(--mag)' : 'var(--stg)'})), Math.max(...P.map(p => p.capacity_week))))}</div>
        <div class="ccol">${card('Qualifikationen', `<table class="qm"><tr><th>Partner</th><th>Gewerbe</th><th>DIN 14676</th><th>Qualität</th></tr>${P.map(p => `<tr><td>${esc(p.name)}</td><td>${p.commercial ? '✓ ja' : '– nein'}</td><td>${p.rwm_cert ? '✓ ja' : '– nein'}</td><td>${pct(p.quality)}</td></tr>`).join('')}</table>`)}
        ${card('Für Sie jetzt', tasksHTML(wlTasks(D)), '<a href="#arbeitsplatz">Inbox →</a>')}</div></div>`;
  },
  service(R, D) {
    const tickets = D.wl.filter(w => w.type === 'ticket');
    return hello(R, D) + `<div class="kgrid">${[
      kpi({l: 'Offene Anliegen', v: tickets.length, tone: tickets.length ? 'warn' : 'good', href: '#arbeitsplatz', basis: 'Tickets aus Zendesk im Arbeitsplatz.'}),
      kpi({l: 'Aufträge mit Kundenkontakt', v: D.open.filter(o => [6, 7].includes(o.step)).length, hint: 'Termin oder Montage', href: '#board'}),
      kpi({l: 'Eskalationen', v: D.mon.process.alerts.filter(a => a.severity === 'hoch').length, href: '#monitor'}),
      kpi({l: 'Kunden', v: D.cust.length, href: '#kunde'})].join('')}</div>`
      + `<div class="cgrid"><div class="ccol">${card('Anliegen', tasksHTML(wlTasks(D, w => w.type === 'ticket' || w.type === 'order')), '<a href="#arbeitsplatz">Inbox →</a>')}</div>
        <div class="ccol">${card('Kunde 360 öffnen', D.cust.map(c => `<div class="vv"><b>${c.orders}</b><span><a href="#kunde" data-cust="${esc(c.id)}">${esc(c.name)}</a><br><small class="muted">${esc(c.kind)} · ${c.properties} Objekt${c.properties === 1 ? '' : 'e'}</small></span></div>`).join(''))}</div></div>`;
  },
  partner(R, D) {
    const jobs = D.open.filter(o => [6, 7].includes(o.step) && o.appointment).sort((a, b) => a.appointment.localeCompare(b.appointment));
    return hello(R, D) + `<div class="cgrid"><div class="ccol">${card('Ihre nächsten Einsätze', jobs.length ? jobs.map(o => `<div class="job"><div class="jt">${esc(fmt(o.appointment))}</div><div><b>${esc(o.street)}, ${esc(o.city)}</b><small>${esc(o.case_short)} · ${esc(o.id)} · ${esc(o.status)}</small></div><a class="btn pri big" href="mobile.html" target="_blank" rel="noopener">In der App starten</a></div>`).join('') : '<div class="emptyc">Keine Termine. Disposition plant gerade.</div>')}</div>
      <div class="ccol">${card('Die App für vor Ort', `<ul class="small" style="padding-left:18px;margin:0"><li>Aufträge, Objektplan und Geräteliste offline</li><li>Wohnung für Wohnung: Geräte scannen, Fotos, Mehrmenge mit Grund</li><li>„Nicht angetroffen“ und „verweigert“ mit Folgeschritt</li><li>Unterschrift der Verwaltung, Abschluss nur vollständig</li><li>Synchronisiert, sobald Netz da ist</li></ul><a class="btn pri big" style="margin-top:12px" href="mobile.html" target="_blank" rel="noopener">Servicepartner-App öffnen</a>`)}</div></div>`;
  },
  tm(R, D) {
    return hello(R, D) + `<div class="kgrid">${[
      kpi({l: 'Prozesse auf STEGARC', v: pct(D.t.share_stegarc), tag: 'ber', href: '#abloesung'}),
      kpi({l: 'Wissen kartiert', v: `${D.sw.mapped} von ${D.sw.total}`, tag: 'ber', href: '#uebergang'}),
      kpi({l: 'Offene Abweichungen', v: D.k.open_diffs, tone: D.k.open_diffs ? 'warn' : 'good', href: '#abloesung'}),
      kpi({l: 'Z-Objekte abgelöst', v: `${D.t.z_retired.length} von ${D.t.z_total.length}`, tag: 'ber', href: '#zcode'})].join('')}</div>`
      + card('Transformation Map', transMap(D), '<a href="#abloesung">Control Center →</a>')
      + `<div class="cgrid" style="margin-top:16px"><div class="ccol">${card('Roadmap', `<div class="road">${Object.entries(D.t.phases).map(([k, p]) => `<div class="rp ${k === D.t.phase ? 'on' : ''}"><small>${esc(p.when)}</small><b>${esc(p.label)}</b><span class="small">${esc(p.text)}</span></div>`).join('')}</div>`)}</div><div class="ccol">${card('Entscheidungsbedarf', decisions(D))}</div></div>`;
  },
};
const TSTAT = ['Legacy', 'Analysiert', 'Experience Layer', 'Parallelbetrieb', 'Validiert', 'Migriert', 'Abgeschaltet'];
function transStatus(p, st, phase) {
  if (p.fixed) return 0;
  if (p.mode === 'stegarc') return st && st.stage === 3 ? 6 : 5;
  if (p.mode === 'parallel') return !p.recon.open && (p.runs.parallel || 0) > 0 ? 4 : 3;
  if (phase && phase !== 'heute') return 2;
  return st && st.stage > 0 ? 1 : 0;
}
function transMap(D) {
  return `<div class="scroll"><table class="tmap"><tr><th>Prozess</th><th>Führt heute</th><th>Ziel</th><th>Status</th><th>Abhängig von</th><th>SAP-Wissen</th><th>Abweichungen</th><th>Nächster Schritt</th></tr>${D.t.processes.map(p => {
    const st = D.sw.processes.find(x => x.process === p.process), s = transStatus(p, st, D.t.phase);
    const next = p.fixed ? 'bleibt SAP FI' : s < 3 ? 'Parallelbetrieb starten' : s === 3 ? (p.recon.open ? 'Abweichungen klären' : 'Vorgänge im Parallelbetrieb sammeln') : s === 4 ? (st && st.stage < 3 ? 'Wissen vervollständigen, dann umschalten' : 'Auf STEGARC umschalten') : s === 5 ? 'Z-Objekte stilllegen' : 'erledigt';
    return `<tr><td><b>${esc(p.label)}</b></td><td>${esc(p.mode === 'stegarc' ? 'STEGARC' : p.legacy)}</td><td>${esc(p.fixed ? 'SAP FI' : 'STEGARC')}</td>
      <td><span class="ts s${s}">${s + 1}/7 ${esc(TSTAT[s])}</span><div class="tsbar">${TSTAT.map((_, i) => `<i class="${i <= s ? 'on' : ''}"></i>`).join('')}</div></td>
      <td class="small">${esc(D.t.processes.find(x => x.process === ({serviceauftrag: 'kundenauftrag', rueckmeldung: 'serviceauftrag', faktura: 'kundenauftrag'})[p.process])?.label || '–')}</td>
      <td class="small">${esc(st ? st.stage_label : '–')}</td><td>${p.recon.open || 0}</td><td class="small">${esc(next)}</td></tr>`; }).join('')}</table></div>
    <p class="small muted">Status abgeleitet aus Modus, Abgleich und Wissensstand. „Validiert“ heißt: im Parallelbetrieb gelaufen und ohne offene Abweichung.</p>`;
}
function feedHTML(D) {
  const fe = D.mon.process.alerts.slice(0, 4).map(a => `<div class="fi"><span class="fsev ${a.severity === 'hoch' ? 'hoch' : 'mittel'}">${esc(a.severity)}</span><b>${esc(a.title)}</b><br><span class="small muted">${esc(a.text)}</span></div>`)
    .concat(D.ag.log.slice(0, 3).map(l => `<div class="fi"><span class="fsev agent">${esc(l.agent)}</span>${esc(l.text)}<br><span class="small muted">${esc(l.order || '')} · ${esc(l.status)}</span></div>`));
  return `<div class="feed">${fe.join('') || '<div class="emptyc">Alles ruhig.</div>'}</div>`;
}

async function loadRoleCockpit() {
  let D = await loadData();
  if (!D.orders.length && !loadRoleCockpit.auto) { loadRoleCockpit.auto = true; await api('/api/admin/demoday', {}); await refreshMeta(); D = await loadData(); }
  const R = ROLE_CFG[role];
  $('#v-cockpit').innerHTML = LAYOUT[R.layout](R, D) + bvBlock('cockpit');
  loadScenario(); refreshBell();
}
loaders.cockpit = loadRoleCockpit;
document.addEventListener('click', async e => {
  const q = e.target.closest('[data-quote]'), a = e.target.closest('[data-accept]'), c = e.target.closest('[data-cust]');
  if (c) { XS.ctx.customer = c.dataset.cust; return; }
  if (!q && !a) return;
  try { if (q) await api(`/api/leads/${q.dataset.quote}/quote`, {}); else { const o = await api(`/api/quotes/${a.dataset.accept}/accept`, {}); setCtx(o.id); } await loadRoleCockpit(); }
  catch (err) { const m = $('#salesmsg'); if (m) { m.className = 'msg err'; m.textContent = err.message; } }
});

/* ---------- Kunde 360 ---------- */
async function loadKunde() {
  const cs = await api('/api/customers');
  const cid = XS.ctx.customer || cs[0]?.id;
  $('#k360_sel').innerHTML = cs.map(c => `<option value="${esc(c.id)}" ${c.id === cid ? 'selected' : ''}>${esc(c.name)}</option>`).join('');
  if (!cid) { $('#k360').innerHTML = '<div class="emptyc">Keine Kunden.</div>'; return; }
  const d = await api('/api/customers/' + cid), c = d.customer;
  const openInv = d.invoices.filter(i => i.status !== 'bezahlt');
  $('#k360').innerHTML = `<div class="kgrid">${[
    kpi({l: 'Kundenart', v: c.kind, hint: c.existing ? 'Bestandskunde' : 'Neukunde'}), kpi({l: 'Aufträge', v: d.orders.length, hint: `${d.orders.filter(o => !o.done_at).length} offen`}),
    kpi({l: 'Offene Posten', v: eur0(sum(openInv, i => i.gross - i.paid)), tone: openInv.some(i => i.dunning) ? 'bad' : ''}), kpi({l: 'Anliegen offen', v: d.tickets.filter(t => t.status === 'offen').length}),
    kpi({l: 'Bonität', v: c.credit_score, tag: 'sim', hint: c.payment, basis: 'Score aus der Bonitätsprüfung; Schwelle 650, Bestandskunden 600.'})].join('')}</div>
    <div class="cgrid"><div class="ccol">${card('Aufträge', d.orders.length ? `<table><tr><th>Auftrag</th><th>Fall</th><th>Schritt</th><th>Status</th><th>Termin</th><th></th></tr>${d.orders.map(o => `<tr><td><b>${esc(o.id)}</b></td><td>${esc(META.cases[o.case_type]?.short || o.case_type)}</td><td>${o.step}. ${esc(META.steps[o.step - 1][1])}</td><td>${esc(o.status)}</td><td>${o.appointment ? esc(fmt(o.appointment)) : '–'}</td><td><button class="lnk" data-open="${esc(o.id)}">Öffnen</button></td></tr>`).join('')}</table>` : '<div class="emptyc">Keine Aufträge.</div>')}
      ${card('Rechnungen', d.invoices.length ? `<table><tr><th>Rechnung</th><th>Art</th><th>Betrag</th><th>offen</th><th>fällig</th><th>Status</th></tr>${d.invoices.map(i => `<tr><td>${esc(i.id)}</td><td>${esc(i.kind)}</td><td>${eur(i.gross)}</td><td>${eur(i.gross - i.paid)}</td><td>${fdate(i.due)}</td><td>${esc(i.status)}</td></tr>`).join('')}</table>` : '<div class="emptyc">Keine Rechnungen.</div>')}
      ${card('Verlauf über alle Systeme', d.events.length ? d.events.map(e => `<div class="fi small"><span class="sys" data-s="${esc(e.system)}">${esc(e.system)}</span> ${esc(fmt(e.ts))} · ${esc(e.order_id)} · ${esc(e.text)}</div>`).join('') : '<div class="emptyc">Noch kein Verlauf.</div>')}</div>
      <div class="ccol">${card('Stammdaten', `<div class="facts"><span>Kunde</span><b>${esc(c.id)} ${esc(c.name)}</b><span>Zahlweise</span><b>${esc(c.payment)}</b><span>E-Rechnung</span><b>${c.einvoice ? 'ja (XRechnung)' : 'nein'}</b><span>E-Mail</span><b>${esc(c.email || '–')}</b></div>`)}
      ${card('Objekte und Geräte', d.properties.map(p => `<div class="vv"><b>${p.units}</b><span>${esc(p.street)}, ${esc(p.plz)} ${esc(p.city)}<br><small class="muted">${esc(p.kind)} · ${esc(p.heating)}${d.installed.filter(x => x.property_id === p.id).map(x => ` · ${x.n} ${x.kind}${x.next_calib ? ' bis ' + fdate(x.next_calib) : ''}`).join('')}</small></span></div>`).join('') || '<div class="emptyc">Keine Objekte.</div>')}
      ${card('Anliegen', d.tickets.length ? d.tickets.map(t => `<div class="fi"><b>${esc(t.id)}</b> ${esc(t.subject)}<br><small class="muted">${esc(t.status)}</small></div>`).join('') : '<div class="emptyc">Keine Anliegen.</div>')}</div></div>` + bvBlock('kunde');
}
loaders.kunde = loadKunde;
$('#k360_sel').onchange = e => { XS.ctx.customer = e.target.value; loadKunde(); };

/* ---------- Business Value ---------- */
let VV_CASE = 'best';
async function loadValue() {
  const D = await loadData(), m = D.tco[VV_CASE], other = D.tco[VV_CASE === 'best' ? 'worst' : 'best'];
  $('#vv_fin').innerHTML = [
    kpi({l: 'TCO STEGARC 10 Jahre', v: mio(m.st), tag: 'mod', hint: 'inkl. Betrieb und SAP-Rest', href: '#business', basis: 'Implementierung einmalig, Infrastruktur, SAP-Restwartung während der Ablösung; ohne Wartungsvertrag.'}),
    kpi({l: 'RISE 10 Jahre', v: mio(m.rise), tag: 'mod', hint: 'Abo-Kosten', href: '#business', basis: 'FUE × Satz × Eskalator, Gutschrift im ersten Jahr; Sätze laut Faktencheck.'}),
    kpi({l: 'Einsparung', v: pct(m.save), tag: 'mod', tone: 'good', hint: `${VV_CASE === 'best' ? 'Worst' : 'Best'} Case: ${pct(other.save)}`}),
    kpi({l: 'Break-even', v: m.be || 'nach 2036', tag: 'mod', hint: 'kumuliert günstiger als RISE'}),
    kpi({l: 'Investition', v: mio(m.impl), tag: 'ann', hint: 'Entwicklung und Implementierung', basis: 'Annahme im Kostenmodell, anpassbar unter „TCO 10 Jahre“.'}),
    kpi({l: 'Lizenz pro Nutzer', v: '0 €', tag: 'ann', hint: 'Open Source, Wartung optional'})].join('');
  const ph = D.t.phases, cnt = k => Object.values(ph[k].modes).filter(v => v === 'stegarc').length, par = k => Object.values(ph[k].modes).filter(v => v === 'parallel').length;
  const zLeft = k => D.t.z_total.length - D.t.processes.filter(p => ph[k].modes[p.process] === 'stegarc').reduce((a, p) => a + p.z.length, 0);
  const cols = [['heute', 'Heutige Landschaft'], ['layer', 'Experience Layer'], ['ziel', 'STEGARC ERP (Zielbild)']];
  const rows = [['Führende Systeme je Vorgang', ['bis 7 (Erstgespräch)', '1 Oberfläche, Altsysteme dahinter', '1 Engine, SAP FI für Finanzen'], 'ann'],
    ['Prozesse auf STEGARC', cols.map(([k]) => `${cnt(k)} von 8${par(k) ? `, ${par(k)} parallel` : ''}`), 'ber'],
    ['Aktive Z-Objekte', cols.map(([k]) => `${zLeft(k)} von ${D.t.z_total.length}`), 'ber'],
    ['Kosten 10 Jahre', [`${mio(m.onprem)} nur SAP-Wartung, ohne Betrieb`, 'Teil der Implementierung', `${mio(m.st)} inkl. Betrieb`], 'mod'],
    ['Lizenzabhängigkeit', ['SAP und Dynamics je Nutzer', 'unverändert, Nutzung sinkt', 'keine Nutzerlizenz, SAP nur FI'], 'ann'],
    ['Prozessintegration', ['Übergaben per Hand und Z-Programm', 'durchgängige Oberfläche, Abgleich parallel', 'durchgängig in einer Engine'], 'ann'],
    ['Transformationsrisiko', ['Upgrade mit allen Z-Objekten', 'gering: lesend, Rückweg jederzeit', 'je Prozess bewertet, Rückweg bis zum Umschalten'], 'ann']];
  $('#vv_cmp').innerHTML = `<tr><th></th>${cols.map(([k, l]) => `<th class="${k === D.t.phase ? 'cur' : ''}">${esc(l)}${k === D.t.phase ? ' <span class="tag ber">aktuell</span>' : ''}</th>`).join('')}<th></th></tr>`
    + rows.map(([l, vs, tg]) => `<tr><td><b>${esc(l)}</b></td>${vs.map((v, i) => `<td class="${cols[i][0] === D.t.phase ? 'cur' : ''}">${esc(v)}</td>`).join('')}<td>${tagH(tg)}</td></tr>`).join('');
  $('#vv_ops').innerHTML = [[D.noSwitch != null ? D.noSwitch + ' %' : '–', 'Arbeitsschritte ohne Wechsel ins Altsystem'], [sum(D.ag.agents, a => a.decisions), 'Fälle, die Agenten zur Freigabe vorbereitet haben'],
    [D.mon.process.kpi.radio_rate != null ? pct(D.mon.process.kpi.radio_rate) : '–', 'Funkquote bei der Abnahme'], [D.unbilled.length, 'erbracht, noch ohne Rechnung']].map(([v, l]) => `<div class="vv"><b>${esc(v)}</b><span>${esc(l)}</span></div>`).join('');
  $('#vv_str').innerHTML = ['Unabhängig vom Hersteller: Open Source, Betrieb wo Minol will', 'Wissen aus Z-Programmen und Erfahrung bleibt als Regel erhalten', 'Kern sauber für das SAP-Upgrade, solange SAP läuft', 'Neue Funktionen ohne Lizenz- und Release-Zyklus des Herstellers'].map(t => `<div class="fi">${esc(t)}</div>`).join('');
  $('#vv_risk').innerHTML = [[mio(m.impl), 'Investition einmalig (Annahme)'], [D.k.open_diffs, 'offene Abweichungen im Parallelbetrieb'], [D.sw.total - D.sw.mapped, 'Prozesse mit offenem SAP-Wissen'], ['Rückweg', 'jeder Schritt umkehrbar bis zum Umschalten']].map(([v, l]) => `<div class="vv"><b>${esc(v)}</b><span>${esc(l)}</span></div>`).join('');
  bvInject('value');
}
loaders.value = loadValue;
$('#vv_case').onclick = e => { const b = e.target.closest('button'); if (!b) return; VV_CASE = b.dataset.c; document.querySelectorAll('#vv_case button').forEach(x => x.setAttribute('aria-pressed', x === b)); loadValue(); };

/* ---------- Digitaler Zwilling ---------- */
const USP = [
  ['Modell und Ausführung in einem', 'Werkzeuge für Prozessmodellierung und Process Mining zeigen, wie gearbeitet wird. STEGARC wickelt den Auftrag selbst ab: der Zwilling ist das System, nicht ein Bild davon.'],
  ['SAP ablösen ohne Big Bang', 'STEGARC steuert SAP über freigegebene Schnittstellen, zieht das Wissen heraus und schaltet Prozess für Prozess um, nach Parallelbetrieb und mit Rückweg.'],
  ['KI mit Regeln statt Blackbox', 'Acht Agenten mit klaren Rechten, Kennzahl vor dem Start, jede Aktion im Protokoll. Buchen nur nach Regel, kein Agent zahlt.'],
  ['Eigene Minol-KI', 'Eigene Sprachmodelle aus Z-Programmen, Vorschriften und Außendienst-Erfahrung. Jede Antwort mit Quelle, alles in Ihrer Umgebung.'],
  ['Kosten ohne Überraschung', 'Entwicklung und Implementierung einmalig. Keine Lizenz pro Nutzer, keine Abrechnung nach KI-Verbrauch. Open Source, Betrieb wo Minol will.']];
const USP_CMP = [
  ['Zeigt Prozesse, Varianten und Engpässe', 1, 1], ['Wickelt den Auftrag selbst ab (Angebot bis Zahlung)', 0, 1], ['Steuert SAP im Übergang und löst es schrittweise ab', 0, 1],
  ['Agenten mit Regeln, Protokoll und Freigabe', '–', 1], ['Wissen aus Z-Programmen wird lesbare Regel', 0, 1], ['Preis ohne Nutzerlizenz und ohne KI-Verbrauch', '–', 1], ['Quellcode bei Minol, Betrieb im eigenen RZ möglich', '–', 1]];
const MODE_L = {sap: 'Altsystem', parallel: 'Parallel', stegarc: 'STEGARC', app: 'STEGARC App'};
let ZW_Q = {};
async function loadZwilling() {
  const [T, M, R] = await Promise.all([api('/api/twin'), api('/api/mining'), api('/api/rootcause')]);
  $('#zw_usp').innerHTML = `<section class="usp"><div class="eb">Alleinstellungsmerkmal</div><h2>STEGARC ist der digitale Zwilling, der selbst arbeitet</h2>
    <p>Andere Plattformen bilden Minol ab und überlassen die Ausführung SAP, Dynamics und Z-Programmen. STEGARC bildet ab und führt aus, in einer Engine. Was hier zu sehen ist, wird aus ${T.events} protokollierten Schritten von ${T.orders} Aufträgen berechnet.</p>
    <div class="pts">${USP.map(([t, x]) => `<div class="pt"><b>${esc(t)}</b><span>${esc(x)}</span></div>`).join('')}</div></section>`
    + card('Abgrenzung', `<div style="overflow-x:auto"><table class="cmpt"><tr><th></th><th>Modellierung und Process Mining (typisch)</th><th>STEGARC</th></tr>${USP_CMP.map(([l, a, b]) => `<tr><td>${esc(l)}</td><td class="${a === 1 ? 'y' : 'n'}">${a === 1 ? '✓ ja' : a === 0 ? '– nein' : 'je nach Anbieter'}</td><td class="y">✓ ja</td></tr>`).join('')}</table></div><p class="small muted" style="margin-top:8px">Einordnung nach Produktkategorie, nicht nach einzelnen Herstellern.</p>`, tagH('ann'));
  const st = T.steps, cell = (v, c = '') => `<td class="${c}">${v}</td>`;
  const rows = [['Rolle', s => cell(esc(s.role))], ['Führt', s => cell(esc(MODE_L[s.mode] || s.mode) + (s.mode === 'sap' ? `<div class="small">${esc(s.legacy)}</div>` : ''), 'm-' + s.mode)],
    ['Agent', s => cell(s.agents.length ? s.agents.map(esc).join('<br>') : '–')], ['Offen', s => cell(`<b>${s.open}</b>`, s.open >= 2 ? 'hot' : '')],
    ['Alarme', s => cell(s.alerts || '–', s.alerts ? 'hot' : '')], ['Ø Verweildauer', s => cell(s.dwell_h ? s.dwell_h + ' h' : '–')]];
  $('#zw_twin').innerHTML = card('Der Zwilling: jeder Schritt mit Rolle, System, Agent und Lage', `<div class="twin" tabindex="0" role="region" aria-label="Zwilling je Schritt"><table><tr><th></th>${st.map(s => `<th>${s.n}</th>`).join('')}</tr>
    <tr><th>Schritt</th>${st.map(s => `<td class="hd">${esc(s.label)}</td>`).join('')}</tr>${rows.map(([l, f]) => `<tr><th>${esc(l)}</th>${st.map(f).join('')}</tr>`).join('')}</table></div>
    <div class="row small" style="margin-top:10px;gap:18px;flex-wrap:wrap"><span>${T.partners.length} Servicepartner, ${T.partners.filter(p => p.util > 1).length} über 100 % ausgelastet</span><span>${T.systems.length} Systeme, ${T.systems.filter(x => x.status !== 'ok').length} mit Hinweis</span><span>${T.agents} Agenten</span><span>${T.open} offene Aufträge, ${T.alerts} Alarme</span></div>`, tagH('ber'));
  const mx = Math.max(...M.objects.map(o => o.count), 1), sx = Math.max(...M.systems.map(o => o.events), 1);
  $('#zw_mining').innerHTML = card('Process Mining nach Geschäftsobjekten', `<p class="small muted" style="margin-top:0">Aus dem Ereignisprotokoll der Engine: wie Aufträge tatsächlich gelaufen sind, nicht wie das Konzept es vorsieht.</p>
    <b class="small">Objekte im Zwilling</b>${M.objects.map(o => `<div class="bar"><span class="l">${esc(o.type)} <span class="muted small">${esc(o.rel)}</span></span><span class="t"><i style="width:${Math.round(o.count / mx * 100)}%"></i></span><span class="n">${o.count}</span></div>`).join('')}
    <b class="small" style="display:block;margin-top:12px">Varianten (${M.variants.length})</b>${M.variants.map(v => `<div class="variant"><b>${v.count} ×</b> ${esc(v.path)}</div>`).join('')}
    <b class="small" style="display:block;margin-top:12px">Rücksprünge</b>${M.transitions.filter(t => t.back).map(t => `<div class="factor small">${esc(t.from_l)} → ${esc(t.to_l)}: ${t.count} × <span class="muted">Schleife, meist Folgetermin</span></div>`).join('') || '<p class="small muted">Keine</p>'}
    <b class="small" style="display:block;margin-top:12px">Wer hat gearbeitet (${M.events} Schritte)</b>${M.systems.slice(0, 6).map(o => `<div class="bar"><span class="l">${esc(o.system)}</span><span class="t"><i style="width:${Math.round(o.events / sx * 100)}%"></i></span><span class="n">${o.events}</span></div>`).join('')}`, tagH('ber'));
  const fm = Math.max(...R.factors.map(f => f.count), 1), bm = Math.max(...R.by_step.map(b => b.count), 1);
  $('#zw_root').innerHTML = card('Ursachen am Engpass', `<p class="small muted" style="margin-top:0">Engpass: <b>Schritt ${R.step || '–'} ${esc(R.step_label || '')}</b> mit ${R.in_step} von ${R.open} offenen Aufträgen.</p>
    ${R.by_step.filter(b => b.count).map(b => `<div class="bar"><span class="l">${b.n}. ${esc(b.label)}</span><span class="t"><i class="${b.n === R.step ? 'r' : ''}" style="width:${Math.round(b.count / bm * 100)}%"></i></span><span class="n">${b.count}</span></div>`).join('')}
    <b class="small" style="display:block;margin-top:12px">Ursachen, nach betroffenen Aufträgen</b>
    ${R.factors.filter(f => f.count).map(f => `<div class="factor"><div class="bar" style="margin:0"><span class="l"><b>${esc(f.label)}</b></span><span class="t"><i class="r" style="width:${Math.round(f.count / fm * 100)}%"></i></span><span class="n">${f.count}</span></div>
      <div class="small muted">${f.orders.map(o => `<a href="#" data-open="${esc(o)}">${esc(o)}</a>`).join(', ')} · ${Math.round(f.share * 100)} % der offenen Aufträge</div><div class="fx">→ ${esc(f.fix)}</div></div>`).join('') || '<p class="small muted">Keine Ursache erkannt</p>'}`, tagH('ber'));
  await loadWhatif();
  bvInject && bvInject('zwilling');
}
async function loadWhatif() {
  const q = new URLSearchParams(ZW_Q).toString(), W = await api('/api/whatif' + (q ? '?' + q : '')), I = W.inputs;
  const v = (k, d) => ZW_Q[k] ?? d, nf = n => n == null ? '–' : (+n).toLocaleString(window.I18N && I18N.lang === 'en' ? 'en-GB' : 'de-DE', {maximumFractionDigits: 1});
  const cs = (c, t) => `<div class="wc ${c.ok ? 'ok' : 'no'}"><h3>${t}</h3><div class="big">${c.ok ? 'schaffbar' : 'nicht schaffbar'}</div>
    <div class="small">${nf(c.jobs)} Einsätze nötig, ${nf(c.capacity)} möglich bis zur Frist · Puffer ${nf(c.buffer)}</div>
    <div class="small muted">Nichtantreffen ${Math.round(c.not_home * 100)} %, Kapazität ${Math.round(c.factor * 100)} % · ${nf(c.weeks_needed)} Wochen nötig</div></div>`;
  $('#zw_whatif').innerHTML = card(`Was wäre wenn: Funkpflicht bis ${fdate(W.deadline)}`, `<div class="wif"><div>
      <p class="small muted" style="margin-top:0">Noch ${W.weeks} Wochen ab Demo-Datum. Vorbelegt mit den Daten der Demo; für eine echte Rechnung die Zahl der Wohnungen eintragen.</p>
      <label>Wohnungen ohne Funk bis zur Frist <input type="number" min="0" data-w="units" value="${v('units', I.units)}"></label>
      <label>Wohnungen je Einsatz <input type="number" min="1" step="0.5" data-w="per_job" value="${v('per_job', I.per_job)}"></label>
      <label>Einsätze je Woche, alle Partner <input type="number" min="0" data-w="cap" value="${v('cap', I.cap)}"></label>
      <label>Nichtantreffen Best / Worst <span><input type="number" min="0" max="1" step="0.05" data-w="nh_best" value="${v('nh_best', W.best.not_home)}" style="width:70px"> <input type="number" min="0" max="1" step="0.05" data-w="nh_worst" value="${v('nh_worst', W.worst.not_home)}" style="width:70px"></span></label>
      <label>Kapazität Best / Worst <span><input type="number" min="0" max="1.5" step="0.05" data-w="cap_best" value="${v('cap_best', W.best.factor)}" style="width:70px"> <input type="number" min="0" max="1.5" step="0.05" data-w="cap_worst" value="${v('cap_worst', W.worst.factor)}" style="width:70px"></span></label>
      <p class="small muted">Demo-Werte: ${I.demo_units} Wohnungen offen, ${I.demo_per_job} Wohnungen je Auftrag, ${I.demo_cap} Einsätze je Woche (Partnerstamm).</p></div>
    <div><div class="wcase">${cs(W.best, 'Best Case')}${cs(W.worst, 'Worst Case')}</div>
      <p class="small muted" style="margin-top:10px">Einsätze nötig = Wohnungen ÷ Wohnungen je Einsatz × (1 + Nichtantreffen). Möglich = Einsätze je Woche × Kapazität × Wochen bis zur Frist.</p></div></div>`, tagH('ann'));
}
loaders.zwilling = loadZwilling;

/* ---------- Filme ---------- */
const FILMS = [
  {k: 'imagespot', t: 'Imagespot', d: 'Bis zu sieben Systeme je Vorgang, der digitale Zwilling, der selbst arbeitet, Cockpits, Agenten, Minol-KI und Kostenmodell.', len: '1:12'},
  {k: 'walkthrough', t: 'Walkthrough: ein Auftrag, jede Rolle', d: 'Funkumrüstung in Esslingen vom Angebot bis zur Rechnung, mit Ursachenanalyse bei der Disposition und dem digitalen Zwilling.', len: '2:03'},
  {k: 'sap', t: 'SAP-Übergang und Kosten', d: 'SAP steuern, Wissen herausziehen, Parallelbetrieb mit Rückweg und der Zehn-Jahres-Vergleich mit RISE.', len: '0:57'},
  {k: 'agents', t: 'KI-Agenten und Wissen', d: 'Acht Agenten mit klaren Rechten, drei Regeln und eigene Minol-Sprachmodelle mit Quellenangabe.', len: '0:47'}];
const FILM_LANGS = [['de', 'Deutsch'], ['en', 'English'], ['es', 'Español'], ['pl', 'Polski'], ['pt', 'Português']];
function filmTracks() {
  const want = window.I18N && I18N.lang === 'en' ? 'en' : 'de';
  document.querySelectorAll('#fi_list video').forEach(v => { for (const t of v.textTracks) t.mode = t.language === want ? 'showing' : 'disabled'; });
}
async function loadFilme() {
  $('#fi_list').innerHTML = FILMS.map(f => `<section class="card2 film"><video controls preload="metadata" playsinline poster="films/${f.k}.jpg" aria-label="${esc(f.t)}">
      <source src="films/${f.k}.mp4" type="video/mp4">${FILM_LANGS.map(([l, n]) => `<track kind="subtitles" src="films/${f.k}_${l}.vtt" srclang="${l}" label="${n}">`).join('')}</video>
    <div class="fmeta"><h2 class="h3">${esc(f.t)}</h2><span class="muted small">${f.len}</span></div><p class="small muted">${esc(f.d)}</p></section>`).join('');
  document.querySelectorAll('#fi_list video').forEach(v => v.addEventListener('loadedmetadata', filmTracks));
  filmTracks();
}
loaders.filme = loadFilme;
document.addEventListener('langchange', () => { if (current() === 'filme') filmTracks(); });
document.addEventListener('change', e => { const k = e.target.dataset && e.target.dataset.w; if (!k) return; ZW_Q[k] = e.target.value; loadWhatif(); });

/* ---------- Architektur ---------- */
let AR_V = 'layer', AR_SEL = 'stegarc';
const ARCH = {
  stegarc: {n: 'STEGARC Engine', x: 380, y: 200, w: 240, h: 70, c: '#6a45f0', task: 'Prozesse, Regeln und Belege von der Anfrage bis zur Rechnung', sor: 'führend für alle Prozesse, die im Ablöse-Cockpit auf STEGARC stehen', ifc: 'REST-API, Ereignisse, Router zu SAP und Dynamics', mon: 'STEGARC-Engine'},
  layer: {n: 'Experience Layer', x: 380, y: 60, w: 240, h: 60, c: '#6a45f0', task: 'Eine Oberfläche: Cockpits, Inbox, Teams, Outlook, Servicepartner-App', sor: 'keine eigenen Stammdaten, zeigt das führende System', ifc: 'Browser, Teams-App, PWA offline', mon: 'STEGARC App'},
  ai: {n: 'KI und Agenten', x: 700, y: 60, w: 220, h: 60, c: '#6a45f0', task: 'Minol-Wissensbasis, Assistent, acht Agenten mit Rechten', sor: 'keine, schlägt vor; Freigabe durch Menschen', ifc: 'optional lokales Modell (Ollama) oder API', mon: null},
  sap: {n: 'SAP S/4HANA', x: 60, y: 200, w: 220, h: 70, c: '#3a5f8f', task: 'Vertrieb, Service, Material, Finanzen; Z-Programme', sor: 'heute führend; im Zielbild nur noch FI', ifc: 'OData-APIs, BAPI, IDoc; Extraktion über CDS/ODP und SLT', mon: 'SAP S/4HANA'},
  crm: {n: 'Dynamics 365', x: 60, y: 60, w: 220, h: 60, c: '#0b6e6e', task: 'Vertrieb und Angebote heute', sor: 'heute führend für Anfrage und Angebot', ifc: 'Dataverse-API', mon: 'Dynamics 365'},
  zd: {n: 'Zendesk', x: 60, y: 340, w: 220, h: 50, c: '#b3661b', task: 'Kundenanliegen', sor: 'führend für Tickets', ifc: 'REST-API', mon: 'Zendesk'},
  sf: {n: 'Snowflake', x: 700, y: 340, w: 220, h: 60, c: '#29b5e8', task: 'Data Lake: Belege, Konfiguration, Ereignisse, Wissen aus SAP', sor: 'Auswertung, nicht operativ', ifc: 'Export und Views aus STEGARC, Extraktoren aus SAP', mon: 'Snowflake'},
  connect: {n: 'Minol Connect und direct', x: 380, y: 340, w: 240, h: 60, c: '#6b6b6b', task: 'Funk-Gateways, Kundenportal', sor: 'führend für Funkdaten und Portal-Zugänge', ifc: 'LoRaWAN-Cloud, Portal-API', mon: null},
};
const ARLINKS = [['layer', 'stegarc'], ['stegarc', 'sap'], ['stegarc', 'crm'], ['stegarc', 'zd'], ['stegarc', 'sf'], ['stegarc', 'connect'], ['ai', 'stegarc'], ['sap', 'sf']];
async function loadArch() {
  const [mon, t] = await Promise.all([api('/api/monitor'), api('/api/transition')]);
  const vis = {heute: ['sap', 'crm', 'zd', 'connect', 'sf'], layer: Object.keys(ARCH), ziel: Object.keys(ARCH)}[AR_V];
  const mid = (a, s) => [ARCH[a].x + ARCH[a].w / 2, ARCH[a].y + ARCH[a].h / 2];
  let g = ARLINKS.filter(([a, b]) => vis.includes(a) && vis.includes(b)).map(([a, b]) => { const [x1, y1] = mid(a), [x2, y2] = mid(b);
    const dim = AR_V === 'ziel' && (b === 'crm' || a === 'crm'); return `<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" stroke="${dim ? '#ccc' : '#9a9aa8'}" stroke-width="2" ${dim ? 'stroke-dasharray="5 5"' : ''}/>`; }).join('');
  if (AR_V === 'heute') g += `<text x="500" y="240" text-anchor="middle" font-size="15" fill="#6b6b6b">Heute: bis zu 7 Oberflächen, Übergaben per Hand und Z-Programm</text>`;
  g += vis.map(k => { const a = ARCH[k], gone = AR_V === 'ziel' && k === 'crm', sapZiel = AR_V === 'ziel' && k === 'sap';
    const st = a.mon ? (mon.infra.find(s => s.name.startsWith(a.mon)) || {}) : {};
    return `<g class="anode ${AR_SEL === k ? 'sel' : ''}" data-k="${k}" tabindex="0" role="button" aria-label="${esc(a.n)}"><rect x="${a.x}" y="${a.y}" width="${a.w}" height="${a.h}" rx="10" fill="${gone ? '#eee' : a.c}" ${AR_SEL === k ? 'stroke="#dd181e" stroke-width="4"' : ''}/>
      <text x="${a.x + 14}" y="${a.y + 26}" font-size="15" font-weight="700" fill="${gone ? '#999' : '#fff'}">${esc(a.n)}${gone ? ' (abgelöst)' : ''}</text>
      <text x="${a.x + 14}" y="${a.y + 46}" font-size="12" fill="${gone ? '#999' : 'rgba(255,255,255,.9)'}">${esc(sapZiel ? 'nur noch Finanzen (FI)' : st.status ? (st.status === 'ok' ? '● verfügbar' : '▲ ' + st.status) + (st.simulated ? ' · simuliert' : '') : '')}</text></g>`; }).join('');
  $('#ar_svg').innerHTML = g;
  const a = ARCH[AR_SEL], st = a.mon ? mon.infra.find(s => s.name.startsWith(a.mon)) : null;
  const procs = AR_SEL === 'stegarc' ? t.processes.filter(p => p.mode === 'stegarc').map(p => p.label) : AR_SEL === 'sap' ? t.processes.filter(p => p.mode !== 'stegarc' && p.legacy === 'SAP').map(p => p.label) : AR_SEL === 'crm' ? t.processes.filter(p => p.legacy === 'Dynamics 365' && p.mode !== 'stegarc').map(p => p.label) : [];
  $('#ar_info').innerHTML = `<h2 class="h3">${esc(a.n)}</h2><div class="facts"><span>Aufgabe</span><b>${esc(a.task)}</b><span>System of Record</span><b>${esc(a.sor)}</b><span>Schnittstellen</span><b>${esc(a.ifc)}</b>
    <span>Status</span><b>${st ? `${st.status === 'ok' ? 'verfügbar' : st.status} · ${st.latency_ms ?? '–'} ms${st.simulated ? ' · simuliert' : ''}` : 'nicht überwacht in der Demo'}</b>
    ${procs.length || ['stegarc', 'sap', 'crm'].includes(AR_SEL) ? `<span>Führt aktuell</span><b>${esc(procs.join(', ') || 'keinen Prozess')}</b>` : ''}</div><p class="small muted">Szenario: ${esc(t.phases[t.phase]?.label || 'individuell')}. Umschalten im Transformation Control Center.</p>`;
}
loaders.arch = loadArch;
$('#ar_svg').onclick = e => { const n = e.target.closest('.anode'); if (n) { AR_SEL = n.dataset.k; loadArch(); } };
$('#ar_svg').onkeydown = e => { const n = e.target.closest('.anode'); if (n && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); AR_SEL = n.dataset.k; loadArch(); } };
$('#ar_view').onclick = e => { const b = e.target.closest('button'); if (!b) return; AR_V = b.dataset.v; document.querySelectorAll('#ar_view button').forEach(x => x.setAttribute('aria-pressed', x === b)); loadArch(); };

/* ---------- Assistent (regelbasiert, kontextbezogen) ---------- */
$('#aiBtn').onclick = () => { $('#intel').hidden = !$('#intel').hidden; document.body.classList.toggle('intel-open', !$('#intel').hidden); if (!$('#intel').hidden) renderIntel(); };
function renderIntel(answer) {
  const R = ROLE_CFG[role], v = current();
  $('#intel').innerHTML = `<div class="ihd"><b>Minol-Assistent</b><button class="lnk" id="intelX" aria-label="Schließen">✕</button></div>
    <p class="small muted">Regelbasiert aus Daten und Wissensbasis dieser Demo; kein angebundenes Sprachmodell. Kontext: ${esc(R.name)} · ${esc((VIEW[v] || [v])[0])}${XS.ctx.order ? ' · ' + esc(XS.ctx.order) : ''}</p>
    <div class="iqs">${R.ask.map(q => `<button class="iq" data-q="${esc(q)}">${esc(q)}</button>`).join('')}</div>
    <form id="iform" class="row" style="margin:10px 0"><input id="iq" placeholder="Frage an das Minol-Wissen" style="flex:1;min-width:0"><button class="pri">Fragen</button></form>
    <div id="ians">${answer || ''}</div>`;
  $('#intelX').onclick = () => { $('#intel').hidden = true; document.body.classList.remove('intel-open'); };
  $('#iform').onsubmit = e => { e.preventDefault(); ask($('#iq').value); };
}
$('#intel').addEventListener('click', e => { const b = e.target.closest('.iq'); if (b) ask(b.dataset.q); });
const KIND = {info: 'Information', rec: 'Empfehlung', act: 'Vorgeschlagene Aktion', appr: 'Freigabepflichtig'};
const icard = (k, t, b, a) => `<div class="icard ${k}"><span class="ik">${KIND[k]}</span><b>${esc(t)}</b>${b ? `<p>${b}</p>` : ''}${a ? (a[0].startsWith('open:') ? `<button data-open="${esc(a[0].slice(5))}">${esc(a[1])}</button>` : `<a class="btn" href="${a[0]}">${esc(a[1])}</a>`) : ''}</div>`;
async function ask(q) {
  if (!q || !q.trim()) return;
  $('#ians').innerHTML = '<div class="small muted">Wird ausgewertet …</div>';
  const D = XS.data && XS.data.role === role ? XS.data : await loadData(); D.role = role;
  let h = '';
  if (/Potenzial|potential|RISE/i.test(q)) {
    h = icard('info', `STEGARC ${pct(D.tco.best.save)} bis ${pct(D.tco.worst.save)} unter RISE`, `Modell über 10 Jahre: ${mio(D.tco.best.st)} bis ${mio(D.tco.worst.st)} gegenüber ${mio(D.tco.best.rise)} bis ${mio(D.tco.worst.rise)}. Break-even ${D.tco.worst.be} bis ${D.tco.best.be}.`, ['#value', 'Business Value'])
      + icard('rec', `${D.t.z_total.length - D.t.z_retired.length} Z-Objekte sind noch nicht abgelöst`, 'Jedes abgelöste Z-Objekt muss beim Upgrade nicht mehr angepasst werden.', ['#uebergang', 'SAP-Übergang']);
  } else if (/fakturiert|not yet invoiced|invoiced/i.test(q)) {
    h = D.unbilled.length ? icard('info', `${D.unbilled.length} Aufträge erbracht, ohne Rechnung`, D.unbilled.map(o => `${esc(o.id)}: Schritt ${o.step}, ${esc(o.status)}`).join('<br>')) + D.unbilled.slice(0, 2).map(o => icard('act', `${o.id} zur Abrechnung bringen`, 'Abnahme abschließen, dann entsteht die Rechnung automatisch.', ['open:' + o.id, 'Vorgang öffnen'])).join('')
      : icard('info', 'Alles Erbrachte ist fakturiert', 'Kein Auftrag in Rückmeldung oder Abnahme ohne Rechnung.');
  } else if (/kritisch|Forderung|receivable|critical/i.test(q)) {
    h = D.openInv.length ? D.openInv.map(i => icard(i.dunning ? 'rec' : 'info', `${i.id}: ${eur(i.gross - i.paid)} offen`, `${esc(i.customer || '')}, fällig ${fdate(i.due)}${i.dunning ? ', Mahnstufe ' + i.dunning : ''}`, ['open:' + i.order_id, 'Auftrag'])).join('') : icard('info', 'Keine offenen Forderungen', '');
  } else if (/Termintreue|Engpass|hakt|bottleneck|stuck|schedule reliab/i.test(q)) {
    const risk = D.mon.process.alerts.filter(a => a.order);
    h = (risk.length ? risk.slice(0, 4).map(a => icard(a.severity === 'hoch' ? 'rec' : 'info', a.title, esc(a.text), ['open:' + a.order, 'Vorgang öffnen'])).join('') : icard('info', 'Kein Auftrag gefährdet', ''))
      + icard('info', 'Engpass in der Kette', META.steps.map(([n, t]) => [n, t, D.open.filter(o => o.step === n).length]).sort((a, b) => b[2] - a[2]).slice(0, 2).map(([n, t, c]) => `Schritt ${n} ${esc(t)}: ${c} Vorgänge`).join('<br>'), ['#board', 'Prozessboard']);
  } else if (/Angebote.*priorisieren|quotes.*prioriti/i.test(q)) {
    const L = D.cs.leads.filter(l => ['neu', 'Angebot'].includes(l.status));
    h = L.length ? L.map(l => icard(l.case_type === 'umruestung' ? 'rec' : 'info', `${l.id} ${l.customer}`, `${esc(META.cases[l.case_type]?.short || '')}${l.case_type === 'umruestung' ? ': Funkpflicht 31.12.2026, zuerst bearbeiten' : ''}`, l.status === 'neu' ? null : null)).join('') + icard('act', 'Angebot erstellen', 'Im Vertriebs-Cockpit mit einem Klick.', ['#cockpit', 'Zum Cockpit']) : icard('info', 'Keine offenen Anfragen', '');
  } else if (/qualifizierte|Partner.*verfügbar|qualified.*partner|partner.*available/i.test(q)) {
    const P = META.partners.slice().sort((a, b) => a.open_jobs / a.capacity_week - b.open_jobs / b.capacity_week);
    h = P.slice(0, 3).map((p, i) => icard(i ? 'info' : 'rec', `${p.name}: ${pct(p.open_jobs / p.capacity_week)} ausgelastet`, `Qualität ${pct(p.quality)} · ${p.rwm_cert ? 'mit' : 'ohne'} DIN-14676-Fachkraft · ${p.commercial ? 'Gewerbe' : 'nur Wohnen'} · Regionen ${esc(p.regions)}`)).join('');
  } else if (/Termine diese Woche|heute an|appointments.*week|on today/i.test(q)) {
    const ap = D.open.filter(o => o.appointment).sort((a, b) => a.appointment.localeCompare(b.appointment));
    h = ap.length ? ap.map(o => icard('info', `${fmt(o.appointment)} · ${o.id}`, `${esc(o.street)}, ${esc(o.city)} · ${esc(o.status)}`, ['open:' + o.id, 'Öffnen'])).join('') : icard('info', 'Keine Termine', '');
  } else if (/herausgelöst|Nächstes aus SAP|extracted from SAP|next.*SAP/i.test(q)) {
    h = D.t.processes.filter(p => !p.fixed && p.mode !== 'stegarc').map(p => { const st = D.sw.processes.find(x => x.process === p.process), s = transStatus(p, st, D.t.phase);
      return s === 4 && st.stage === 3 ? icard('appr', `${p.label}: bereit zum Umschalten`, 'Parallel gelaufen, keine Abweichung, Wissen kartiert. Umschalten ist freigabepflichtig.', ['#abloesung', 'Im Control Center umschalten'])
        : icard('info', `${p.label}: ${TSTAT[s]}`, esc(p.recon.open ? `${p.recon.open} offene Abweichungen` : st && st.stage < 3 ? `Wissen: ${st.stage_label}` : 'erst Parallelbetrieb starten')); }).join('');
  } else if (/SAP zu|Zugriffe|call SAP|calls/i.test(q)) {
    h = icard('info', `${D.t.sap_calls_per_order ?? '–'} Zugriffe auf Altsysteme je Auftrag`, `${D.t.sap_calls} von ${D.totalEv} protokollierten Schritten.`, ['#protokoll', 'Protokoll']);
  } else if (/Betrieb läuft|operations running/i.test(q)) {
    h = D.mon.infra.map(s => icard(s.status === 'ok' ? 'info' : 'rec', `${s.name}: ${s.status}`, `${esc(s.role)} · ${s.latency_ms ?? '–'} ms${s.simulated ? ' · simuliert' : ''}`)).join('');
  } else if (/Wissen fehlt|fehlt noch SAP|knowledge.*missing/i.test(q)) {
    h = D.sw.processes.filter(p => p.stage < 3).map(p => icard('info', p.label, `Stand: ${esc(p.stage_label)}`, ['#uebergang', 'Weiter extrahieren'])).join('') || icard('info', 'Alles kartiert', '');
  } else if (/Z-Objekte entfallen|Z objects.*(needed|drop)/i.test(q)) {
    h = icard('info', `${D.t.z_retired.length} von ${D.t.z_total.length} entfallen`, esc(D.t.z_retired.join(', ') || 'noch keines'), ['#zcode', 'Z-Code']);
  } else if (/Prüfung brauchen|need a check/i.test(q)) {
    const c = D.open.filter(o => o.step === 4); h = c.length ? c.map(o => icard('act', `${o.id}: Prüfung offen`, esc(o.status), ['open:' + o.id, 'Prüfen'])).join('') : icard('info', 'Keine Prüfung offen', '');
  } else if (/ausgewählten Kunden|Anliegen sind offen|selected customer|cases are open/i.test(q)) {
    const cid = XS.ctx.customer || XS.ctx.o?.customer_id;
    if (/Anliegen|cases are open/i.test(q) || !cid) { const tk = D.wl.filter(w => w.type === 'ticket'); h = tk.length ? tk.map(t => icard('act', t.title, esc(t.sub), ['#arbeitsplatz', 'Bearbeiten'])).join('') : icard('info', 'Keine Anliegen offen', ''); }
    else { const d = await api('/api/customers/' + cid); h = icard('info', d.customer.name, d.orders.map(o => `${esc(o.id)}: Schritt ${o.step}, ${esc(o.status)}`).join('<br>') || 'keine Aufträge', ['#kunde', 'Kunde 360']); }
  }
  if (!h) {
    const a = await api('/api/wissen?q=' + encodeURIComponent(q) + (window.I18N && I18N.lang === 'en' ? '&lang=en' : ''));
    h = icard('info', a.hits.length ? a.hits[0].title : 'Keine Antwort in der Wissensbasis', esc(a.text)) + (a.hits.length ? `<p class="small muted">Quellen: ${a.hits.map(x => esc(x.source)).join(' · ')}</p>` : '');
  }
  renderIntel(`<div class="small muted" style="margin-bottom:6px">${esc(q)}</div>${h}`);
}

/* ---------- Benachrichtigungen ---------- */
async function refreshBell() {
  try {
    const [mon, wl] = await Promise.all([api('/api/monitor'), api('/api/worklist?role=' + WL_ROLE[role])]);
    const items = mon.process.alerts.map(a => ({type: a.severity === 'hoch' ? 'Eskalation' : 'Warnung', prio: a.severity, t: a.title, b: a.text, obj: a.order, role: STEP_ROLE[XS.data?.orders.find(o => o.id === a.order)?.step] || 'Disposition'}))
      .concat(wl.filter(w => w.action_needed).map(w => ({type: w.type === 'recon' ? 'Freigabe' : 'Aufgabe', prio: w.prio === 'dringend' ? 'hoch' : 'mittel', t: w.title, b: w.sub, obj: w.type === 'order' ? w.id : null, wl: w.type + '|' + w.id, role: ROLE_CFG[role].name})))
      .concat(mon.infra.filter(s => s.status !== 'ok').map(s => ({type: 'Systemmeldung', prio: 'mittel', t: s.name, b: s.note, role: 'IT-Leitung'})));
    XS.notes = items;
    $('#bellN').textContent = items.length; $('#bellN').hidden = !items.length;
    const allOk = mon.infra.every(s => s.status === 'ok'); $('#sysdot').className = 'sysdot ' + (allOk ? 'ok' : 'warn'); $('#sysdot').title = allOk ? 'Alle Systeme verfügbar' : 'Systemhinweis';
    if (!$('#notif').hidden) renderNotif();
  } catch {}
}
function renderNotif() {
  const it = XS.notes || [];
  $('#notif').innerHTML = `<div class="ihd"><b>Benachrichtigungen</b><span class="small muted">${it.length} für ${esc(ROLE_CFG[role].name)}</span></div>` + (it.length ? it.map(n => `<div class="nitem"><span class="nt ${n.prio === 'hoch' ? 'hoch' : ''}">${esc(n.type)}</span><b>${esc(n.t)}</b><small>${esc(n.b)}</small>
    <small class="muted">${esc(fdate(META.today))} · ${esc(n.obj || 'System')} · zuständig: ${esc(n.role)}</small>${n.obj ? `<button class="lnk" data-open="${esc(n.obj)}">Öffnen →</button>` : n.wl ? `<button class="lnk" data-wl="${esc(n.wl)}">Bearbeiten →</button>` : ''}</div>`).join('') : '<div class="emptyc">Keine Benachrichtigungen.</div>');
}
$('#bellBtn').onclick = e => { e.stopPropagation(); $('#notif').hidden = !$('#notif').hidden; if (!$('#notif').hidden) renderNotif(); };
document.addEventListener('click', e => { if (!$('#notif').hidden && !e.target.closest('#notif') && !e.target.closest('#bellBtn')) $('#notif').hidden = true; });

/* ---------- Suche und Befehle (Strg/Cmd + K) ---------- */
let PAL = [], PIDX = 0;
async function buildPalette() {
  const [orders, cust, inv, cs] = await Promise.all([api('/api/orders'), api('/api/customers'), api('/api/invoices'), api('/api/cases')]);
  PAL = [].concat(
    Object.entries(VIEW).map(([k, [l]]) => ({g: 'Bereich', l, s: '', run: () => { location.hash = k; }})),
    Object.entries(ROLE_CFG).map(([k, r]) => ({g: 'Rolle', l: 'Ansicht als ' + r.name, s: r.focus, run: () => setRole(k)})),
    [{g: 'Aktion', l: 'Geführte Präsentation starten', run: startTour}, {g: 'Aktion', l: 'Beispieltag neu laden', run: async () => { await api('/api/admin/demoday', {}); await refreshMeta(); location.hash = 'cockpit'; loaders.cockpit(); }},
      {g: 'Aktion', l: (XS.bv ? 'Mehrwert ausblenden' : 'Mehrwert einblenden'), run: toggleBV}, {g: 'Aktion', l: XS.mode === 'work' ? 'Zu „Entdecken“ wechseln' : 'Zu „Arbeiten“ wechseln', run: () => setMode(XS.mode === 'work' ? 'explore' : 'work')},
      {g: 'Aktion', l: 'Minol-Assistent öffnen', run: () => { $('#intel').hidden = false; document.body.classList.add('intel-open'); renderIntel(); }}],
    orders.map(o => ({g: 'Auftrag', l: `${o.id} ${o.street}, ${o.city}`, s: `${o.customer} · Schritt ${o.step}: ${o.status}`, run: () => { setCtx(o.id); open(o.id); }})),
    cust.map(c => ({g: 'Kunde', l: c.name, s: `${c.id} · ${c.orders} Aufträge`, run: () => { XS.ctx.customer = c.id; location.hash = 'kunde'; loaders.kunde(); }})),
    inv.map(i => ({g: 'Rechnung', l: `${i.id} ${i.customer || ''}`, s: `${eur(i.gross)} · ${i.status}`, run: () => { setCtx(i.order_id); open(i.order_id); }})),
    cs.leads.map(l => ({g: 'Anfrage', l: `${l.id} ${l.customer}`, s: `${META.cases[l.case_type]?.short || ''} · ${l.status}`, run: () => { location.hash = 'cases'; }})),
    META.partners.map(p => ({g: 'Servicepartner', l: p.name, s: `Qualität ${pct(p.quality)}`, run: () => { location.hash = 'stamm'; }})));
}
function renderPalette() {
  const q = $('#pq').value.trim().toLowerCase();
  const hits = PAL.filter(p => !q || (p.g + ' ' + p.l + ' ' + (p.s || '')).toLowerCase().includes(q)).slice(0, 40);
  PIDX = Math.min(PIDX, Math.max(0, hits.length - 1));
  $('#plist').innerHTML = hits.map((p, i) => `<div class="pit ${i === PIDX ? 'on' : ''}" role="option" aria-selected="${i === PIDX}" data-i="${i}"><span class="pg">${esc(p.g)}</span><span><b>${esc(p.l)}</b>${p.s ? `<small>${esc(p.s)}</small>` : ''}</span></div>`).join('') || '<div class="emptyc">Nichts gefunden.</div>';
  $('#plist').hits = hits;
}
async function openPalette() { $('#palette').hidden = false; $('#pq').value = ''; PIDX = 0; $('#pq').focus(); await buildPalette(); renderPalette(); }
function closePalette() { $('#palette').hidden = true; }
const runPal = i => { const h = $('#plist').hits?.[i]; if (h) { closePalette(); h.run(); } };
$('#gq').onclick = openPalette;
$('#pq').oninput = () => { PIDX = 0; renderPalette(); };
$('#pq').onkeydown = e => { const n = ($('#plist').hits || []).length;
  if (e.key === 'ArrowDown') { PIDX = Math.min(n - 1, PIDX + 1); renderPalette(); e.preventDefault(); } else if (e.key === 'ArrowUp') { PIDX = Math.max(0, PIDX - 1); renderPalette(); e.preventDefault(); }
  else if (e.key === 'Enter') { e.preventDefault(); runPal(PIDX); } };
$('#plist').onclick = e => { const it = e.target.closest('.pit'); if (it) runPal(+it.dataset.i); };
$('#palette').onclick = e => { if (e.target.id === 'palette') closePalette(); };
document.addEventListener('keydown', e => {
  if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') { e.preventDefault(); $('#palette').hidden ? openPalette() : closePalette(); }
  else if (e.key === 'Escape') { if (!$('#palette').hidden) closePalette(); else if (!$('#notif').hidden) $('#notif').hidden = true; else if (!$('#intel').hidden) { $('#intel').hidden = true; document.body.classList.remove('intel-open'); } }
});
if (/Mac|iPhone|iPad/.test(navigator.platform)) $('#kbdhint').textContent = '⌘ K';

/* ---------- Mehrwert einblenden: konkrete Hinweise je Bereich ---------- */
const BV = {
  cockpit: ['Ein Cockpit statt Berichten aus mehreren Systemen', 'Kennzahlen entstehen aus denselben Vorgängen, die bearbeitet werden; kein Export, kein Abgleich per Tabelle.'],
  arbeitsplatz: ['Ein Vorgang, alle Systeme', 'Heute bis zu 7 Oberflächen je Vorgang (Erstgespräch). Hier stehen Auftrag, SAP-Belege, Ticket und Partner in einer Ansicht; jede Zeile zeigt, welches System führt.'],
  board: ['Status ohne Rückfrage', 'Jeder Auftrag steht im Schritt, den die Engine kennt. Die Rückfrage „Wo steht der Auftrag?“ beim Innendienst entfällt.'],
  finanzen: ['Rechnung ohne Nacharbeit', 'Rechnung und XRechnung entstehen aus Abnahme, Mehrmenge und Folgetermin. Die Partner-Gutschrift wird mitgebucht; ab 2027 ist die E-Rechnung Pflicht.'],
  kunde: ['Antwort im ersten Kontakt', 'Aufträge, Rechnungen, Anliegen, Geräte und Verlauf eines Kunden auf einer Seite statt in SAP, Zendesk und Portal.'],
  abloesung: ['Ablösen ohne Big Bang', 'Jeder Prozess wechselt einzeln, erst nach Parallelbetrieb ohne Abweichung, mit Rückweg bis zum Umschalten.'],
  uebergang: ['Wissen bleibt im Unternehmen', 'Regeln aus Konfiguration und Z-Programmen werden gelesen und übernommen, statt beim Upgrade angepasst oder vergessen zu werden.'],
  ki: ['Agenten bereiten vor, Menschen entscheiden', 'Lesen und Vorschlagen ist die Regel, Buchen nur nach freigegebener Regel, Zahlen nie. Jede Aktion steht im Protokoll.'],
  monitor: ['Ein Blick auf Systeme und Prozesse', 'Ausfälle, hängende Aufträge und Fristen werden gemeldet, bevor ein Kunde anruft.'],
  value: ['Kosten transparent', 'Jede Zahl zeigt, ob sie simuliert, berechnet oder angenommen ist. Annahmen sind unter „TCO 10 Jahre“ veränderbar.'],
  arch: ['Weniger Systeme im Alltag', 'Dynamics für den Vertrieb entfällt im Zielbild, SAP bleibt für die Finanzen. Alles andere führt eine Engine.'],
  cases: ['Vom Angebot bis zum Geld in einem Fluss', 'Angebot per Link, Annahme erzeugt Auftrag, Prüfungen laufen sofort; keine Doppelerfassung in CRM und SAP.'],
};
function bvBlock(v) { const b = BV[v]; return b ? `<div class="bvhint"><b>Mehrwert: ${esc(b[0])}</b><span>${esc(b[1])}</span></div>` : ''; }
function bvInject(v) {
  const s = $('#v-' + v); if (!s || !BV[v] || v === 'cockpit' || v === 'kunde') return;
  if (!s.querySelector(':scope > .bvhint')) s.insertAdjacentHTML('afterbegin', bvBlock(v));
}
function toggleBV() { XS.bv = !XS.bv; keep('minol_bv', XS.bv ? '1' : '0'); document.body.classList.toggle('bv', XS.bv); $('#bvBtn').setAttribute('aria-pressed', XS.bv); }
$('#bvBtn').onclick = toggleBV;
document.body.classList.toggle('bv', XS.bv); $('#bvBtn').setAttribute('aria-pressed', XS.bv);
addEventListener('hashchange', () => { bvInject(current()); renderNav(); $('#crumb').textContent = (VIEW[current()] || [current()])[0]; if (!$('#intel').hidden) renderIntel(); });

/* ---------- Geführte Präsentation: ein Vorgang, zehn Rollen ---------- */
const TOUR = [
  {r: 'vertrieb', v: 'cockpit', t: 'Vertrieb: von der Anfrage zum Auftrag', b: 'Die Hausverwaltung hat die Funkumrüstung angefragt und das Angebot per Link angenommen: daraus wurde der Auftrag oben in der Leiste. Im Vertriebs-Cockpit stehen die nächsten Anfragen, Funkpflicht-Fälle zuerst.'},
  {r: 'backoffice', v: 'arbeitsplatz', o: true, t: 'Innendienst: Prüfungen', b: 'Derselbe Vorgang im Arbeitsplatz: Bonität, Objektdaten, Funkabdeckung und Material, mit den SAP-Belegen daneben.'},
  {r: 'dispo', v: 'cockpit', t: 'Disposition: Partner und Termin', b: 'Ausnahmen erklären, was passiert ist, warum es zählt, welche Alternative es gibt und was jetzt zu tun ist.'},
  {r: 'partner', v: 'cockpit', t: 'Servicepartner: vor Ort', b: 'Der Servicepartner sieht nur seine Einsätze und arbeitet in der App, auch offline. Ein Mieter war nicht da: Folgetermin.'},
  {r: 'service', v: 'kunde', c: true, t: 'Kundenservice: Kunde 360', b: 'Die Verwaltung ruft an. Aufträge, Termine, Rechnungen und Verlauf stehen auf einer Seite.'},
  {r: 'cfo', v: 'cockpit', t: 'Finanzen: was es kostet und bringt', b: 'Offene Posten bis zum Auftrag, erbrachte Leistung ohne Rechnung und die Kosten über zehn Jahre.'},
  {r: 'coo', v: 'cockpit', t: 'Betrieb: die Kette', b: 'Wo die Vorgänge stehen und wo es staut. Ein Klick auf einen Schritt zeigt die betroffenen Aufträge.'},
  {r: 'ceo', v: 'cockpit', t: 'Geschäftsführung: Lage und Entscheidungen', b: 'Lagebild aus den aktuellen Daten, Entscheidungsbedarf und der Business Value, getrennt nach nachgewiesen, erwartet und angenommen.'},
  {r: 'ceo', v: 'zwilling', t: 'Der digitale Zwilling, der selbst arbeitet', b: 'Prozesse, Rollen, Systeme und Agenten in einem Bild, Process Mining nach Objekten, Ursachen am Engpass und die Rechnung zur Funkpflicht. Alles aus denselben Vorgängen, die STEGARC abwickelt.'},
  {r: 'cio', v: 'arch', t: 'IT: beteiligte Systeme', b: 'Welche Systeme den Vorgang tragen, wer führt und wie sich das im Zielbild ändert.'},
  {r: 'tm', v: 'cockpit', t: 'Transformation: der Weg', b: 'Status je Prozess von Legacy bis Abgeschaltet, mit Abhängigkeiten und nächstem Schritt.'},
];
async function startTour() {
  if (XS.mode !== 'work') { XS.mode = 'work'; keep('minol_mode', 'work'); }
  let orders = await api('/api/orders');
  if (!orders.length) { await api('/api/admin/demoday', {}); await refreshMeta(); orders = await api('/api/orders'); }
  const o = orders.find(x => x.case_type === 'umruestung') || orders[0];
  XS.tour = {i: 0, order: o.id, paused: false};
  await setCtx(o.id);
  tourGo(0);
}
async function tourGo(i) {
  const T = XS.tour; if (!T) return; T.i = Math.max(0, Math.min(TOUR.length - 1, i)); const s = TOUR[T.i];
  setRole(s.r);
  if (s.o) sel = {type: 'order', id: T.order};
  if (s.c) XS.ctx.customer = XS.ctx.o?.customer_id;
  if (current() === s.v) loaders[s.v](); else location.hash = s.v;
  T.paused = false; renderTour();
}
function renderTour() {
  const T = XS.tour;
  if (!T) { $('#tour').hidden = true; document.body.classList.remove('touring'); return; }
  if (T.paused) { $('#tour').innerHTML = `<button class="pri" data-t="resume">Präsentation fortsetzen (${T.i + 1}/${TOUR.length})</button>`; $('#tour').className = 'tour mini'; $('#tour').hidden = false; return; }
  const s = TOUR[T.i];
  $('#tour').className = 'tour';
  $('#tour').innerHTML = `<div class="tprog"><i style="width:${(T.i + 1) / TOUR.length * 100}%"></i></div><div class="tbody"><span class="small muted">Geführt · ${T.i + 1} von ${TOUR.length} · Vorgang ${esc(T.order)}</span><b>${esc(s.t)}</b><p>${esc(s.b)}</p></div>
    <div class="tbtn"><button data-t="prev" ${T.i ? '' : 'disabled'}>Zurück</button><button class="pri" data-t="next">${T.i === TOUR.length - 1 ? 'Abschließen' : 'Weiter'}</button><button data-t="pause">Frei erkunden</button><button data-t="reset" title="Beispieltag neu laden und von vorn">Neu starten</button><button class="lnk" data-t="end">Beenden</button></div>`;
  $('#tour').hidden = false;
  document.body.classList.add('touring');
}
$('#tour').onclick = async e => { const b = e.target.closest('[data-t]'); if (!b) return; const T = XS.tour;
  ({prev: () => tourGo(T.i - 1), next: () => T.i === TOUR.length - 1 ? (XS.tour = null, renderTour()) : tourGo(T.i + 1), pause: () => { T.paused = true; renderTour(); },
    resume: () => tourGo(T.i), end: () => { XS.tour = null; renderTour(); }, reset: async () => { await api('/api/admin/demoday', {}); await refreshMeta(); startTour(); }})[b.dataset.t](); };

/* ---------- Start ---------- */
renderNav(); roleBadge();
(async () => { try { await STEGARC.ready; await loadScenario(); refreshBell(); } catch {} })();
