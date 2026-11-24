import { api, state, esc, money, full, pct, signedPct, rate, kpi, tabs, chart, lineOpts, axisMoney, legend, shortDate, fmtDate,
  demoTag, modal, toast, confirmDialog, empty, SERIES, STATUS, C, leadGradient } from '../ui.js';

const TABS = [['exposure', 'Exposure', '#/fx/exposure'], ['risk', 'Risk (VaR)', '#/fx/risk'], ['forecast', 'Forecast', '#/fx/forecast'],
  ['stress', 'Stress test', '#/fx/stress'], ['hedging', 'Hedging simulator', '#/fx/hedging'], ['rates', 'Live rates', '#/fx/rates']];

const CATEGORY_LABEL = { receivable: 'Receivable', payable: 'Payable', forecast_receipt: 'Forecast receipt', forecast_payment: 'Forecast payment', other: 'Other' };

export async function renderFx(view, rest) {
  const tab = rest[0] || 'exposure';
  view.innerHTML = `<div class="page-head"><div><h1>FX Intelligence</h1>
    <p>Exposure, risk, forecasts, stress tests and hedging, computed from real ECB rate history applied to your positions</p></div></div>
    ${tabs(TABS, tab)}<div id="fx-body"></div>`;
  const body = view.querySelector('#fx-body');
  const fn = { exposure, risk, forecast, stress, hedging, rates }[tab] || exposure;
  await fn(body, rest.slice(1));
}

const longShort = () => legend([['Long (you receive or hold)', C.lead], ['Short (you owe)', C.neutralMid]]);

