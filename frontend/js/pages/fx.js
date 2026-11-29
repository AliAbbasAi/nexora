import { api, state, esc, money, full, pct, signedPct, rate, kpi, tabs, chart, lineOpts, axisMoney, legend, shortDate, fmtDate,
  demoTag, modal, toast, confirmDialog, empty, SERIES, STATUS, C, leadGradient } from '../ui.js';

const TABS = [['exposure', '1 · What you hold and owe', '#/fx/exposure'], ['risk', '2 · How much it could cost', '#/fx/risk'],
  ['hedging', '3 · Hedge planner', '#/fx/hedging'], ['forecast', 'Rate outlook', '#/fx/forecast']];

const CATEGORY_LABEL = { receivable: 'Receivable (invoice)', payable: 'Payable (bill)', forecast_receipt: 'Expected receipt', forecast_payment: 'Expected payment', other: 'Other' };

export async function renderFx(view, rest) {
  const tab = rest[0] || 'exposure';
  view.innerHTML = `<div class="page-head"><div><h1>Currency risk</h1>
    <p>Money you will receive or pay in other currencies changes value every day. Work through the three steps: see what you hold, how much it could cost, then plan a hedge</p></div></div>
    ${tabs(TABS, tab)}<div id="fx-body"></div>`;
  const body = view.querySelector('#fx-body');
  const fn = { exposure, risk, forecast, hedging }[tab] || exposure;
  await fn(body, rest.slice(1));
}

const longShort = () => legend([['You will receive or hold it', C.lead], ['You owe it', C.neutralMid]]);

