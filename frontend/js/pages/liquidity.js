import { api, state, esc, money, full, pct, signedPct, kpi, tabs, chart, lineOpts, axisMoney, legend, shortDate, fmtDate,
  demoTag, modal, toast, confirmDialog, empty, SERIES, STATUS, C, leadGradient } from '../ui.js';

const TABS = [['positions', 'Cash today', '#/liquidity/positions'], ['forecast', 'Next 13 weeks', '#/liquidity/forecast'],
  ['scenarios', 'What if…', '#/liquidity/scenarios'], ['scheduled', 'Known future payments', '#/liquidity/scheduled']];

export async function renderLiquidity(view, rest) {
  const tab = rest[0] || 'positions';
  view.innerHTML = `<div class="page-head"><div><h1>Cash outlook</h1>
    <p>How much cash each country office has today, whether any account will run short in the next 13 weeks, and what happens if customers pay late or costs rise</p></div></div>
    ${tabs(TABS, tab)}<div id="liq-body"></div>`;
  const body = view.querySelector('#liq-body');
  await ({ positions, forecast, scenarios, scheduled }[tab] || positions)(body);
}

// ------------------------------------------------------------------ positions
async function positions(el) {
  const [p, h] = await Promise.all([api('/api/liquidity/positions'), api('/api/liquidity/history?days=180')]);
  if (p.empty) { el.innerHTML = empty('No bank accounts yet.', '<a class="btn" href="#/liquidity/scheduled">Add an account</a> <a class="btn" href="#/data">Import CSV</a>'); return; }
  const base = p.base;
  const below = p.accounts.filter((a) => a.below_minimum);
  const foreign = p.by_currency.filter((c) => c.currency !== base).reduce((s, c) => s + c.balance_base, 0);
  const ccys = p.by_currency.map((c) => c.currency);
  el.innerHTML = `
    <div class="grid g-4">
      ${kpi({ label: 'Total cash', value: money(p.total_base, '') + `<small>${base}</small>`, foot: `${p.accounts.length} accounts · rates ${fmtDate(p.as_of_rates)}` })}
      ${kpi({ label: 'Held in foreign currency', value: pct(foreign / p.total_base, 0), foot: money(foreign), color: SERIES[2] })}
      ${kpi({ label: 'Largest bank exposure', value: pct(p.by_bank[0]?.share || 0, 0), foot: esc(p.by_bank[0]?.bank || ''), color: SERIES[3] })}
      ${kpi({ label: 'Accounts below minimum', value: below.length, foot: below.map((a) => esc(a.name)).join(', ') || 'All above minimum', color: below.length ? STATUS.critical : STATUS.good })}
    </div>
    <div class="grid g-2-1 mt">
      <div class="card"><div class="card-head"><h2>Group cash</h2><span class="sub">${base} · last 180 days</span></div>
        <div class="card-body"><div class="chart"><canvas id="c-h"></canvas></div>
        <p class="note">${esc(h.note)}</p></div></div>
      <div class="card"><div class="card-head"><h2>By currency</h2></div><div class="card-body" style="padding:0"><table>
        <thead><tr><th>Ccy</th><th class="r">Local</th><th class="r">${base}</th><th class="r">Share</th></tr></thead>
        <tbody>${p.by_currency.map((c, i) => `<tr><td class="mono">${c.currency}</td>
          <td class="r num">${money(c.balance, '')}</td><td class="r num">${money(c.balance_base, '')}</td><td class="r num">${pct(c.share)}</td></tr>`).join('')}</tbody></table>
        <div class="card-body"><h3 style="margin-bottom:8px">By bank</h3>${p.by_bank.map((b) => `<div style="margin:6px 0"><div class="small" style="display:flex"><span>${esc(b.bank) || '—'}</span><span class="muted" style="margin-left:auto">${pct(b.share, 0)}</span></div>
          <div class="bar-inline"><span style="width:${b.share * 100}%;background:${C.neutralLight}"></span></div></div>`).join('')}</div></div></div>
    </div>
    <div class="card mt"><div class="card-head"><h2>Bank accounts</h2></div><div class="card-body" style="padding:0"><div class="table-wrap"><table>
      <thead><tr><th>Account</th><th>Bank</th><th>Ccy</th><th class="r">Balance</th><th class="r">${base}</th><th class="r">Minimum</th><th>Last activity</th><th>Status</th><th></th></tr></thead>
      <tbody>${p.accounts.map((a) => `<tr><td><b>${esc(a.name)}</b> ${demoTag(a.source)}</td><td class="secondary">${esc(a.bank)}</td><td>${a.currency}</td>
        <td class="r num">${full(a.balance)}</td><td class="r num">${money(a.balance_base, '')}</td><td class="r num">${full(a.min_balance)}</td>
        <td class="small">${fmtDate(a.last_activity)}</td><td>${a.below_minimum ? '<span class="badge critical">Below minimum</span>' : '<span class="badge good">OK</span>'}</td>
        <td><button class="btn sm ghost" data-min="${a.account_id}" data-cur="${a.min_balance}" data-name="${esc(a.name)}">Set minimum</button></td></tr>`).join('')}</tbody></table></div></div></div>`;

  const idx = h.dates;
  chart(el.querySelector('#c-h'), {
    type: 'line',
    data: { labels: idx.map(shortDate), datasets: [{ label: 'Group cash', data: h.total_base, borderColor: C.lead, backgroundColor: (ctx) => leadGradient(ctx, 0.2), fill: 'start', cubicInterpolationMode: 'monotone' }] },
    options: lineOpts({ scales: { x: { grid: { display: false }, ticks: { maxTicksLimit: 7, maxRotation: 0 } }, y: axisMoney(base) },
      plugins: { tooltip: { callbacks: { label: (c) => `Group cash: ${money(c.raw)}`, afterLabel: (c) => ccys.map((k) => `${k}  ${money(h.by_currency[k][c.dataIndex])}`) } } } }),
  });
  el.querySelectorAll('[data-min]').forEach((b) => b.onclick = () => modal({
    title: `Minimum balance · ${b.dataset.name}`,
    body: '<label class="field">Minimum balance (account currency)<input name="v" type="number" step="any" value="' + b.dataset.cur + '"></label>',
    actions: [{ label: 'Cancel' }, { label: 'Save', kind: 'primary', onClick: async (m) => {
      await api(`/api/liquidity/accounts/${b.dataset.min}/min-balance`, { method: 'POST', body: { min_balance: parseFloat(m.querySelector('[name=v]').value) || 0 } });
      toast('Minimum balance saved'); positions(el);
    } }],
  }));
}