// ------------------------------------------------------------------ exposure
async function exposure(el) {
  const d = await api('/api/fx/exposures');
  const base = d.base;
  const rows = d.rows;
  el.innerHTML = `
    <div class="grid g-4">
      ${kpi({ label: 'Absolute net exposure', value: money(d.totals.abs_net_base || 0, '') + `<small>${base}</small>`, foot: `${rows.length} foreign currencies` })}
      ${kpi({ label: 'Net long', value: money(d.totals.net_long_base || 0, '') + `<small>${base}</small>`, foot: 'Gains if foreign currencies strengthen', color: SERIES[0] })}
      ${kpi({ label: 'Net short', value: money(d.totals.net_short_base || 0, '') + `<small>${base}</small>`, foot: 'Gains if foreign currencies weaken', color: SERIES[1] })}
      ${kpi({ label: 'Hedges booked', value: money(d.totals.hedged_base || 0, '') + `<small>${base}</small>`, foot: `${d.hedges.length} forward contract(s)`, color: SERIES[2] })}
    </div>
    <div class="mt"><div class="card"><div class="card-head"><h2>Exposure breakdown</h2><span class="sub">local currency · valued at ECB rate of ${fmtDate(d.as_of)}</span>
        <div class="right"><label class="small muted"><input type="checkbox" id="inc-cash" ${d.include_cash ? 'checked' : ''}> include bank balances</label></div></div>
        <div class="card-body" style="padding:0"><div class="table-wrap"><table>
          <thead><tr><th>Ccy</th><th class="r">Receivables</th><th class="r">Payables</th><th class="r">Forecast</th><th class="r">Cash</th><th class="r">Hedges</th><th class="r">Net</th><th class="r">Net (${base})</th><th class="r">Hedged</th></tr></thead>
          <tbody>${rows.map((r) => `<tr><td><b>${r.currency}</b></td><td class="r num">${full(r.receivables)}</td><td class="r num">${full(r.payables)}</td>
            <td class="r num">${full(r.forecast)}</td><td class="r num">${full(r.cash)}</td><td class="r num">${full(r.hedges)}</td>
            <td class="r num"><b>${full(r.net)}</b></td><td class="r num ${r.net_base < 0 ? 'neg' : ''}">${money(r.net_base)}</td>
            <td class="r"><div class="bar-inline" title="${pct(r.hedge_ratio, 0)} hedged"><span style="width:${r.hedge_ratio * 100}%;background:${C.lead}"></span></div><span class="small muted">${pct(r.hedge_ratio, 0)}</span></td></tr>`).join('')
            || `<tr><td colspan="9" class="empty">No foreign-currency exposure. Add items below or import a CSV on the Data page.</td></tr>`}</tbody></table></div></div></div></div>
    <div class="grid g-2 mt">
      <div class="card"><div class="card-head"><h2>Net position by currency</h2><span class="sub">${base} equivalent</span></div>
        <div class="card-body">${rows.length ? longShort() + '<div class="chart"><canvas id="c-net"></canvas></div>' : '<div class="empty">No exposure</div>'}</div></div>
      <div class="card"><div class="card-head"><h2>Hedges (forwards)</h2><span class="sub">${d.hedges.length} contracts</span>
        <div class="right"><button class="btn sm primary" id="add-hedge">+ Add hedge</button></div></div>
        <div class="card-body" style="padding:0"><div class="table-wrap" style="max-height:420px"><table><thead><tr><th>Ccy</th><th>Direction</th><th class="r">Amount</th><th class="r">Rate</th><th>Maturity</th><th>Counterparty</th><th></th></tr></thead>
        <tbody>${d.hedges.map((h) => `<tr><td>${h.currency}</td><td>${h.amount < 0 ? 'Sell forward' : 'Buy forward'}</td><td class="r num">${full(Math.abs(h.amount))}</td>
          <td class="r num">${h.contract_rate ?? '—'}</td><td class="small">${fmtDate(h.maturity)}</td><td class="small secondary">${esc(h.counterparty)} ${demoTag(h.source)}</td>
          <td><button class="btn sm ghost" data-del-hedge="${h.id}" title="Delete">✕</button></td></tr>`).join('') || '<tr><td colspan="7" class="empty">None yet</td></tr>'}</tbody></table></div></div></div>
    </div>
    <div class="mt"><div class="card"><div class="card-head"><h2>Exposure items</h2><span class="sub">${d.items.length} items</span>
        <div class="right"><button class="btn sm primary" id="add-exp">+ Add exposure</button></div></div>
        <div class="card-body" style="padding:0"><div class="table-wrap" style="max-height:420px"><table><thead><tr><th>Ccy</th><th>Type</th><th class="r">Amount</th><th>Due</th><th>Description</th><th></th></tr></thead>
        <tbody>${d.items.map((e) => `<tr><td>${e.currency}</td><td>${CATEGORY_LABEL[e.category] || e.category}</td><td class="r num">${full(e.amount)}</td>
          <td class="small">${fmtDate(e.due_date)}</td><td class="small secondary">${esc(e.description)} ${demoTag(e.source)}</td>
          <td><button class="btn sm ghost" data-del-exp="${e.id}" title="Delete">✕</button></td></tr>`).join('') || '<tr><td colspan="6" class="empty">None yet</td></tr>'}</tbody></table></div></div></div></div>`;

  if (rows.length) {
    chart(el.querySelector('#c-net'), {
      type: 'bar',
      data: { labels: rows.map((r) => r.currency), datasets: [{ data: rows.map((r) => r.net_base),
        backgroundColor: rows.map((r) => r.net_base >= 0 ? C.lead : C.neutralMid), borderSkipped: false, barPercentage: .65 }] },
      options: { indexAxis: 'y', scales: { x: axisMoney(base), y: { grid: { display: false } } },
        plugins: { tooltip: { callbacks: { label: (c) => `${money(c.raw)} (${full(rows[c.dataIndex].net)} ${rows[c.dataIndex].currency})` } } } },
    });
  }
  const reload = () => exposure(el);
  el.querySelector('#inc-cash').onchange = async (e) => {
    await api('/api/settings', { method: 'PUT', body: { include_cash_in_fx: e.target.checked } });
    window.dispatchEvent(new Event('nexora:data-changed'));
    reload();
  };
  const ccyOptions = state.status.currencies.filter((c) => c !== base).map((c) => `<option>${c}</option>`).join('');
  el.querySelector('#add-exp').onclick = () => modal({
    title: 'Add FX exposure',
    body: `<div class="form-grid">
      <label class="field">Currency<select name="currency">${ccyOptions}</select></label>
      <label class="field">Type<select name="category">${Object.entries(CATEGORY_LABEL).map(([k, v]) => `<option value="${k}">${v}</option>`).join('')}</select></label>
      <label class="field">Amount (in that currency)<input name="amount" type="number" step="any" required placeholder="e.g. 250000"></label>
      <label class="field">Due date<input name="due_date" type="date"></label>
      <label class="field" style="grid-column:1/-1">Description<input name="description" maxlength="255"></label></div>
      <p class="note">Enter a positive amount. NEXORA sets the sign from the type: receivables and receipts are long, payables and payments are short.</p>`,
    actions: [{ label: 'Cancel' }, { label: 'Add exposure', kind: 'primary', onClick: async (m) => {
      const v = Object.fromEntries([...m.querySelectorAll('[name]')].map((i) => [i.name, i.value]));
      const amt = parseFloat(v.amount);
      if (!amt) throw new Error('Enter an amount');
      const sign = ['payable', 'forecast_payment'].includes(v.category) ? -1 : 1;
      await api('/api/fx/exposures', { method: 'POST', body: { ...v, amount: v.category === 'other' ? amt : sign * Math.abs(amt), due_date: v.due_date || null } });
      toast('Exposure added'); reload();
    } }],
  });
  el.querySelector('#add-hedge').onclick = () => modal({
    title: 'Add FX forward hedge',
    body: `<div class="form-grid">
      <label class="field">Currency<select name="currency">${ccyOptions}</select></label>
      <label class="field">Direction<select name="dir"><option value="-1">Sell forward (hedges a receivable)</option><option value="1">Buy forward (hedges a payable)</option></select></label>
      <label class="field">Amount (in that currency)<input name="amount" type="number" step="any" min="0"></label>
      <label class="field">Contract rate (optional)<input name="contract_rate" type="number" step="any"></label>
      <label class="field">Maturity<input name="maturity" type="date"></label>
      <label class="field">Counterparty<input name="counterparty"></label></div>`,
    actions: [{ label: 'Cancel' }, { label: 'Add hedge', kind: 'primary', onClick: async (m) => {
      const v = Object.fromEntries([...m.querySelectorAll('[name]')].map((i) => [i.name, i.value]));
      const amt = Math.abs(parseFloat(v.amount));
      if (!amt) throw new Error('Enter an amount');
      await api('/api/fx/hedges', { method: 'POST', body: { currency: v.currency, amount: amt * parseInt(v.dir, 10),
        contract_rate: v.contract_rate ? parseFloat(v.contract_rate) : null, maturity: v.maturity || null, counterparty: v.counterparty } });
      toast('Hedge added'); reload();
    } }],
  });
  el.querySelectorAll('[data-del-exp]').forEach((b) => b.onclick = async () => {
    if (!(await confirmDialog('Delete exposure?', 'This removes the item permanently.', 'Delete'))) return;
    await api(`/api/fx/exposures/${b.dataset.delExp}`, { method: 'DELETE' }); toast('Deleted'); reload();
  });
  el.querySelectorAll('[data-del-hedge]').forEach((b) => b.onclick = async () => {
    if (!(await confirmDialog('Delete hedge?', 'This removes the contract permanently.', 'Delete'))) return;
    await api(`/api/fx/hedges/${b.dataset.delHedge}`, { method: 'DELETE' }); toast('Deleted'); reload();
  });
}