// ------------------------------------------------------------------ exposure
async function exposure(el) {
  const d = await api('/api/fx/exposures');
  const base = d.base;
  const rows = d.rows;
  el.innerHTML = `
    <div class="explain"><b>Why this matters:</b> when a currency you are owed weakens against ${base}, those invoices are worth less to you; when a currency you owe strengthens, your bills cost more. A <b>hedge</b> (a forward contract with your bank) fixes today's rate for part of the amount.</div>
    <div class="grid g-3">
      ${kpi({ label: 'Total amount exposed', value: money(d.totals.abs_net_base || 0, '') + `<small>${base}</small>`, foot: `Across ${rows.length} foreign currencies, valued at today's ECB rates` })}
      ${kpi({ label: 'Hurt if foreign currencies weaken', value: money(d.totals.net_long_base || 0, '') + `<small>${base}</small>`, foot: 'Money you will receive or hold abroad' })}
      ${kpi({ label: 'Hurt if foreign currencies strengthen', value: money(Math.abs(d.totals.net_short_base || 0), '') + `<small>${base}</small>`, foot: 'Money you owe in foreign currencies' })}
    </div>
    <div class="mt"><div class="card"><div class="card-head"><h2>By currency</h2><span class="sub">amounts in each currency · rates of ${fmtDate(d.as_of)}</span></div>
        <div class="card-body" style="padding:0"><div class="table-wrap"><table>
          <thead><tr><th>Currency</th><th class="r">Invoices and plans</th><th class="r">Cash held there</th><th class="r">Hedged</th><th class="r">Still exposed</th><th class="r">In ${base}</th><th class="r">Share hedged</th></tr></thead>
          <tbody>${rows.map((r) => `<tr><td class="mono">${r.currency}</td><td class="r num">${full(r.receivables + r.payables + r.forecast)}</td><td class="r num">${full(r.cash)}</td>
            <td class="r num">${full(r.hedges)}</td><td class="r num">${full(r.net)}</td><td class="r num ${r.net_base < 0 ? 'neg' : ''}">${money(r.net_base)}</td>
            <td class="r"><div class="bar-inline" title="${pct(r.hedge_ratio, 0)} hedged"><span style="width:${r.hedge_ratio * 100}%;background:${C.lead}"></span></div><span class="small muted">${pct(r.hedge_ratio, 0)}</span></td></tr>`).join('')
            || `<tr><td colspan="7" class="empty">No foreign-currency items yet. Add them below or upload the file on Your data.</td></tr>`}</tbody></table></div></div>
        <div class="card-foot">Positive = you will receive or hold the currency; negative = you owe it. Cash held in foreign bank accounts counts too</div></div></div>
    <div class="grid g-2 mt">
      <div class="card"><div class="card-head"><h2>Net position by currency</h2><span class="sub">${base} equivalent</span></div>
        <div class="card-body">${rows.length ? longShort() + '<div class="chart"><canvas id="c-net"></canvas></div>' : '<div class="empty">No exposure</div>'}</div></div>
      <div class="card"><div class="card-head"><h2>Hedges booked</h2><span class="sub">forward contracts with your bank</span>
        <div class="right"><button class="btn sm primary" id="add-hedge">+ Add hedge</button></div></div>
        <div class="card-body" style="padding:0"><div class="table-wrap" style="max-height:420px"><table><thead><tr><th>Ccy</th><th>Direction</th><th class="r">Amount</th><th class="r">Rate</th><th>Maturity</th><th>Counterparty</th><th></th></tr></thead>
        <tbody>${d.hedges.map((h) => `<tr><td>${h.currency}</td><td>${h.amount < 0 ? 'Sell forward' : 'Buy forward'}</td><td class="r num">${full(Math.abs(h.amount))}</td>
          <td class="r num">${h.contract_rate ?? '—'}</td><td class="small">${fmtDate(h.maturity)}</td><td class="small secondary">${esc(h.counterparty)} ${demoTag(h.source)}</td>
          <td><button class="btn sm ghost" data-del-hedge="${h.id}" title="Delete">✕</button></td></tr>`).join('') || '<tr><td colspan="7" class="empty">None yet</td></tr>'}</tbody></table></div></div></div>
    </div>
    <div class="mt"><div class="card"><div class="card-head"><h2>Your foreign-currency items</h2><span class="sub">${d.items.length} items</span>
        <div class="right"><button class="btn sm primary" id="add-exp">+ Add item</button></div></div>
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
  const ccyOptions = state.status.currencies.filter((c) => c !== base).map((c) => `<option>${c}</option>`).join('');
  el.querySelector('#add-exp').onclick = () => modal({
    title: 'Add a foreign-currency item',
    body: `<div class="form-grid">
      <label class="field">Currency<select name="currency">${ccyOptions}</select></label>
      <label class="field">Type<select name="category">${Object.entries(CATEGORY_LABEL).map(([k, v]) => `<option value="${k}">${v}</option>`).join('')}</select></label>
      <label class="field">Amount (in that currency)<input name="amount" type="number" step="any" required placeholder="e.g. 250000"></label>
      <label class="field">Due date<input name="due_date" type="date"></label>
      <label class="field" style="grid-column:1/-1">Description<input name="description" maxlength="255"></label></div>
      <p class="note">Always enter a positive amount; the type tells Jules Intel whether you receive or pay it</p>`,
    actions: [{ label: 'Cancel' }, { label: 'Add item', kind: 'primary', onClick: async (m) => {
      const v = Object.fromEntries([...m.querySelectorAll('[name]')].map((i) => [i.name, i.value]));
      const amt = parseFloat(v.amount);
      if (!amt) throw new Error('Enter an amount');
      const sign = ['payable', 'forecast_payment'].includes(v.category) ? -1 : 1;
      await api('/api/fx/exposures', { method: 'POST', body: { ...v, amount: v.category === 'other' ? amt : sign * Math.abs(amt), due_date: v.due_date || null } });
      toast('Item added'); reload();
    } }],
  });
  el.querySelector('#add-hedge').onclick = () => modal({
    title: 'Add a hedge (forward contract)',
    body: `<div class="form-grid">
      <label class="field">Currency<select name="currency">${ccyOptions}</select></label>
      <label class="field">Direction<select name="dir"><option value="-1">Sell the currency forward (protects money you will receive)</option><option value="1">Buy the currency forward (protects a bill you will pay)</option></select></label>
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
    if (!(await confirmDialog('Delete this item?', 'This removes the item permanently.', 'Delete'))) return;
    await api(`/api/fx/exposures/${b.dataset.delExp}`, { method: 'DELETE' }); toast('Deleted'); reload();
  });
  el.querySelectorAll('[data-del-hedge]').forEach((b) => b.onclick = async () => {
    if (!(await confirmDialog('Delete hedge?', 'This removes the contract permanently.', 'Delete'))) return;
    await api(`/api/fx/hedges/${b.dataset.delHedge}`, { method: 'DELETE' }); toast('Deleted'); reload();
  });
}

// ------------------------------------------------------------------ risk
async function risk(el) {
  const [r, st] = await Promise.all([api('/api/fx/risk'), api('/api/fx/stress', { method: 'POST', body: {} })]);
  if (r.empty) { el.innerHTML = empty('Nothing to measure yet: add foreign-currency items first.', '<a class="btn" href="#/fx/exposure">Add items</a>'); return; }
  const v = r.var, base = r.base;
  const sc = st.scenarios || [];
  const up = sc.find((x) => x.id === 'base_up_10'), down = sc.find((x) => x.id === 'base_down_10'), month = sc.find((x) => x.id === 'hist_worst_20');
  const signed = (x) => `${x >= 0 ? '+' : ''}${money(x)}`;
  el.innerHTML = `
    <div class="explain"><b>How Jules Intel works this out:</b> it takes what you hold and owe today and replays the last ${r.lookback_days} real trading days of ECB exchange-rate moves on it. No guesses, only moves that actually happened.</div>
    <div class="grid g-3">
      <div class="card kpi"><div class="label">On a bad day</div><div class="value num">${money(v.hist_95_1d, '')}<small>${base}</small></div>
        <div class="foot">Losses at least this big happened on 1 trading day in 20</div></div>
      <div class="card kpi"><div class="label">Over a bad two weeks</div><div class="value num">${money(v.hist_95_10d, '')}<small>${base}</small></div>
        <div class="foot">Losses at least this big happened in 1 two-week period in 20</div></div>
      <div class="card kpi"><div class="label">In the worst real month</div><div class="value num neg">${month ? money(Math.abs(month.total_impact), '') : '—'}<small>${base}</small></div>
        <div class="foot">${month ? esc(month.description.replace("Actual ECB moves from", "Rates as they moved from").replace(" applied to today's positions.", "")) : ''}</div></div>
    </div>
    <div class="grid g-2 mt">
      <div class="card"><div class="card-head"><h2>Which currencies drive the risk</h2><span class="sub">share of the bad-day loss</span></div>
        <div class="card-body"><div class="chart short"><canvas id="c-contrib"></canvas></div>
        <p class="note">A grey bar means that currency moves against the others and partly offsets their risk</p></div></div>
      <div class="card"><div class="card-head"><h2>If the ${base} moves 10%</h2><span class="sub">all other currencies together</span></div>
        <div class="card-body"><dl class="stat-list">
          <dt>${base} 10% stronger</dt><dd class="num ${up && up.total_impact < 0 ? 'neg' : 'pos'}">${up ? signed(up.total_impact) : '—'}</dd>
          <dt>${base} 10% weaker</dt><dd class="num ${down && down.total_impact < 0 ? 'neg' : 'pos'}">${down ? signed(down.total_impact) : '—'}</dd></dl>
          <p class="note" style="margin-top:12px">A 10% swing in a year is common for currencies. The hedge planner shows how much a hedge would take out of these numbers</p>
          <a class="btn sm" href="#/fx/hedging">Open the hedge planner</a></div></div>
    </div>
    <details class="mt"><summary>Technical detail for analysts</summary><div class="card mt"><div class="card-body"><dl class="stat-list">
      <dt>Value-at-Risk 95%, 1 day (historical)</dt><dd class="num">${money(v.hist_95_1d)}</dd>
      <dt>Value-at-Risk 99%, 1 day</dt><dd class="num">${money(v.hist_99_1d)}</dd>
      <dt>Expected shortfall 95%, 1 day</dt><dd class="num">${money(v.es_95_1d)}</dd>
      <dt>Value-at-Risk 95%, 10 days</dt><dd class="num">${money(v.hist_95_10d)}</dd>
      <dt>Parametric VaR 95%, 1 day (cross-check)</dt><dd class="num">${money(v.param_95_1d)}</dd>
      <dt>Diversification benefit</dt><dd class="num">${pct(r.diversification_benefit, 0)}</dd>
      <dt>History used</dt><dd>${fmtDate(r.history_from)} – ${fmtDate(r.history_to)}</dd></dl>
      <p class="note" style="margin-top:12px">${esc(r.method_note)}</p></div></div></details>`;
  const pc = r.per_currency;
  chart(el.querySelector('#c-contrib'), {
    type: 'bar',
    data: { labels: pc.map((c) => c.currency), datasets: [{ data: pc.map((c) => c.var95_1d_contribution), backgroundColor: pc.map((c) => c.var95_1d_contribution >= 0 ? C.lead : C.neutralMid), borderSkipped: false, barPercentage: .6 }] },
    options: { indexAxis: 'y', scales: { x: axisMoney(base), y: { grid: { display: false } } }, plugins: { tooltip: { callbacks: { label: (c) => money(c.raw) } } } },
  });
}

// ------------------------------------------------------------------ forecast
async function forecast(el) {
  const ccys = state.status.currencies;
  const saved = JSON.parse(sessionStorage.getItem('nx-fc') || '{"b":"EUR","q":"USD","h":20}');
  el.innerHTML = `<div class="card"><div class="card-body"><div class="form-row">
      <label class="field">Price of 1<select id="fb">${ccys.map((c) => `<option ${c === saved.b ? 'selected' : ''}>${c}</option>`).join('')}</select></label>
      <label class="field">in<select id="fq">${ccys.map((c) => `<option ${c === saved.q ? 'selected' : ''}>${c}</option>`).join('')}</select></label>
      <label class="field">How far ahead<select id="fh">${[[5, '1 week'], [20, '1 month'], [60, '3 months'], [120, '6 months']].map(([v, l]) => `<option value="${v}" ${v === saved.h ? 'selected' : ''}>${l}</option>`).join('')}</select></label>
      <button class="btn primary" id="frun">Show outlook</button>
      <span class="note" style="margin-left:auto;max-width:420px">Useful before a payment is due: where might the rate be by then? Tested against real history every time</span>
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
    <div class="card"><div class="card-body">
      <div class="small muted">${esc(f.meaning)} · last ECB rate ${rate(f.last_rate)} on ${fmtDate(f.last_date)}</div>
      <div class="hero-figure">${rate(fc.lo80.at(-1))} – ${rate(fc.hi80.at(-1))}</div>
      <p class="secondary" style="margin:0">In ${f.horizon_days} business days the rate is likely (80% chance) to be in this range. A wider 95% range is ${rate(fc.lo95.at(-1))} – ${rate(fc.hi95.at(-1))}.</p>
      <p class="note" style="margin:8px 0 0">${fc.model === 'naive' ? 'No model predicted the direction better than "no change", so the range is centred on today\'s rate. Treat the range, not a single number, as the answer' : esc(bt.chosen_reason)}</p>
    </div></div>
    <div class="grid mt">
      <div class="card"><div class="card-head"><h2>${f.pair}: history and forecast</h2><span class="sub">${esc(f.meaning)}</span></div>
        <div class="card-body">${legend([['ECB history', C.neutralLight, 'line'], ['Forecast centre', C.lead, 'line'], ['80% range', 'rgba(111,163,248,.30)'], ['95% range', 'rgba(111,163,248,.12)']])}
        <div class="chart tall"><canvas id="c-fc"></canvas></div></div></div>
      <details><summary>How reliable is this? (back-test on ${bt.origins} past dates)</summary><div class="card mt"><div class="card-head"><h2>Back-test results</h2><span class="sub">${bt.origins} past forecasts, ${bt.horizon}-day horizon</span></div>
        <div class="card-body" style="padding:0"><table><thead><tr><th>Model</th><th class="r">Avg error</th><th class="r">vs no-change</th><th class="r">Direction right</th></tr></thead>
        <tbody>${bt.results.map((r) => `<tr ${r.model === fc.model ? 'style="background:rgba(25,158,112,.08)"' : ''}><td>${esc(r.label)}${r.model === fc.model ? ' <span class="badge good">used</span>' : ''}</td>
          <td class="r num">${rate(r.mae)}</td><td class="r num ${r.skill_vs_naive > 0 ? 'pos' : r.skill_vs_naive < 0 ? 'neg' : ''}">${r.model === 'naive' ? 'benchmark' : signedPct(r.skill_vs_naive, 1)}</td>
          <td class="r num">${r.direction_hit_rate === null ? '—' : pct(r.direction_hit_rate, 0)}</td></tr>`).join('')}</tbody></table>
        <div class="card-body"><div class="callout ${fc.model === 'naive' ? 'warn' : 'good'}">${esc(bt.chosen_reason)}</div>
        <p class="note">80% range accuracy in back-test: the actual rate landed inside the 80% band <b>${pct(bt.band80_coverage, 0)}</b> of the time (ideal ≈ 80%).
          Exchange rates are notoriously hard to predict; treat the range, not the centre line, as the main output. "Direction right" near 50% means no better than a coin flip.</p></div></div></details></div>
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

// ------------------------------------------------------------------ hedging
async function hedging(el) {
  const ex = await api('/api/fx/exposures');
  const rows = ex.rows.filter((r) => Math.abs(r.net_base) > 0);
  if (!rows.length) { el.innerHTML = empty('No foreign-currency exposure to hedge.', '<a class="btn" href="#/fx/exposure">Add exposure</a>'); return; }
  el.innerHTML = `
    <div class="explain"><b>How to use this:</b> move a slider to hedge part of a currency (on top of hedges already booked), then press <b>Simulate</b>. Jules Intel runs 5,000 possible futures built from real past rate moves and shows how much the worst outcomes shrink.</div>
    <div class="grid g-1-2">
      <div class="card"><div class="card-head"><h2>Your hedge plan</h2></div>
        <div class="card-body">
          <label class="field">Period<select id="hz">${[[21, '1 month'], [63, '3 months'], [126, '6 months'], [252, '12 months']].map(([v, l]) => `<option value="${v}" ${v === 63 ? 'selected' : ''}>${l}</option>`).join('')}</select></label>
          <div class="slider-row small muted" style="margin-top:12px;grid-template-columns:48px 1fr 44px 64px"><span>Ccy</span><span>Share to hedge</span><span></span><span>Cost %/yr</span></div>
          ${rows.map((r) => `<div class="slider-row" style="grid-template-columns:48px 1fr 44px 64px"><b title="net ${money(r.net_base)}">${r.currency}</b>
            <input type="range" min="0" max="100" step="5" value="0" data-hr="${r.currency}" aria-label="${r.currency} hedge ratio">
            <span class="num small" data-hv="${r.currency}">0%</span>
            <input type="number" step="0.1" value="0" data-carry="${r.currency}" title="Annual cost of hedging (forward points). Ask your bank; 0 if unknown."></div>`).join('')}
          <div class="form-row mt"><button class="btn primary" id="hrun">Simulate</button>
            <button class="btn ghost" id="h50">All 50%</button><button class="btn ghost" id="h0">Clear</button></div>
          <p class="note">Cost: what your bank charges per year to hedge that currency (its "forward points"). Leave 0 if you don't know it yet</p>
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