// ------------------------------------------------------------------ forecast
function forecastChart(canvas, f, scen) {
  const b = f.baseline, base = f.base;
  const ds = [
    { label: '80% high', data: b.hi80, borderWidth: 0, backgroundColor: scen ? 'rgba(138,145,163,.10)' : C.leadFaint, fill: '+1' },
    { label: '80% low', data: b.lo80, borderWidth: 0, fill: false },
    { label: 'Baseline forecast', data: b.total, borderColor: scen ? C.neutralLight : C.lead, borderWidth: scen ? 1.5 : 2, cubicInterpolationMode: 'monotone',
      ...(scen ? {} : { backgroundColor: (ctx) => leadGradient(ctx, 0.16), fill: 'start' }) },
  ];
  if (scen) ds.push({ label: 'Scenario', data: scen.total, borderColor: C.lead, cubicInterpolationMode: 'monotone' });
  return chart(canvas, {
    type: 'line',
    data: { labels: f.dates.map(shortDate), datasets: ds },
    options: lineOpts({ scales: { x: { grid: { display: false }, ticks: { maxTicksLimit: 9, maxRotation: 0 } }, y: axisMoney(base) },
      plugins: { tooltip: { callbacks: { label: (c) => `${c.dataset.label}: ${money(c.raw)}` } } } }),
  });
}