// ------------------------------------------------------------------ risk
async function risk(el) {
  const r = await api('/api/fx/risk');
  if (r.empty) { el.innerHTML = empty(r.message, '<a class="btn" href="#/fx/exposure">Add exposure</a>'); return; }
  const v = r.var, base = r.base;
  const ccys = r.correlation.currencies;
  const heat = (x) => x >= 0 ? `rgba(57,135,229,${0.12 + 0.7 * x})` : `rgba(230,103,103,${0.12 + 0.7 * -x})`;
  el.innerHTML = `
    <div class="grid g-4">
      ${kpi({ label: 'VaR 95% · 1 day', value: money(v.hist_95_1d, '') + `<small>${base}</small>`, foot: `Parametric check: ${money(v.param_95_1d)}`, color: STATUS.warning })}
      ${kpi({ label: 'VaR 99% · 1 day', value: money(v.hist_99_1d, '') + `<small>${base}</small>`, foot: `Expected shortfall 95%: ${money(v.es_95_1d)}`, color: STATUS.serious })}
      ${kpi({ label: 'VaR 95% · 10 days', value: money(v.hist_95_10d, '') + `<small>${base}</small>`, foot: `99%: ${money(v.hist_99_10d)}`, color: STATUS.critical })}
      ${kpi({ label: 'Diversification benefit', value: pct(r.diversification_benefit, 0), foot: 'Risk reduction from currencies offsetting', color: SERIES[2] })}
    </div>
    <div class="callout info mt"><b>How to read this:</b> on 1 trading day in 20, NEXORA would expect your FX positions to lose at least
      <b>${money(v.hist_95_1d)}</b>; on 1 in 100, at least <b>${money(v.hist_99_1d)}</b>. ${esc(r.method_note)}
      History used: ${fmtDate(r.history_from)} – ${fmtDate(r.history_to)} (${r.lookback_days} days).</div>
    <div class="grid g-2 mt">
      <div class="card"><div class="card-head"><h2>Where the risk comes from</h2><span class="sub">contribution to 95% 1-day VaR</span></div>
        <div class="card-body"><div class="chart"><canvas id="c-contrib"></canvas></div>
        <p class="note">Negative bars are currencies that <b>offset</b> other risks (diversifiers).</p></div></div>
      <div class="card"><div class="card-head"><h2>Distribution of daily P&L</h2><span class="sub">historical simulation, ${base}</span></div>
        <div class="card-body"><div class="chart"><canvas id="c-hist"></canvas></div>
        <p class="note">Each bar counts how many historical days would have produced that profit or loss on today's positions. Red bars are beyond the 95% VaR.</p></div></div>
    </div>
    <div class="grid g-2 mt">
      <div class="card"><div class="card-head"><h2>Risk by currency</h2></div><div class="card-body" style="padding:0"><div class="table-wrap"><table>
        <thead><tr><th>Ccy</th><th class="r">Net (${base})</th><th class="r">Volatility (yr)</th><th class="r">Stand-alone VaR</th><th class="r">Contribution</th><th class="r">Worst day</th></tr></thead>
        <tbody>${r.per_currency.map((c) => `<tr><td><b>${c.currency}</b></td><td class="r num">${money(c.net_base)}</td><td class="r num">${pct(c.vol_annual)}</td>
          <td class="r num">${money(c.var95_1d_standalone)}</td><td class="r num">${money(c.var95_1d_contribution)}</td><td class="r num neg">${signedPct(c.worst_day_move)}</td></tr>`).join('')}</tbody></table></div></div></div>
      <div class="card"><div class="card-head"><h2>Correlation of daily moves</h2><span class="sub">vs ${base}</span></div>
        <div class="card-body" style="overflow:auto"><table class="heat"><thead><tr><th></th>${ccys.map((c) => `<th>${c}</th>`).join('')}</tr></thead>
        <tbody>${r.correlation.matrix.map((row, i) => `<tr><th>${ccys[i]}</th>${row.map((x) => `<td style="background:${heat(x)}" title="${ccys[i]} / ${x.toFixed(2)}">${x.toFixed(2)}</td>`).join('')}</tr>`).join('')}</tbody></table>
        <p class="note">Blue: currencies tend to move together against ${base}. Red: they move in opposite directions.</p></div></div>
    </div>`;
  const pc = r.per_currency;
  chart(el.querySelector('#c-contrib'), {
    type: 'bar',
    data: { labels: pc.map((c) => c.currency), datasets: [{ data: pc.map((c) => c.var95_1d_contribution), backgroundColor: pc.map((c) => c.var95_1d_contribution >= 0 ? C.lead : C.neutralMid), borderSkipped: false, barPercentage: .6 }] },
    options: { indexAxis: 'y', scales: { x: axisMoney(base), y: { grid: { display: false } } }, plugins: { tooltip: { callbacks: { label: (c) => money(c.raw) } } } },
  });
  const e = r.pnl_histogram.edges;
  const mids = e.slice(0, -1).map((x, i) => (x + e[i + 1]) / 2);
  chart(el.querySelector('#c-hist'), {
    type: 'bar',
    data: { labels: mids.map((m) => money(m, '')), datasets: [{ data: r.pnl_histogram.counts, backgroundColor: mids.map((m) => m < -v.hist_95_1d ? C.neg : C.neutralMid), barPercentage: 1, categoryPercentage: .92 }] },
    options: { scales: { x: { grid: { display: false }, ticks: { maxTicksLimit: 7, maxRotation: 0 }, title: { display: true, text: `Daily P&L (${base})` } }, y: { title: { display: true, text: 'Days' } } },
      plugins: { tooltip: { callbacks: { title: (c) => `P&L ≈ ${money(mids[c[0].dataIndex])}`, label: (c) => `${c.raw} days` } } } },
  });
}

