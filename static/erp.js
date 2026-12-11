/* STEGARC ERP: Abrechnungskette (Messdaten, Verbrauchsinformation, Heiz- und Warmwasserkostenabrechnung),
   Lager und Einkauf, Hauptbuch. Baut auf app.js und experience.js auf (api, views, loaders, VIEW, GROUPS, ROLE_CFG). */
{
const main = document.querySelector('main');
main.insertAdjacentHTML('beforeend', `
<section id="v-abrechnung" hidden>
 <div class="lead2"><h2>Messdaten, Verbrauchsinformation und Heizkostenabrechnung</h2>
  <p class="muted">Die Abrechnungskette: Funkwerte oder Ablesung prüfen, Ersatzwerte bilden, Kosten der Verwaltung übernehmen, nach Heizkostenverordnung und CO2-Kostenaufteilungsgesetz verteilen und freigeben. Die Freigabe erzeugt die Rechnung für den Abrechnungsdienst.</p></div>
 <div class="erp-modes" id="ab_modes"></div>
 <div class="kpis" id="ab_kpis"></div>
 <div class="erp-props" id="ab_props"></div>
 <p class="msg" id="ab_msg" aria-live="polite"></p>
 <div id="ab_detail"></div>
</section>
<section id="v-einkauf" hidden>
 <div class="lead2"><h2>Lager und Einkauf</h2>
  <p class="muted">Bestellvorschläge entstehen, wenn ein Lager unter den Meldebestand fällt. Der Wareneingang erhöht den Bestand und bucht Ware an Verbindlichkeit im führenden Finanzsystem.</p></div>
 <div class="erp-modes" id="ek_modes"></div>
 <div class="kpis" id="ek_kpis"></div>
 <p class="msg" id="ek_msg" aria-live="polite"></p>
 <div class="split2"><div><div class="chd"><h3>Bestand je Lager</h3><button id="ek_all">Alle Vorschläge bestellen</button></div><div class="scroll"><table id="ek_stock"></table></div></div>
  <div><h3 style="margin-bottom:10px">Bestellungen</h3><div id="ek_orders"></div></div></div>
</section>
<section id="v-hauptbuch" hidden>
 <div class="lead2"><h2>Hauptbuch</h2>
  <p class="muted">Solange SAP FI führt, gehen alle Belege an SAP. Im Parallelbetrieb bucht das STEGARC-Hauptbuch mit und jeder Beleg wird abgestimmt. In der Vollablösung führt STEGARC, offene Posten werden beim Umstieg als Saldenvortrag übernommen.</p></div>
 <div id="hb_banner"></div>
 <div class="kpis" id="hb_kpis"></div>
 <h3 style="margin-bottom:8px">Summen- und Saldenliste</h3><div class="scroll"><table id="hb_tb"></table></div>
 <h3 style="margin:22px 0 8px">Journal</h3><div class="scroll"><table id="hb_j"></table></div>
 <p class="small muted">Kontenrahmen als Auszug aus SKR04. Die Kontenfindung ist bewusst schmal und mit Minols Kontenplan abzugleichen.</p>
</section>`);

const css = document.createElement('style');
css.textContent = `
.erp-modes{display:flex;flex-wrap:wrap;gap:8px 18px;align-items:center;margin:-4px 0 14px;font-size:14px}
.erp-modes span{display:inline-flex;align-items:center;gap:6px}
.erp-m{display:inline-block;font-size:12px;font-weight:700;color:#fff;border-radius:3px;padding:1px 7px}
.erp-m.sap{background:#3a5f8f}.erp-m.parallel{background:repeating-linear-gradient(135deg,#3a5f8f 0 8px,#6a45f0 8px 16px)}.erp-m.stegarc{background:#6a45f0}
.erp-props{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:12px;margin-bottom:8px}
.erp-props button{display:block;text-align:left;color:var(--ink);background:var(--card);border:1px solid var(--bd);border-radius:var(--rad);box-shadow:var(--shadow);padding:12px 14px;min-height:0;font-weight:400}
.erp-props button[aria-pressed=true]{border-color:var(--stg);box-shadow:0 0 0 2px var(--stg)}
.erp-props b{display:block;font-size:16px}.erp-props small{display:block;color:var(--soft);font-size:13px;margin-top:2px}
.erp-props .st{margin-top:8px;display:flex;gap:6px;flex-wrap:wrap}
.erp-tag{display:inline-block;font-size:12px;font-weight:700;border-radius:10px;padding:1px 8px;background:#f4f5f8;color:var(--soft)}
.erp-tag.ok{background:var(--goodsoft);color:#176b46}.erp-tag.bad{background:var(--magsoft);color:var(--dark)}.erp-tag.stg{background:var(--stgsoft);color:var(--stg)}
.erp-steps{display:grid;gap:16px}
.erp-step h3{display:flex;align-items:center;gap:10px;font-size:18px;margin-bottom:8px}
.erp-step h3 i{font-style:normal;width:28px;height:28px;border-radius:50%;display:grid;place-items:center;background:var(--stg);color:#fff;font-size:14px;flex:none}
.erp-step h3 i.done{background:var(--good)}
.erp-form{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px 14px;margin:6px 0 12px}
.erp-figs{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:10px;margin:4px 0 14px}
.erp-figs div{border-top:3px solid var(--stg);padding:8px 2px 0}.erp-figs b{display:block;font-size:22px;line-height:1.15}.erp-figs span{font-size:13px;color:var(--soft)}
.erp-figs .hot{border-color:var(--mag)}.erp-figs .hot b{color:var(--mag)}
.co2{margin:8px 0 16px}
.co2 .lad{display:grid;grid-template-columns:repeat(10,minmax(0,1fr));gap:3px}
.co2 .lad div{border-radius:4px;padding:6px 2px;text-align:center;font-size:12px;background:#eef0f4;color:var(--soft);line-height:1.2}
.co2 .lad div b{display:block;font-size:13px;color:var(--ink)}
.co2 .lad div.on{background:var(--stg);color:#fff}.co2 .lad div.on b{color:#fff}
.uvibars{display:grid;grid-auto-flow:column;grid-auto-columns:minmax(0,1fr);gap:6px;align-items:end;height:130px;margin:8px 0 4px}
.uvibars div{display:flex;gap:2px;align-items:end;height:100%}.uvibars i{display:block;flex:1;border-radius:3px 3px 0 0;background:var(--stg)}.uvibars i.ly{background:#c9cbd6}
.uvilab{display:grid;grid-auto-flow:column;grid-auto-columns:minmax(0,1fr);gap:6px;font-size:11px;color:var(--soft);text-align:center}
.erp-bar{height:10px;background:#eef0f4;border-radius:6px;overflow:hidden;min-width:60px}.erp-bar i{display:block;height:100%;background:var(--good)}.erp-bar i.low{background:var(--mag)}
td.n,th.n{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
tr.tot td{font-weight:700;border-top:2px solid var(--ink)}
.ev2{font-size:13px;padding:6px 0;border-top:1px solid var(--bd)}.ev2:first-child{border-top:0}
#v-abrechnung table,#v-einkauf table,#v-hauptbuch table{overflow-wrap:normal;word-break:normal}
@media(max-width:760px){#v-abrechnung .scroll table,#v-einkauf table,#v-hauptbuch table{min-width:620px}#v-abrechnung .uvibars+div+div+.scroll table{min-width:420px}}
`;
document.head.appendChild(css);

Object.assign(ICONS, {meter: '<circle cx="12" cy="13" r="8"/><path d="M12 13l4-4M7.5 6.5l1 1.5M16.5 6.5l-1 1.5"/>',
  cart: '<path d="M3 4h2l2.5 11h10L20 8H6.5"/><circle cx="9" cy="19" r="1.5"/><circle cx="17" cy="19" r="1.5"/>',
  book: '<path d="M5 4.5A2.5 2.5 0 0 1 7.5 2H20v17H7.5A2.5 2.5 0 0 0 5 21.5z"/><path d="M5 19.5V4.5M10 7h6M10 11h6"/>'});
views.push('abrechnung', 'einkauf', 'hauptbuch');
Object.assign(VIEW, {abrechnung: ['Messdaten und Abrechnung', 'meter'], einkauf: ['Lager und Einkauf', 'cart'], hauptbuch: ['Hauptbuch', 'book']});
{ const g = GROUPS.find(x => x[0] === 'Geschäftsbetrieb'); const i = g[1].indexOf('finanzen'); g[1].splice(i + 1, 0, 'abrechnung', 'hauptbuch', 'einkauf'); }
ROLE_CFG.cfo.nav.push('abrechnung', 'hauptbuch'); ROLE_CFG.coo.nav.push('einkauf'); ROLE_CFG.backoffice.nav.push('abrechnung');
ROLE_CFG.service.nav.push('abrechnung'); EXPLORE.splice(EXPLORE.indexOf('cases') + 1, 0, 'abrechnung');

const n0 = v => (+v || 0).toLocaleString('de-DE', {maximumFractionDigits: 0});
const n1 = v => v == null ? '–' : (+v).toLocaleString('de-DE', {minimumFractionDigits: 1, maximumFractionDigits: 1});
const e2 = v => v == null ? '–' : eur(v);
const pct = v => Math.round(v * 100) + ' %';
const MODE = {sap: 'Altsystem führt', parallel: 'Parallelbetrieb', stegarc: 'STEGARC führt'};
const modeTag = (label, m, legacy) => `<span>${esc(label)} <i class="erp-m ${esc(m)}">${esc(m === 'stegarc' ? 'STEGARC' : m === 'parallel' ? legacy + ' + STEGARC' : legacy)}</i></span>`;
const MON = ['Jan', 'Feb', 'Mär', 'Apr', 'Mai', 'Jun', 'Jul', 'Aug', 'Sep', 'Okt', 'Nov', 'Dez'];
const per = p => p && p.length > 4 ? `${MON[+p.slice(5) - 1]} ${p.slice(0, 4)}` : p;
const STATUS = {offen: ['offen', ''], berechnet: ['berechnet', 'stg'], freigegeben: ['freigegeben', 'ok']};

/* ---------------- Abrechnung ---------------- */
const AB = {ov: null, sel: 'O-1004', d: null};
function abMsg(t, ok) { const m = $('#ab_msg'); m.className = 'msg ' + (ok ? 'ok' : 'err'); m.textContent = t; }
async function loadAbr() {
  AB.ov = await api('/api/abrechnung');
  if (!AB.ov.properties.some(p => p.id === AB.sel)) AB.sel = AB.ov.properties[0].id;
  AB.d = await api('/api/abrechnung/' + AB.sel);
  renderAbr();
}
function renderAbr() {
  const o = AB.ov, P = o.properties, M = o.modes;
  $('#ab_modes').innerHTML = modeTag('Messdaten', M.messdaten, o.legacy.messdaten) + modeTag('Verbrauchsinformation', M.uvi, o.legacy.uvi)
    + modeTag('Abrechnung', M.abrechnung, o.legacy.abrechnung) + `<span class="small muted">Szenario oben rechts umschalten</span>`;
  const funk = P.filter(p => p.funk);
  $('#ab_kpis').innerHTML = [[P.length, 'Objekte mit Abrechnung ' + o.year], [P.reduce((a, p) => a + p.units, 0), 'Nutzeinheiten'],
    [P.reduce((a, p) => a + p.issues, 0), 'offene Prüfbefunde'], [`${P.filter(p => p.status === 'freigegeben').length} / ${P.length}`, 'Abrechnungen freigegeben'],
    [`${funk.filter(p => p.uvi_sent).length} / ${P.length}`, 'Objekte mit Verbrauchsinfo']].map(([v, l]) => `<div><b>${esc(v)}</b><span>${esc(l)}</span></div>`).join('');
  $('#ab_props').innerHTML = P.map(p => `<button data-sel="${esc(p.id)}" aria-pressed="${p.id === AB.sel}"><b>${esc(p.street)}, ${esc(p.city)}</b>
    <small>${esc(p.customer)} · ${p.units} Nutzeinheiten · ${esc(p.fuel)}</small>
    <div class="st"><span class="erp-tag ${STATUS[p.status][1]}">${esc(STATUS[p.status][0])}</span>${p.issues ? `<span class="erp-tag bad">${p.issues} Befund</span>` : ''}
    <span class="erp-tag ${p.funk ? 'stg' : ''}">${p.funk ? 'Funk' : 'Ablesung vor Ort'}</span></div></button>`).join('');
  renderAbrDetail();
}
function renderAbrDetail() {
  const d = AB.d, p = d.property, s = d.settlement, c = d.check, r = s.result, k = s.costs, rel = s.status === 'freigegeben';
  const fix = c.issues.filter(i => i.kind !== 'ausreisser').length;
  const meas = `<section class="card2 erp-step"><h3><i class="${c.ok ? 'done' : ''}">1</i>Messdaten ${AB.ov.year} prüfen</h3>
    ${c.ok ? `<p class="small" style="margin:0 0 8px">Alle Werte plausibel${c.estimated_share ? `, ${pct(c.estimated_share)} der Fläche mit Ersatzwert` : ''}.</p>`
      : `<p class="small" style="margin:0 0 8px">${c.issues.map(i => esc(i.text)).join('<br>')}</p>`}
    ${fix && !rel ? '<div class="row" style="margin-bottom:10px"><button class="pri" data-a="est">Ersatzwerte bilden</button><span class="small muted">Funklücken nach Heizgradtagen, fehlende Ablesung nach § 9a HeizkostenV (Vergleichswert je m²)</span></div>' : ''}
    <div class="scroll"><table><tr><th>Einheit</th><th>Nutzung</th><th class="n">m²</th><th class="n">HKV-Einheiten</th><th class="n">Warmwasser m³</th><th>Quelle</th><th>Befund</th></tr>
    ${c.rows.map(x => `<tr><td><b>${esc(x.unit)}</b></td><td>${esc(x.usage)}</td><td class="n">${n0(x.area)}</td><td class="n">${n1(x.hkv)}</td><td class="n">${n1(x.ww)}</td>
      <td class="small">${esc(x.source)}</td><td>${x.issue ? `<span class="erp-tag bad">${esc(x.issue)}</span>${c.issues.some(i => i.unit === x.unit && i.kind === 'ausreisser') && !rel ? ` <button data-acc="${esc(x.unit)}">Plausibel</button>` : ''}` : (x.estimated ? '<span class="erp-tag">Ersatzwert</span>' : '<span class="erp-tag ok">ok</span>')}</td></tr>`).join('')}</table></div>
    ${c.estimated_share > 0.25 ? '<p class="small"><b>Mehr als 25 % der Fläche geschätzt:</b> Verteilung nur nach Fläche (§ 9a Abs. 2 HeizkostenV).</p>' : ''}</section>`;
  const f = (id, l, v, step = '0.01') => `<label>${esc(l)}<input id="${id}" type="number" inputmode="decimal" step="${step}" value="${esc(v)}" ${rel ? 'disabled' : ''}></label>`;
  const cost = `<section class="card2 erp-step"><h3><i class="${r ? 'done' : ''}">2</i>Kosten ${AB.ov.year} der Verwaltung</h3>
    <div class="erp-form">${f('k_kwh', 'Energie kWh (' + k.fuel + ')', k.kwh, '100')}${f('k_fuel', 'Brennstoffkosten €', k.fuel_cost)}${f('k_power', 'Betriebsstrom €', k.power)}
     ${f('k_maint', 'Wartung und Reinigung €', k.maintenance)}${f('k_meter', 'Messdienst und Gerätemiete €', k.metering)}${f('k_co2', 'CO2-Preis €/t', k.co2_price, '1')}
     <label>Verbrauchsanteil<select id="k_va" ${rel ? 'disabled' : ''}>${[0.5, 0.6, 0.7].map(v => `<option value="${v}" ${Math.abs(v - k.share_consumption) < 0.001 ? 'selected' : ''}>${pct(v)} Verbrauch, ${pct(1 - v)} Fläche</option>`).join('')}</select></label></div>
    <div class="row">${rel ? '' : '<button data-a="costs">Kosten speichern</button><button class="pri" data-a="calc">Abrechnung berechnen</button>'}
     <span class="small muted">Beispielwerte. Gesamtkosten ${eur(k.fuel_cost + k.power + k.maintenance + k.metering)}</span></div></section>`;
  let res = '';
  if (r) {
    const st = r.co2;
    res = `<section class="card2 erp-step"><h3><i class="${rel ? 'done' : ''}">3</i>Ergebnis und Freigabe</h3>
     <div class="erp-figs"><div><b>${eur(r.total)}</b><span>Kosten Heizung und Warmwasser</span></div>
      <div><b>${pct(r.ww_share)}</b><span>Warmwasseranteil (${n0(r.q_ww_kwh)} kWh, § 9 Abs. 2)</span></div>
      <div class="hot"><b>${eur(st.landlord_eur)}</b><span>CO2-Anteil Vermieter, Stufe ${st.stufe} (${pct(st.landlord_share)})</span></div>
      <div><b>${eur(r.due)}</b><span>Nachzahlungen der Nutzer</span></div><div><b>${eur(r.refund)}</b><span>Guthaben der Nutzer</span></div></div>
     <div class="co2"><div class="small" style="margin-bottom:6px"><b>${n1(st.spec)} kg CO2 je m² und Jahr</b> · ${n0(st.kg)} kg aus ${esc(k.fuel)} · CO2-Kosten ${eur(st.cost)}, davon Nutzer ${eur(st.tenant_eur)}</div>
      <div class="lad">${AB.ov.stufen.map(([lim, sh], i) => { const lo = i ? AB.ov.stufen[i - 1][0] : 0; return `<div class="${i + 1 === st.stufe ? 'on' : ''}"><b>${pct(sh)}</b>${lim == null ? '≥ ' + lo : lo + '–' + lim}</div>`; }).join('')}</div>
      <div class="small muted" style="margin-top:4px">Stufenmodell CO2KostAufG für Wohngebäude: Anteil Vermieter je Stufe, kg CO2 je m² Wohnfläche und Jahr${p.kind && p.kind.includes('Gewerbe') ? '. Gemischte Nutzung hier vereinfacht nach dem Wohngebäude-Modell' : ''}</div></div>
     <div class="scroll"><table><tr><th>Einheit</th><th class="n">m²</th><th class="n">Heizung Grund</th><th class="n">Heizung Verbrauch</th><th class="n">Warmwasser Grund</th><th class="n">Warmwasser Verbrauch</th><th class="n">CO2-Entlastung</th><th class="n">Kosten</th><th class="n">Vorauszahlung</th><th class="n">Saldo</th></tr>
      ${r.rows.map(x => `<tr><td><b>${esc(x.unit)}</b>${x.estimated ? ' <span class="erp-tag">Ersatzwert</span>' : ''}</td><td class="n">${n0(x.area)}</td><td class="n">${eur(x.heat_base)}</td><td class="n">${eur(x.heat_use)}</td>
        <td class="n">${eur(x.ww_base)}</td><td class="n">${eur(x.ww_use)}</td><td class="n">−${eur(x.co2_relief)}</td><td class="n"><b>${eur(x.total)}</b></td><td class="n">${eur(x.prepay)}</td>
        <td class="n" style="color:${x.balance > 0 ? 'var(--mag)' : 'var(--good)'}"><b>${x.balance > 0 ? 'Nachzahlung ' : 'Guthaben '}${eur(Math.abs(x.balance))}</b></td></tr>`).join('')}
      <tr class="tot"><td>Summe</td><td class="n">${n0(r.rows.reduce((a, x) => a + x.area, 0))}</td><td colspan="5"></td><td class="n">${eur(r.tenants_total)}</td><td class="n">${eur(r.rows.reduce((a, x) => a + x.prepay, 0))}</td><td></td></tr></table></div>
     <p class="small muted">Verteilt: ${pct(1 - r.share_consumption)} nach Fläche, ${pct(r.share_consumption)} nach Verbrauch${r.only_area ? ' (wegen Ersatzwerten nur nach Fläche)' : ''}. Kosten der Nutzer = Gesamtkosten minus CO2-Anteil Vermieter, je Einheit anteilig. Vereinfachte Rechnung ohne Nutzerwechsel und Leerstand.</p>
     <div class="row">${rel ? `<span class="erp-tag ok">freigegeben</span> <span class="small">Rechnung <a href="#finanzen">${esc(s.invoice_id)}</a> für den Abrechnungsdienst</span>` : '<button class="pri" data-a="rel">Freigeben und an die Verwaltung senden</button>'}</div></section>`;
  }
  const u = d.uvi;
  let uviH;
  if (!u.possible) uviH = `<section class="card2"><div class="chd"><h3>Monatliche Verbrauchsinformation</h3></div><p class="small" style="margin:0 0 10px">${esc(u.text)}</p><a class="btn" href="#cases">Funkumrüstung ansehen →</a></section>`;
  else {
    const mx = Math.max(...u.series.map(x => Math.max(x.hkv, x.ly)), 1);
    uviH = `<section class="card2"><div class="chd"><h3>Verbrauchsinformation ${esc(per(u.period))}</h3>${u.is_sent ? '<span class="erp-tag ok">versendet</span>' : ''}</div>
     <div class="uvibars" aria-label="Verbrauch je Monat im Objekt, ${AB.ov.uvi_year} gegen Vorjahr">${u.series.map(x => `<div title="${esc(per(x.period))}: ${n0(x.hkv)} Einheiten, Vorjahr ${n0(x.ly)}"><i class="ly" style="height:${x.ly / mx * 100}%"></i><i style="height:${x.hkv / mx * 100}%"></i></div>`).join('')}</div>
     <div class="uvilab">${u.series.map(x => `<span>${MON[+x.period.slice(5) - 1]}</span>`).join('')}</div>
     <div class="legend small" style="margin:6px 0 10px"><span><i style="background:var(--stg)"></i>${AB.ov.uvi_year}</span> <span><i style="background:#c9cbd6"></i>Vorjahr</span></div>
     <div class="scroll"><table><tr><th>Einheit</th><th class="n">${esc(per(u.period))}</th><th class="n">Vormonat</th><th class="n">Vorjahresmonat</th><th class="n">Durchschnitt</th></tr>
      ${u.rows.map(x => `<tr><td>${esc(x.unit)}</td><td class="n"><b>${n1(x.now)}</b></td><td class="n">${n1(x.prev)}</td><td class="n">${n1(x.last_year)}</td><td class="n">${n1(x.avg_user)}</td></tr>`).join('')}</table></div>
     <p class="small muted">HKV-Einheiten je Monat. Inhalt nach § 6a HeizkostenV: Monat, Vormonat, Vorjahresmonat, Durchschnittsnutzer.</p>
     ${u.is_sent ? `<p class="small">An ${u.rows.length} Nutzer per App und E-Mail versendet.</p>` : `<button class="pri" data-a="uvi">An ${u.rows.length} Nutzer senden</button>`}</section>`;
  }
  const ev = `<section class="card2"><div class="chd"><h3>Protokoll</h3><a href="#protokoll">Alle →</a></div>${d.events.length ? d.events.map(e => `<div class="ev2">${sys([e.system])} ${esc(e.text)}<div class="small muted">${fmt(e.ts)} · ${esc(e.actor)}</div></div>`).join('') : '<p class="small muted">Noch keine Vorgänge zu diesem Objekt.</p>'}</section>`;
  $('#ab_detail').innerHTML = `<div class="split2"><div class="erp-steps">${meas}${cost}</div><div class="erp-steps">${uviH}${ev}</div></div>${res ? `<div class="erp-steps" style="margin-top:16px">${res}</div>` : ''}`;
}
$('#v-abrechnung').onclick = async e => {
  const t = e.target.closest('[data-sel],[data-a],[data-acc]'); if (!t) return;
  const id = AB.sel;
  try {
    if (t.dataset.sel) { AB.sel = t.dataset.sel; $('#ab_msg').textContent = ''; AB.d = await api('/api/abrechnung/' + AB.sel); return renderAbr(); }
    if (t.dataset.acc) { await api(`/api/abrechnung/${id}/bestaetigen`, {unit: t.dataset.acc}); abMsg(`${t.dataset.acc} als plausibel bestätigt`, true); }
    const a = t.dataset.a;
    const costs = () => ({kwh: $('#k_kwh').value, fuel_cost: $('#k_fuel').value, power: $('#k_power').value, maintenance: $('#k_maint').value,
      metering: $('#k_meter').value, co2_price: $('#k_co2').value, share_consumption: $('#k_va').value});
    if (a === 'est') { const r = await api(`/api/abrechnung/${id}/schaetzen`, {}); abMsg('Ersatzwerte gebildet: ' + r.done.join('; '), true); }
    if (a === 'costs') { await api(`/api/abrechnung/${id}/kosten`, costs()); abMsg('Kosten gespeichert', true); }
    if (a === 'calc') { await api(`/api/abrechnung/${id}/kosten`, costs()); const r = await api(`/api/abrechnung/${id}/berechnen`, {}); abMsg(`Berechnet: ${eur(r.total)} verteilt, CO2-Stufe ${r.co2.stufe}`, true); }
    if (a === 'rel') { const r = await api(`/api/abrechnung/${id}/freigeben`, {}); abMsg(`Freigegeben. Rechnung ${r.invoice} für den Abrechnungsdienst erzeugt`, true); }
    if (a === 'uvi') { const r = await api(`/api/uvi/${id}/senden`, {}); abMsg(`Verbrauchsinformation an ${r.sent} Nutzer versendet`, true); }
    await loadAbr(); if (typeof refreshBell === 'function') refreshBell();
  } catch (err) { abMsg(err.message); }
};

/* ---------------- Einkauf ---------------- */
async function loadEk() {
  const d = await api('/api/einkauf');
  $('#ek_modes').innerHTML = modeTag('Einkauf', d.mode, d.legacy) + `<span class="small muted">Lieferant: ${esc(d.supplier)} · Einstandspreis ${pct(d.ek_factor)} des Kaufpreises (Annahme)</span>`;
  const low = d.stock.filter(s => s.qty < s.min), open_ = d.orders.filter(o => o.status === 'bestellt');
  $('#ek_kpis').innerHTML = [[low.length, 'Positionen unter Meldebestand'], [open_.length, 'offene Bestellungen'],
    [eur(open_.reduce((a, o) => a + o.net, 0)), 'Bestellwert offen'], [d.orders.filter(o => o.status === 'geliefert').length, 'Wareneingänge']]
    .map(([v, l]) => `<div><b>${esc(v)}</b><span>${esc(l)}</span></div>`).join('');
  $('#ek_all').disabled = !d.stock.some(s => s.proposal);
  $('#ek_stock').innerHTML = '<tr><th>Lager</th><th>Material</th><th class="n">Bestand</th><th class="n">Meldebestand</th><th></th><th>Vorschlag</th></tr>' + d.stock.map(s => `<tr>
    <td class="small">${esc(s.name)}</td><td><b>${esc(s.material)}</b><div class="small muted">${esc(s.name_mat)}</div></td><td class="n">${n0(s.qty)}</td><td class="n">${n0(s.min)}</td>
    <td><div class="erp-bar"><i class="${s.qty < s.min ? 'low' : ''}" style="width:${Math.min(100, s.qty / (2 * s.min) * 100)}%"></i></div></td>
    <td>${s.proposal ? `<button data-wh="${esc(s.warehouse_id)}" data-mat="${esc(s.material)}">${n0(s.proposal)} bestellen</button>` : s.open_po ? `<span class="erp-tag stg">${esc(s.open_po)}</span>` : ''}</td></tr>`).join('');
  $('#ek_orders').innerHTML = d.orders.length ? `<div class="scroll"><table><tr><th>Bestellung</th><th>Material</th><th class="n">Menge</th><th class="n">Wert netto</th><th>Status</th></tr>${d.orders.map(o => `<tr>
    <td><b>${esc(o.id)}</b><div class="small muted">${esc(o.warehouse_id)} · ${fmt(o.created_at)}</div></td><td>${esc(o.material)}</td><td class="n">${n0(o.qty)}</td><td class="n">${eur(o.net)}</td>
    <td>${o.status === 'bestellt' ? `<button class="pri" data-po="${esc(o.id)}">Wareneingang buchen</button>` : `<span class="erp-tag ok">geliefert</span><div class="small muted">Beleg ${esc(o.fi_doc || '')}</div>`}</td></tr>`).join('')}</table></div>`
    : '<p class="empty">Noch keine Bestellungen. Vorschläge links bestellen.</p>';
}
$('#v-einkauf').onclick = async e => {
  const b = e.target.closest('button'); if (!b) return;
  const msg = (t, ok) => { $('#ek_msg').className = 'msg ' + (ok ? 'ok' : 'err'); $('#ek_msg').textContent = t; };
  try {
    if (b.id === 'ek_all') { const r = await api('/api/einkauf/bestellen', {all: true}); msg(`${r.orders.length} Bestellungen ausgelöst`, true); }
    else if (b.dataset.wh) { const r = await api('/api/einkauf/bestellen', {warehouse: b.dataset.wh, material: b.dataset.mat}); msg(`Bestellung ${r.orders[0]} ausgelöst`, true); }
    else if (b.dataset.po) { const r = await api(`/api/einkauf/${b.dataset.po}/wareneingang`, {}); msg(`Wareneingang gebucht, Beleg ${r.doc}`, true); }
    await loadEk();
  } catch (err) { msg(err.message); }
};

/* ---------------- Hauptbuch ---------------- */
async function loadHb() {
  const d = await api('/api/hauptbuch'), b = d.balance, acc = Object.fromEntries(b.accounts.map(a => [a.account, a]));
  const txt = {sap: `<b>SAP FI führt.</b> ${d.sap_fi} Belege liegen in SAP FI. Das STEGARC-Hauptbuch bucht erst im Parallelbetrieb mit.`,
    parallel: '<b>Parallelbetrieb.</b> SAP FI führt, STEGARC bucht jeden Beleg mit und stimmt ihn ab.',
    stegarc: '<b>STEGARC führt die Finanzbuchhaltung.</b> SAP erhält keine Belege mehr; offene Posten wurden beim Umstieg als Saldenvortrag übernommen.'}[d.mode];
  $('#hb_banner').innerHTML = `<div class="card2" style="margin-bottom:16px;display:flex;flex-wrap:wrap;gap:10px 18px;align-items:center;justify-content:space-between">
    <div>${modeTag('Finanzen', d.mode, 'SAP FI')} <span style="margin-left:8px">${txt}</span></div>
    ${d.mode !== 'stegarc' ? '<button class="pri" data-a="voll">Szenario Vollablösung aktivieren</button>' : ''}</div>`;
  const sal = k => acc[k] ? acc[k].saldo : 0;
  $('#hb_kpis').innerHTML = [[b.docs, 'Belege im STEGARC-Hauptbuch'], [b.balanced ? 'ausgeglichen' : 'Differenz', 'Soll gleich Haben'],
    [eur(sal('1200')), 'Forderungen'], [eur(sal('1800')), 'Bank'], [eur(-sal('4400')), 'Erlöse netto']].map(([v, l]) => `<div><b>${esc(v)}</b><span>${esc(l)}</span></div>`).join('');
  $('#hb_tb').innerHTML = '<tr><th>Konto</th><th>Bezeichnung</th><th class="n">Soll</th><th class="n">Haben</th><th class="n">Saldo</th></tr>'
    + (b.accounts.length ? b.accounts.map(a => `<tr><td><b>${esc(a.account)}</b></td><td>${esc(a.name)}</td><td class="n">${eur(a.debit)}</td><td class="n">${eur(a.credit)}</td><td class="n">${eur(a.saldo)}</td></tr>`).join('')
      + `<tr class="tot"><td colspan="2">Summe</td><td class="n">${eur(b.total.debit)}</td><td class="n">${eur(b.total.credit)}</td><td></td></tr>`
      : '<tr><td colspan="5" class="muted">Noch keine Buchungen im STEGARC-Hauptbuch.</td></tr>');
  $('#hb_j').innerHTML = '<tr><th>Beleg</th><th>Referenz</th><th>Art</th><th>Konto</th><th class="n">Soll</th><th class="n">Haben</th></tr>'
    + (d.journal.length ? d.journal.map(j => `<tr><td style="white-space:nowrap"><b>${esc(j.doc)}</b></td><td class="small" style="white-space:nowrap">${esc(j.ref)} · ${fmt(j.ts)}</td><td class="small">${esc(j.kind)}</td>
      <td class="small">${esc(j.account)} ${esc(j.account_name)}</td><td class="n">${j.debit ? eur(j.debit) : ''}</td><td class="n">${j.credit ? eur(j.credit) : ''}</td></tr>`).join('')
      : '<tr><td colspan="6" class="muted">Leer.</td></tr>');
}
$('#v-hauptbuch').onclick = async e => {
  const b = e.target.closest('[data-a=voll]'); if (!b) return;
  try { await api('/api/transition/phase/voll', {}); if (typeof loadScenario === 'function') await loadScenario(); await loadHb(); if (typeof renderCtx === 'function') renderCtx(); }
  catch (err) { $('#hb_banner').insertAdjacentHTML('beforeend', `<p class="msg err">${esc(err.message)}</p>`); }
};

/* Finanzen: Überschrift folgt dem führenden System */
const loadFinOrig = loaders.finanzen;
loaders.finanzen = async () => {
  await loadFinOrig();
  const h = [...document.querySelectorAll('#v-finanzen h3')].find(x => x.textContent.includes('SAP FI'));
  const t = await api('/api/transition'), m = t.processes.find(p => p.process === 'finanzen').mode;
  if (h) h.innerHTML = m === 'stegarc' ? 'Buchungen bis zur Vollablösung in SAP FI (simuliert) · <a href="#hauptbuch">STEGARC-Hauptbuch →</a>' : 'Buchungen in SAP FI (simuliert)' + (m === 'parallel' ? ' · <a href="#hauptbuch">STEGARC-Hauptbuch parallel →</a>' : '');
};

Object.assign(loaders, {abrechnung: loadAbr, einkauf: loadEk, hauptbuch: loadHb});
renderNav();
}