async function forecast(el) {
  const f = await api('/api/liquidity/forecast?horizon=91');
  if (f.empty) { el.innerHTML = empty(f.message, '<a class="btn" href="#/data">Import data</a>'); return; }
  const b = f.baseline, base = f.base, bt = f.backtest;
  const change = b.end_balance - f.start_balance_base;
  el.innerHTML = `
    <div class="explain"><b>How this is built:</b> payments you already know about (payroll, tax, contracts) are used exactly; everything else is projected from your last 13 weeks of bank activity. The shaded band shows how far reality could reasonably drift.</div>
    <div class="grid g-4">
      ${kpi({ label: 'Cash today', value: money(f.start_balance_base, '') + `<small>${base}</small>` })}
      ${kpi({ label: 'In 13 weeks', value: money(b.end_balance, '') + `<small>${base}</small>`, foot: `${change >= 0 ? '+' : ''}${money(change)}`, color: change >= 0 ? STATUS.good : STATUS.serious })}
      ${kpi({ label: 'Lowest projected point', value: money(b.min_balance, '') + `<small>${base}</small>`, foot: `${fmtDate(b.min_date)} · pessimistic ${money(b.lo80_min)}`, color: SERIES[3] })}
      ${kpi({ label: 'Minimum-balance breaches', value: b.account_breaches.length, foot: b.buffer_breach_date ? `Group buffer breached ${fmtDate(b.buffer_breach_date)}` : (b.runway_days ? `Runway ≈ ${Math.round(b.runway_days)} days at forecast burn` : 'Net cash generative'), color: b.account_breaches.length ? STATUS.critical : STATUS.good })}
    </div>
    <div class="card mt"><div class="card-head"><h2>Projected group cash</h2><span class="sub">${base} · daily, next 13 weeks</span></div>
      <div class="card-body">${legend([['Baseline forecast', C.lead, 'line'], ['80% range', C.leadFill]])}<div class="chart tall"><canvas id="c-f"></canvas></div></div></div>
    <div class="grid g-2 mt">
      <div class="card"><div class="card-head"><h2>Weekly inflows and outflows</h2><span class="sub">${base}</span></div>
        <div class="card-body">${legend([['Inflows', C.neutralLight], ['Outflows', C.neutralMid]])}<div class="chart"><canvas id="c-w"></canvas></div></div></div>
      <div class="card"><div class="card-head"><h2>Account alerts</h2></div><div class="card-body">
        ${b.account_breaches.length ? b.account_breaches.map((x) => `<div class="callout bad" style="margin-bottom:8px"><b>${esc(x.account)}</b> (${x.currency}) projected below its minimum of ${full(x.min_balance)} from <b>${fmtDate(x.date)}</b>; lowest ${full(x.projected_low)} ${x.currency}.</div>`).join('')
          : '<div class="callout good">No account is projected to fall below its minimum balance.</div>'}
        <h3 style="margin:16px 0 6px">Forecast accuracy check</h3>
        ${bt ? `<div class="callout ${bt.skill_vs_flat > 0 ? 'good' : 'warn'}">Over ${esc(bt.window)}, the statistical model's average cumulative error was <b>${money(bt.mae_model)}</b>
          versus <b>${money(bt.mae_flat)}</b> for a naive "no change" forecast (${bt.skill_vs_flat > 0 ? `${pct(bt.skill_vs_flat, 0)} better` : `${pct(-bt.skill_vs_flat, 0)} worse`}).</div>
          <div class="chart short mt"><canvas id="c-bt"></canvas></div><p class="note">${esc(bt.note)}</p>` : '<p class="note">Not enough history yet for a back-test (needs about 2 months of booked cash flows).</p>'}
      </div></div>
    </div>
    <details class="mt"><summary>How this forecast is built</summary><div class="card mt"><div class="card-body note">${esc(f.method.note)}
      <table class="mt"><thead><tr><th>Account</th><th>From your scheduled items</th><th>Projected statistically</th></tr></thead>
      <tbody>${f.method.accounts.map((a) => `<tr><td>${esc(a.name)} (${a.currency})</td><td>${a.scheduled.map(esc).join(', ') || '—'}</td><td>${a.statistical.map(esc).join(', ') || '—'}</td></tr>`).join('')}</tbody></table></div></div></details>`;
  forecastChart(el.querySelector('#c-f'), f);
  chart(el.querySelector('#c-w'), {
    type: 'bar',
    data: { labels: b.weekly.weeks.map((w) => 'w/c ' + shortDate(w)), datasets: [
      { label: 'Inflows', data: b.weekly.inflows, backgroundColor: C.neutralLight, barPercentage: .8, categoryPercentage: .7 },
      { label: 'Outflows', data: b.weekly.outflows, backgroundColor: C.neutralMid, barPercentage: .8, categoryPercentage: .7 }] },
    options: { interaction: { mode: 'index', intersect: false }, scales: { x: { grid: { display: false }, ticks: { maxRotation: 0, autoSkip: true, maxTicksLimit: 7 } }, y: axisMoney(base) },
      plugins: { tooltip: { callbacks: { label: (c) => `${c.dataset.label}: ${money(c.raw)}` } } } },
  });
  if (bt) {
    chart(el.querySelector('#c-bt'), {
      type: 'line',
      data: { labels: bt.dates.map(shortDate), datasets: [
        { label: 'Model', data: bt.forecast_cum, borderColor: C.lead },
        { label: 'Actual', data: bt.actual_cum, borderColor: C.neutralLight, borderWidth: 1.5 }] },
      options: lineOpts({ scales: { x: { grid: { display: false }, ticks: { maxTicksLimit: 5, maxRotation: 0 } }, y: axisMoney(base) },
        plugins: { legend: { display: true, labels: { boxWidth: 12, boxHeight: 2 } }, tooltip: { callbacks: { label: (c) => `${c.dataset.label}: ${money(c.raw)}` } } } }),
    });
  }
}