// ------------------------------------------------------------------ forecast
async function forecast(el) {
  const ccys = state.status.currencies;
  const saved = JSON.parse(sessionStorage.getItem('nx-fc') || '{"b":"EUR","q":"USD","h":20}');
  el.innerHTML = `<div class="card"><div class="card-body"><div class="form-row">
      <label class="field">Base<select id="fb">${ccys.map((c) => `<option ${c === saved.b ? 'selected' : ''}>${c}</option>`).join('')}</select></label>
      <label class="field">Quote<select id="fq">${ccys.map((c) => `<option ${c === saved.q ? 'selected' : ''}>${c}</option>`).join('')}</select></label>
      <label class="field">Horizon<select id="fh">${[[5, '1 week'], [20, '1 month'], [60, '3 months'], [120, '6 months']].map(([v, l]) => `<option value="${v}" ${v === saved.h ? 'selected' : ''}>${l}</option>`).join('')}</select></label>
      <button class="btn primary" id="frun">Run forecast</button>
      <span class="note" style="margin-left:auto;max-width:420px">Models are re-fitted and back-tested on real ECB history each time you run this. No numbers are pre-computed or tuned by hand.</span>
    </div></div></div><div id="fout" class="mt"></div>`;
  const run = async () => {
    const b = el.querySelector('#fb').value, q = el.querySelector('#fq').value, h = parseInt(el.querySelector('#fh').value, 10);
    sessionStorage.setItem('nx-fc', JSON.stringify({ b, q, h }));
    const out = el.querySelector('#fout');
    out.innerHTML = '<div class="loading"><div class="spinner"></div></div>';
    try {
      const f = await api(`/api/fx/forecast?pair_base=${b}&pair_quote=${q}&horizon=${h}`);
      drawForecast(out, f);
    } catch (e) { out.innerHTML = `<div class="callout bad">${esc(e.message)}</div>`; }
  };
  el.querySelector('#frun').onclick = run;
  run();
}

function drawForecast(out, f) {
  const fc = f.forecast, bt = f.backtest;
  const lastF = fc.centre[fc.centre.length - 1];
  const naive = bt.results.find((r) => r.model === 'naive');
  out.innerHTML = `
    <div class="grid g-4">
      ${kpi({ label: `${f.pair} last ECB fix`, value: rate(f.last_rate), foot: `${esc(f.meaning)} · ${fmtDate(f.last_date)}` })}
      ${kpi({ label: `Central forecast (${f.horizon_days} business days)`, value: rate(lastF), foot: esc(fc.model_label), color: SERIES[2] })}
      ${kpi({ label: '80% likely range', value: `${rate(fc.lo80[fc.lo80.length - 1])} – ${rate(fc.hi80[fc.hi80.length - 1])}`, foot: `95%: ${rate(fc.lo95.at(-1))} – ${rate(fc.hi95.at(-1))}`, color: SERIES[3] })}
      ${kpi({ label: 'Annualised volatility', value: pct(f.annual_vol), foot: 'EWMA (recent moves weighted more)', color: SERIES[4] })}
    </div>
    <div class="grid mt">
      <div class="card"><div class="card-head"><h2>${f.pair}: history and forecast</h2><span class="sub">${esc(f.meaning)}</span></div>
        <div class="card-body">${legend([['ECB history', C.neutralLight, 'line'], ['Forecast centre', C.lead, 'line'], ['80% range', 'rgba(111,163,248,.30)'], ['95% range', 'rgba(111,163,248,.12)']])}
        <div class="chart tall"><canvas id="c-fc"></canvas></div></div></div>
      <div class="card"><div class="card-head"><h2>Back-test results</h2><span class="sub">${bt.origins} past forecasts, ${bt.horizon}-day horizon</span></div>
        <div class="card-body" style="padding:0"><table><thead><tr><th>Model</th><th class="r">Avg error</th><th class="r">vs no-change</th><th class="r">Direction right</th></tr></thead>
        <tbody>${bt.results.map((r) => `<tr ${r.model === fc.model ? 'style="background:rgba(25,158,112,.08)"' : ''}><td>${esc(r.label)}${r.model === fc.model ? ' <span class="badge good">used</span>' : ''}</td>
          <td class="r num">${rate(r.mae)}</td><td class="r num ${r.skill_vs_naive > 0 ? 'pos' : r.skill_vs_naive < 0 ? 'neg' : ''}">${r.model === 'naive' ? 'benchmark' : signedPct(r.skill_vs_naive, 1)}</td>
          <td class="r num">${r.direction_hit_rate === null ? '—' : pct(r.direction_hit_rate, 0)}</td></tr>`).join('')}</tbody></table>
        <div class="card-body"><div class="callout ${fc.model === 'naive' ? 'warn' : 'good'}">${esc(bt.chosen_reason)}</div>
        <p class="note">80% range accuracy in back-test: the actual rate landed inside the 80% band <b>${pct(bt.band80_coverage, 0)}</b> of the time (ideal ≈ 80%).
          Exchange rates are notoriously hard to predict; treat the range, not the centre line, as the main output. "Direction right" near 50% means no better than a coin flip.</p></div></div></div>
    </div>`;
  const hist = f.history;
  const labels = [...hist.dates, ...fc.dates];
  const pad = (arr) => [...Array(hist.dates.length - 1).fill(null), hist.values.at(-1), ...arr];
  chart(out.querySelector('#c-fc'), {
    type: 'line',
    data: { labels: labels.map(shortDate), datasets: [
      { label: '95% high', data: pad(fc.hi95), borderWidth: 0, backgroundColor: 'rgba(111,163,248,.08)', fill: '+3' },
      { label: '80% high', data: pad(fc.hi80), borderWidth: 0, backgroundColor: 'rgba(111,163,248,.18)', fill: '+1' },
      { label: '80% low', data: pad(fc.lo80), borderWidth: 0, fill: false },
      { label: '95% low', data: pad(fc.lo95), borderWidth: 0, fill: false },
      { label: 'Forecast', data: pad(fc.centre), borderColor: C.lead, borderDash: [5, 4] },
      { label: 'ECB history', data: [...hist.values, ...Array(fc.dates.length).fill(null)], borderColor: C.neutralLight, borderWidth: 1.5 },
    ] },
    options: lineOpts({ plugins: { tooltip: { filter: (i) => i.raw !== null, callbacks: { label: (c) => `${c.dataset.label}: ${rate(c.raw)}` } } } }),
  });
}