// ------------------------------------------------------------------ scenarios
const PRESETS = {
  slow: { receipt_delay_days: 15, receipts_pct: 0, payments_pct: 0, one_off_amount: 0, fx_shock_pct: 0 },
  recession: { receipt_delay_days: 10, receipts_pct: -20, payments_pct: 0, one_off_amount: 0, fx_shock_pct: 0 },
  inflation: { receipt_delay_days: 0, receipts_pct: 0, payments_pct: 12, one_off_amount: 0, fx_shock_pct: 0 },
  fx: { receipt_delay_days: 0, receipts_pct: 0, payments_pct: 0, one_off_amount: 0, fx_shock_pct: 10 },
};

async function scenarios(el) {
  const fields = [
    ['receipts_pct', 'Customer receipts change (%)', -50, 50, 1],
    ['payments_pct', 'Payments change (%)', -30, 50, 1],
    ['receipt_delay_days', 'Customers pay later by (days)', 0, 60, 1],
    ['fx_shock_pct', `${state.base} strengthens by (%)`, -20, 20, 1],
  ];
  el.innerHTML = `<div class="grid g-1-2">
    <div class="card"><div class="card-head"><h2>Scenario inputs</h2></div><div class="card-body">
      <p class="note" style="margin-top:0">Pick a ready-made situation or set your own, then compare it with the normal forecast</p>
      <div class="form-row" style="margin-bottom:10px"><span class="small muted">Try:</span>
        <button class="btn sm" data-p="slow">Slow collections</button><button class="btn sm" data-p="recession">Demand shock</button>
        <button class="btn sm" data-p="inflation">Cost inflation</button><button class="btn sm" data-p="fx">FX shock</button></div>
      ${fields.map(([k, l, mn, mx, st]) => `<label class="field" style="margin-top:10px">${l} <span class="num" data-out="${k}">0</span>
        <input type="range" name="${k}" min="${mn}" max="${mx}" step="${st}" value="0"></label>`).join('')}
      <div class="form-grid mt"><label class="field">One-off outflow (${state.base})<input name="one_off_amount" type="number" step="any" value="0"></label>
        <label class="field">On date<input name="one_off_date" type="date"></label></div>
      <div class="form-row mt"><button class="btn primary" id="srun">Run scenario</button><button class="btn ghost" id="sreset">Reset</button></div>
    </div></div>
    <div id="sout"><div class="card"><div class="empty">Choose inputs or a preset, then <b>Run scenario</b>.</div></div></div></div>`;
  const inputs = el.querySelectorAll('[name]');
  const sync = () => el.querySelectorAll('input[type=range]').forEach((r) => { el.querySelector(`[data-out="${r.name}"]`).textContent = r.value; });
  el.querySelectorAll('input[type=range]').forEach((r) => r.oninput = sync);
  const set = (vals) => { inputs.forEach((i) => { if (i.name in vals) i.value = vals[i.name]; }); sync(); };
  el.querySelectorAll('[data-p]').forEach((b) => b.onclick = () => { set(PRESETS[b.dataset.p]); run(); });
  el.querySelector('#sreset').onclick = () => { set({ receipts_pct: 0, payments_pct: 0, receipt_delay_days: 0, fx_shock_pct: 0, one_off_amount: 0 }); el.querySelector('[name=one_off_date]').value = ''; };
  const run = async () => {
    const body = {};
    inputs.forEach((i) => { body[i.name] = i.type === 'date' ? (i.value || null) : parseFloat(i.value) || 0; });
    const out = el.querySelector('#sout');
    out.innerHTML = '<div class="card"><div class="loading"><div class="spinner"></div></div></div>';
    try {
      const f = await api('/api/liquidity/scenario', { method: 'POST', body });
      if (f.empty) { out.innerHTML = empty(f.message); return; }
      const b = f.baseline, s = f.scenario;
      out.innerHTML = `<div class="grid g-3">
          ${kpi({ label: 'End balance', value: money(s.end_balance, '') + `<small>${f.base}</small>`, foot: `${money(s.end_balance - b.end_balance)} vs baseline`, color: SERIES[1] })}
          ${kpi({ label: 'Lowest point', value: money(s.min_balance, '') + `<small>${f.base}</small>`, foot: `${fmtDate(s.min_date)} · baseline ${money(b.min_balance)}`, color: SERIES[3] })}
          ${kpi({ label: 'Account breaches', value: s.account_breaches.length, foot: `baseline ${b.account_breaches.length}`, color: s.account_breaches.length > b.account_breaches.length ? STATUS.critical : STATUS.good })}</div>
        <div class="card mt"><div class="card-head"><h2>Baseline vs scenario</h2></div><div class="card-body">
          ${legend([['Scenario', C.lead, 'line'], ['Baseline', C.neutralLight, 'line'], ['Baseline 80% range', 'rgba(138,145,163,.25)']])}<div class="chart tall"><canvas id="c-s"></canvas></div>
          ${s.account_breaches.length ? `<div class="mt">${s.account_breaches.map((x) => `<div class="callout bad" style="margin-bottom:6px"><b>${esc(x.account)}</b> below minimum from ${fmtDate(x.date)}</div>`).join('')}</div>` : ''}
          ${s.buffer_breach_date ? `<div class="callout bad mt">Group buffer breached on ${fmtDate(s.buffer_breach_date)}</div>` : ''}</div></div>`;
      forecastChart(out.querySelector('#c-s'), f, s);
    } catch (e) { out.innerHTML = `<div class="callout bad">${esc(e.message)}</div>`; }
  };
  el.querySelector('#srun').onclick = run;
}