// ------------------------------------------------------------------ stress
async function stress(el, _r, custom) {
  const d = await api('/api/fx/stress', { method: 'POST', body: { custom: custom || null } });
  if (d.empty) { el.innerHTML = empty(d.message, '<a class="btn" href="#/fx/exposure">Add exposure</a>'); return; }
  const base = state.base;
  const sc = d.scenarios;
  const cust = custom || {};
  el.innerHTML = `
    <div class="grid g-2-1">
      <div class="card"><div class="card-head"><h2>Scenario impact on today's positions</h2><span class="sub">gain / loss in ${base}</span></div>
        <div class="card-body">${legend([['Loss', C.neg], ['Gain', C.neutralMid]])}<div class="chart"><canvas id="c-st"></canvas></div></div></div>
      <div class="card"><div class="card-head"><h2>Build a custom scenario</h2><span class="sub">% change of each currency vs ${base}</span></div>
        <div class="card-body">${d.currencies.map((c) => `<div class="slider-row"><b>${c}</b><input type="range" min="-30" max="30" step="1" value="${cust[c] ?? 0}" data-c="${c}">
          <input type="number" step="0.5" value="${cust[c] ?? 0}" data-n="${c}"></div>`).join('')}
          <div class="form-row mt"><button class="btn primary" id="st-run">Run custom scenario</button><button class="btn ghost" id="st-reset">Reset</button></div></div></div>
    </div>
    <div class="card mt"><div class="card-head"><h2>Scenario details</h2></div><div class="card-body" style="padding:0"><div class="table-wrap"><table>
      <thead><tr><th>Scenario</th><th>Type</th><th class="r">Total impact</th>${d.currencies.map((c) => `<th class="r">${c}</th>`).join('')}</tr></thead>
      <tbody>${sc.map((s) => `<tr><td><b>${esc(s.name)}</b><div class="small muted">${esc(s.description)}</div></td>
        <td><span class="badge ${s.kind === 'historical' ? 'info' : s.kind === 'custom' ? 'good' : 'neutral'}">${s.kind}</span></td>
        <td class="r num ${s.total_impact < 0 ? 'neg' : 'pos'}"><b>${money(s.total_impact)}</b></td>
        ${d.currencies.map((c) => `<td class="r num small" title="shock ${signedPct(s.shocks[c])}">${money(s.impact_by_currency[c], '')}<div class="muted">${signedPct(s.shocks[c], 1)}</div></td>`).join('')}</tr>`).join('')}</tbody></table></div></div>
      <div class="card-foot">Historical scenarios replay the worst actual ECB moves for <i>this</i> portfolio from the last ~2 years. Hypothetical scenarios are illustrative shocks, not predictions.</div></div>`;
  chart(el.querySelector('#c-st'), {
    type: 'bar',
    data: { labels: sc.map((s) => s.name), datasets: [{ data: sc.map((s) => s.total_impact), backgroundColor: sc.map((s) => s.total_impact >= 0 ? C.neutralMid : C.neg), borderSkipped: false, barPercentage: .6 }] },
    options: { indexAxis: 'y', scales: { x: axisMoney(base), y: { grid: { display: false } } }, plugins: { tooltip: { callbacks: { label: (c) => money(c.raw) } } } },
  });
  el.querySelectorAll('input[type=range]').forEach((r) => r.oninput = () => { el.querySelector(`[data-n="${r.dataset.c}"]`).value = r.value; });
  el.querySelectorAll('input[data-n]').forEach((n) => n.oninput = () => { el.querySelector(`[data-c="${n.dataset.n}"]`).value = n.value; });
  el.querySelector('#st-run').onclick = () => {
    const c = {};
    el.querySelectorAll('input[data-n]').forEach((n) => { c[n.dataset.n] = parseFloat(n.value) || 0; });
    stress(el, null, c);
  };
  el.querySelector('#st-reset').onclick = () => stress(el);
}

// ------------------------------------------------------------------ hedging
async function hedging(el) {
  const ex = await api('/api/fx/exposures');
  const rows = ex.rows.filter((r) => Math.abs(r.net_base) > 0);
  if (!rows.length) { el.innerHTML = empty('No foreign-currency exposure to hedge.', '<a class="btn" href="#/fx/exposure">Add exposure</a>'); return; }
  el.innerHTML = `
    <div class="grid g-1-2">
      <div class="card"><div class="card-head"><h2>Hedge plan</h2><span class="sub">additional forwards on top of existing hedges</span></div>
        <div class="card-body">
          <label class="field">Horizon<select id="hz">${[[21, '1 month'], [63, '3 months'], [126, '6 months'], [252, '12 months']].map(([v, l]) => `<option value="${v}" ${v === 63 ? 'selected' : ''}>${l}</option>`).join('')}</select></label>
          <div class="slider-row small muted" style="margin-top:12px;grid-template-columns:48px 1fr 44px 64px"><span>Ccy</span><span>Additional hedge</span><span></span><span>Carry %/yr</span></div>
          ${rows.map((r) => `<div class="slider-row" style="grid-template-columns:48px 1fr 44px 64px"><b title="net ${money(r.net_base)}">${r.currency}</b>
            <input type="range" min="0" max="100" step="5" value="0" data-hr="${r.currency}" aria-label="${r.currency} hedge ratio">
            <span class="num small" data-hv="${r.currency}">0%</span>
            <input type="number" step="0.1" value="0" data-carry="${r.currency}" title="Annual cost of hedging (forward points). Ask your bank; 0 if unknown."></div>`).join('')}
          <div class="form-row mt"><button class="btn primary" id="hrun">Simulate</button>
            <button class="btn ghost" id="h50">All 50%</button><button class="btn ghost" id="h0">Clear</button></div>
          <p class="note">Carry: annual cost (+) or benefit (−) of hedging, from your bank's forward points. NEXORA does not download interest rates, so it defaults to 0%.</p>
        </div></div>
      <div id="hout"><div class="card"><div class="empty">Choose hedge ratios and click <b>Simulate</b>.</div></div></div>
    </div>`;
  const ratioEls = el.querySelectorAll('[data-hr]');
  const show = (r) => { el.querySelector(`[data-hv="${r.dataset.hr}"]`).textContent = `${r.value}%`; };
  ratioEls.forEach((r) => { r.oninput = () => show(r); });
  el.querySelector('#h50').onclick = () => ratioEls.forEach((r) => { r.value = 50; show(r); });
  el.querySelector('#h0').onclick = () => ratioEls.forEach((r) => { r.value = 0; show(r); });
  const run = async () => {
    const hedge_ratios = {}, carry = {};
    ratioEls.forEach((r) => { hedge_ratios[r.dataset.hr] = parseFloat(r.value); });
    el.querySelectorAll('[data-carry]').forEach((c) => { carry[c.dataset.carry] = parseFloat(c.value) || 0; });
    const out = el.querySelector('#hout');
    out.innerHTML = '<div class="card"><div class="loading"><div class="spinner"></div></div></div>';
    const s = await api('/api/fx/hedge-sim', { method: 'POST', body: { horizon_days: parseInt(el.querySelector('#hz').value, 10), hedge_ratios, carry } });
    drawHedge(out, s);
  };
  el.querySelector('#hrun').onclick = () => run().catch((e) => toast(e.message, 'error'));
  run().catch((e) => toast(e.message, 'error'));
}