// ------------------------------------------------------------------ scheduled
async function scheduled(el) {
  const [s, p] = await Promise.all([api('/api/liquidity/scheduled'), api('/api/liquidity/positions')]);
  const accounts = p.empty ? [] : p.accounts;
  el.innerHTML = `<div class="grid g-2-1">
    <div class="card"><div class="card-head"><h2>Scheduled future cash flows</h2><span class="sub">${s.items.length} items · used exactly in the forecast</span>
      <div class="right"><button class="btn sm primary" id="add-flow" ${accounts.length ? '' : 'disabled'}>+ Add item</button></div></div>
      <div class="card-body" style="padding:0"><div class="table-wrap"><table><thead><tr><th>Date</th><th>Account</th><th>Category</th><th>Description</th><th class="r">Amount</th><th></th></tr></thead>
      <tbody>${s.items.map((f) => `<tr><td class="small">${fmtDate(f.date)}</td><td>${esc(f.account)}</td><td class="small">${esc(f.category)}</td><td class="small secondary">${esc(f.description)} ${demoTag(f.source)}</td>
        <td class="r num ${f.amount < 0 ? 'neg' : 'pos'}">${full(f.amount)} ${f.currency}</td><td><button class="btn sm ghost" data-del="${f.id}">✕</button></td></tr>`).join('')
        || '<tr><td colspan="6" class="empty">No scheduled items. Add payroll, tax, loan repayments or large known receipts.</td></tr>'}</tbody></table></div></div></div>
    <div class="card"><div class="card-head"><h2>Bank accounts</h2><div class="right"><button class="btn sm primary" id="add-acct">+ Add account</button></div></div>
      <div class="card-body" style="padding:0"><table><tbody>${accounts.map((a) => `<tr><td><b>${esc(a.name)}</b><div class="small muted">${esc(a.bank)} · ${a.currency}</div></td>
        <td class="r num">${full(a.balance)}</td><td><button class="btn sm ghost" data-del-acct="${a.account_id}" data-name="${esc(a.name)}">✕</button></td></tr>`).join('') || '<tr><td class="empty">No accounts</td></tr>'}</tbody></table></div></div>
  </div>`;
  const reload = () => scheduled(el);
  const addFlow = el.querySelector('#add-flow');
  if (addFlow) addFlow.onclick = () => modal({
    title: 'Add scheduled cash flow',
    body: `<div class="form-grid"><label class="field">Account<select name="account_id">${accounts.map((a) => `<option value="${a.account_id}">${esc(a.name)} (${a.currency})</option>`).join('')}</select></label>
      <label class="field">Date<input name="date" type="date" required></label>
      <label class="field">Direction<select name="dir"><option value="-1">Outflow (payment)</option><option value="1">Inflow (receipt)</option></select></label>
      <label class="field">Amount (account currency)<input name="amount" type="number" step="any" min="0"></label>
      <label class="field">Category<select name="category">${['payroll', 'tax', 'debt_service', 'capex', 'intercompany', 'customer_receipts', 'supplier_payments', 'dividend', 'other'].map((c) => `<option>${c}</option>`).join('')}</select></label>
      <label class="field">Description<input name="description"></label></div>
      <p class="note">Tip: once a category has scheduled items for an account, Jules Intel stops projecting that category statistically for that account, to avoid double counting.</p>`,
    actions: [{ label: 'Cancel' }, { label: 'Add', kind: 'primary', onClick: async (m) => {
      const v = Object.fromEntries([...m.querySelectorAll('[name]')].map((i) => [i.name, i.value]));
      if (!v.date || !parseFloat(v.amount)) throw new Error('Date and amount are required');
      await api('/api/liquidity/flows', { method: 'POST', body: { account_id: +v.account_id, date: v.date, amount: Math.abs(parseFloat(v.amount)) * +v.dir, category: v.category, description: v.description, is_scheduled: true } });
      toast('Scheduled item added'); reload();
    } }],
  });
  el.querySelector('#add-acct').onclick = () => modal({
    title: 'Add bank account',
    body: `<div class="form-grid"><label class="field">Name<input name="name" required></label><label class="field">Bank<input name="bank"></label>
      <label class="field">Currency<select name="currency">${state.status.currencies.map((c) => `<option ${c === state.base ? 'selected' : ''}>${c}</option>`).join('')}</select></label>
      <label class="field">Balance<input name="opening_balance" type="number" step="any"></label>
      <label class="field">Balance date<input name="opening_date" type="date" value="${new Date().toISOString().slice(0, 10)}"></label>
      <label class="field">Minimum balance<input name="min_balance" type="number" step="any" value="0"></label></div>`,
    actions: [{ label: 'Cancel' }, { label: 'Add account', kind: 'primary', onClick: async (m) => {
      const v = Object.fromEntries([...m.querySelectorAll('[name]')].map((i) => [i.name, i.value]));
      if (!v.name || v.opening_balance === '') throw new Error('Name and balance are required');
      await api('/api/liquidity/accounts', { method: 'POST', body: { ...v, opening_balance: parseFloat(v.opening_balance), min_balance: parseFloat(v.min_balance) || 0 } });
      toast('Account added'); window.dispatchEvent(new Event('nexora:data-changed')); reload();
    } }],
  });
  el.querySelectorAll('[data-del]').forEach((b) => b.onclick = async () => {
    if (!(await confirmDialog('Delete scheduled item?', 'It will be removed from the forecast.', 'Delete'))) return;
    await api(`/api/liquidity/flows/${b.dataset.del}`, { method: 'DELETE' }); toast('Deleted'); reload();
  });
  el.querySelectorAll('[data-del-acct]').forEach((b) => b.onclick = async () => {
    if (!(await confirmDialog(`Delete ${b.dataset.name}?`, 'The account and all of its cash flows will be permanently deleted.', 'Delete account'))) return;
    await api(`/api/liquidity/accounts/${b.dataset.delAcct}`, { method: 'DELETE' }); toast('Account deleted'); window.dispatchEvent(new Event('nexora:data-changed')); reload();
  });
}