function drawHedge(out, s) {
  const base = s.base, u = s.unhedged, h = s.hedged;
  const row = (l, a, b) => `<tr><td>${l}</td><td class="r num">${money(a)}</td><td class="r num">${money(b)}</td></tr>`;
  out.innerHTML = `
    <div class="grid g-3">
      ${kpi({ label: '95% worst-case loss, unhedged', value: money(u.var95, '') + `<small>${base}</small>`, foot: `over ${s.horizon_days} business days`, color: SERIES[1] })}
      ${kpi({ label: '95% worst-case loss, with plan', value: money(h.var95, '') + `<small>${base}</small>`, foot: `hedging cost ${money(s.hedge_cost)}`, color: SERIES[0] })}
      ${kpi({ label: 'Risk reduction', value: pct(s.var95_reduction, 0), foot: 'reduction in 95% VaR', color: SERIES[2] })}
    </div>
    <div class="card mt"><div class="card-head"><h2>Simulated P&L distribution</h2><span class="sub">${full(s.simulations)} scenarios · ${base}</span></div>
      <div class="card-body">${legend([['Unhedged', C.neutralFill], ['With hedge plan', C.lead]])}<div class="chart"><canvas id="c-h"></canvas></div></div></div>
    <div class="grid g-2 mt">
      <div class="card"><div class="card-head"><h2>Hedge-ratio trade-off</h2><span class="sub">same ratio on every currency</span></div>
        <div class="card-body"><div class="chart short"><canvas id="c-front"></canvas></div></div></div>
      <div class="card"><div class="card-head"><h2>Statistics</h2></div><div class="card-body" style="padding:0"><table>
        <thead><tr><th></th><th class="r">Unhedged</th><th class="r">With plan</th></tr></thead><tbody>
        ${row('Average outcome', u.mean, h.mean)}${row('Typical swing (std. dev.)', u.std, h.std)}${row('VaR 95%', u.var95, h.var95)}${row('VaR 99%', u.var99, h.var99)}
        ${row('Expected shortfall 95%', u.es95, h.es95)}${row('Worst simulated', u.worst, h.worst)}${row('Best simulated', u.best, h.best)}</tbody></table></div></div>
    </div>
    <p class="note mt">${esc(s.method_note)}</p>`;
  const e = s.histogram.edges;
  const mids = e.slice(0, -1).map((x, i) => (x + e[i + 1]) / 2);
  chart(out.querySelector('#c-h'), {
    type: 'bar',
    data: { labels: mids.map((m) => money(m, '')), datasets: [
      { label: 'Unhedged', data: s.histogram.unhedged, backgroundColor: C.neutralFill, barPercentage: 1, categoryPercentage: .9 },
      { label: 'With plan', data: s.histogram.hedged, backgroundColor: 'rgba(111,163,248,.8)', barPercentage: 1, categoryPercentage: .9 }] },
    options: { interaction: { mode: 'index', intersect: false }, scales: { x: { stacked: false, grid: { display: false }, ticks: { maxTicksLimit: 8, maxRotation: 0 } }, y: { title: { display: true, text: 'Scenarios' } } },
      plugins: { tooltip: { callbacks: { title: (c) => `P&L ≈ ${money(mids[c[0].dataIndex])}` } } } },
  });
  chart(out.querySelector('#c-front'), {
    type: 'line',
    data: { labels: s.frontier.map((f) => pct(f.ratio, 0)), datasets: [{ label: 'VaR 95%', data: s.frontier.map((f) => f.var95), borderColor: C.lead, pointBackgroundColor: C.lead, pointRadius: 3 }] },
    options: lineOpts({ scales: { x: { grid: { display: false }, title: { display: true, text: 'Hedge ratio' } }, y: axisMoney(base) },
      plugins: { tooltip: { callbacks: { label: (c) => `VaR 95%: ${money(c.raw)} · cost ${money(s.frontier[c.dataIndex].cost)}` } } } }),
  });
}

// ------------------------------------------------------------------ rates
async function rates(el) {
  const d = await api('/api/fx/rates/latest');
  el.innerHTML = `<div class="card"><div class="card-head"><h2>ECB reference rates</h2><span class="sub">${fmtDate(d.date)} · ${esc(d.source)}</span>
    <div class="right"><button class="btn sm" id="rr">Check for new rates</button></div></div>
    <div class="card-body" style="padding:0"><div class="table-wrap"><table><thead><tr><th>Currency</th><th></th><th class="r">Per 1 ${d.base}</th><th class="r">1 unit in ${d.base}</th><th class="r">1 day</th><th class="r">1 week</th></tr></thead>
    <tbody>${d.rates.map((r) => `<tr><td><b>${r.currency}</b></td><td class="secondary small">${esc(r.name)}</td><td class="r num">${rate(r.per_base)}</td><td class="r num">${rate(r.value_in_base)}</td>
      <td class="r num ${r.change_1d > 0 ? 'pos' : r.change_1d < 0 ? 'neg' : ''}">${signedPct(r.change_1d)}</td><td class="r num ${r.change_1w > 0 ? 'pos' : r.change_1w < 0 ? 'neg' : ''}">${signedPct(r.change_1w)}</td></tr>`).join('')}</tbody></table></div></div>
    <div class="card-foot">Change = change in the value of the currency against ${d.base} (positive = currency strengthened). ECB publishes once per working day around 16:00 CET; these are reference rates, not dealing quotes.</div></div>`;
  el.querySelector('#rr').onclick = async (e) => {
    e.target.disabled = true;
    try { const r = await api('/api/rates/refresh', { method: 'POST' }); toast(r.added_days ? `Added ${r.added_days} new day(s) of rates` : 'Already up to date'); window.dispatchEvent(new Event('nexora:data-changed')); rates(el); }
    catch (err) { toast(err.message, 'error'); e.target.disabled = false; }
  };
}
