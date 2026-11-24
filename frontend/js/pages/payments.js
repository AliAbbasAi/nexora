import { api, state, esc, money, full, pct, kpi, tabs, chart, axisMoney, legend, fmtDate, riskBadge, scoreChip, statusBadge,
  demoTag, modal, toast, empty, download, SERIES, STATUS, C } from '../ui.js';

const TABS = [['alerts', 'Review queue', '#/payments/alerts'], ['duplicates', 'Duplicate invoices', '#/payments/duplicates'],
  ['suppliers', 'Supplier risk', '#/payments/suppliers'], ['analytics', 'Overview', '#/payments/analytics']];

let ctxRef = null;

export async function renderPayments(view, rest, ctx) {
  ctxRef = ctx;
  const tab = rest[0] || 'alerts';
  const s = await api('/api/payments/summary');
  view.innerHTML = `<div class="page-head"><div><h1>Payment Intelligence</h1>
    <p>Every payment is scored 0–100 by control rules plus a machine-learning anomaly model trained on your own payment history. Each flag comes with the exact reasons.</p></div>
    <div class="actions"><button class="btn" id="export">Export flagged (CSV)</button></div></div>
    ${s.empty ? '' : `<div class="grid g-4" style="margin-bottom:18px">
      ${kpi({ label: 'Open high-risk', value: s.open_high, foot: `${s.open_medium} medium-risk open`, color: STATUS.critical })}
      ${kpi({ label: 'Possible duplicates', value: s.duplicate_pairs, foot: `${money(s.duplicate_value_base)} potentially recoverable`, color: STATUS.warning })}
      ${kpi({ label: 'Payments analysed', value: full(s.payments), foot: `${money(s.total_base)} · ${fmtDate(s.date_from)} – ${fmtDate(s.date_to)}` })}
      ${kpi({ label: 'Review outcomes', value: `${s.cleared} <small>cleared</small>`, foot: `${s.confirmed_issues} confirmed issue(s)`, color: STATUS.good })}
    </div>`}
    ${tabs(TABS, tab)}<div id="pay-body"></div>`;
  view.querySelector('#export').onclick = () => download('/api/payments/export.csv?level=flagged');
  const body = view.querySelector('#pay-body');
  if (s.empty) { body.innerHTML = empty('No payments yet. Import a payments CSV or load demo data.', '<a class="btn" href="#/data">Go to Data Sources</a>'); return; }
  const fn = { alerts, duplicates, suppliers, analytics }[tab] || alerts;
  await fn(body, rest.slice(1), s);
}

// ------------------------------------------------------------------ review queue
const filters = { level: 'flagged', status: 'open', q: '' };

async function alerts(el, rest) {
  el.innerHTML = `<div class="toolbar">
      <div class="seg" id="f-level">${[['flagged', 'Flagged'], ['high', 'High'], ['medium', 'Medium'], ['all', 'All payments']].map(([v, l]) => `<button data-v="${v}" class="${filters.level === v ? 'active' : ''}">${l}</button>`).join('')}</div>
      <div class="seg" id="f-status">${[['open', 'Open'], ['cleared', 'Cleared'], ['confirmed_issue', 'Confirmed'], ['all', 'Any status']].map(([v, l]) => `<button data-v="${v}" class="${filters.status === v ? 'active' : ''}">${l}</button>`).join('')}</div>
      <input class="grow" id="f-q" placeholder="Search supplier, invoice or description…" value="${esc(filters.q)}">
    </div><div class="card"><div id="list"></div></div>`;
  const load = async () => {
    const box = el.querySelector('#list');
    const d = await api(`/api/payments/list?level=${filters.level}&status=${filters.status}&q=${encodeURIComponent(filters.q)}&limit=300`);
    box.innerHTML = `<div class="table-wrap"><table><thead><tr><th>Score</th><th>Level</th><th>Supplier</th><th>Invoice</th><th>Paid</th><th class="r">Amount</th><th class="r">${d.base}</th><th>Top reasons</th><th>Status</th></tr></thead>
      <tbody>${d.items.map((p) => `<tr class="clickable" data-id="${p.id}"><td>${scoreChip(p.risk_score)}</td><td>${riskBadge(p.risk_level)}</td>
        <td>${esc(p.supplier)} ${demoTag(p.source)}</td><td class="mono">${esc(p.invoice_number)}</td><td class="small">${fmtDate(p.payment_date)}</td>
        <td class="r num">${full(p.amount, 2)} ${p.currency}</td><td class="r num">${money(p.amount_base, '')}</td>
        <td class="small secondary" style="max-width:360px">${esc(p.reasons.slice(0, 2).join(' · ') || '—')}</td><td>${statusBadge(p.review_status)}</td></tr>`).join('')
        || '<tr><td colspan="9" class="empty">Nothing matches these filters.</td></tr>'}</tbody></table></div>
      <div class="card-foot">${d.total > d.items.length ? `Showing ${d.items.length} of ${d.total}` : `${d.total} payment(s)`} · click a row to review</div>`;
    box.querySelectorAll('tr[data-id]').forEach((tr) => tr.onclick = () => openPayment(parseInt(tr.dataset.id, 10), d.items.find((x) => x.id === +tr.dataset.id), load));
  };
  el.querySelectorAll('#f-level button').forEach((b) => b.onclick = () => { filters.level = b.dataset.v; alerts(el); });
  el.querySelectorAll('#f-status button').forEach((b) => b.onclick = () => { filters.status = b.dataset.v; alerts(el); });
  let t;
  el.querySelector('#f-q').oninput = (e) => { clearTimeout(t); t = setTimeout(() => { filters.q = e.target.value; load(); }, 250); };
  await load();
  if (rest[0]) {
    const id = parseInt(rest[0], 10);
    const d = await api(`/api/payments/list?level=all&status=all&limit=5000`);
    const p = d.items.find((x) => x.id === id);
    if (p) openPayment(id, p, load);
  }
}

function openPayment(id, p, reload) {
  const mismatch = p.master_account && p.paid_to_account && p.master_account !== p.paid_to_account;
  modal({
    title: `Payment #${p.id} · ${esc(p.supplier)}`,
    body: `<div class="score-hero"><div><div class="small muted">Risk score</div>
        <div class="score-figure ${p.risk_level}">${p.risk_score}<span>/100</span></div></div>
        <div class="score-meta">${riskBadge(p.risk_level)} ${statusBadge(p.review_status)} ${demoTag(p.source)}</div></div>
      <div class="score-track"><span class="${p.risk_level}" style="width:${p.risk_score}%"></span><i style="left:35%"></i><i style="left:60%"></i></div>
      <dl class="stat-list">
        <dt>Amount</dt><dd class="num">${full(p.amount, 2)} ${p.currency} <span class="muted">(${money(p.amount_base)})</span></dd>
        <dt>Invoice</dt><dd class="mono">${esc(p.invoice_number) || '—'} · ${fmtDate(p.invoice_date)}</dd>
        <dt>Payment date</dt><dd>${fmtDate(p.payment_date)}</dd>
        <dt>Paid to account</dt><dd class="mono ${mismatch ? 'neg' : ''}">${esc(p.paid_to_account) || '—'}</dd>
        <dt>Supplier master account</dt><dd class="mono">${esc(p.master_account) || '—'}</dd>
        <dt>ML anomaly percentile</dt><dd>${pct(p.ml_percentile, 0)}</dd>
      </dl>
      <h3 style="margin-top:16px">Why it was scored this way</h3>
      ${p.reasons.length ? `<ul class="reasons">${p.reasons.map((r) => `<li>${esc(r)}</li>`).join('')}</ul>` : '<p class="muted small">No risk indicators.</p>'}
      <label class="field" style="margin-top:14px">Review note<textarea name="note" rows="3" placeholder="What did you check? e.g. called supplier on known number">${esc(p.review_note)}</textarea></label>`,
    actions: [
      { label: 'Reopen', onClick: async (m) => save('open', m) },
      { label: 'Confirm issue', kind: 'danger', onClick: async (m) => save('confirmed_issue', m) },
      { label: 'Clear (legitimate)', kind: 'primary', onClick: async (m) => save('cleared', m) },
    ],
  });
  async function save(status, m) {
    await api(`/api/payments/${id}/review`, { method: 'POST', body: { status, note: m.querySelector('[name=note]').value } });
    toast(status === 'cleared' ? 'Marked as legitimate' : status === 'confirmed_issue' ? 'Marked as confirmed issue' : 'Reopened');
    ctxRef && ctxRef.updateAlertCount();
    if (location.hash.split('/').length > 3) history.replaceState(null, '', '#/payments/alerts');
    // Re-render the whole page so the summary tiles reflect the new review status too.
    window.dispatchEvent(new HashChangeEvent('hashchange'));
  }
}

// ------------------------------------------------------------------ duplicates
async function duplicates(el) {
  const d = await api('/api/payments/duplicates');
  el.innerHTML = `<div class="card"><div class="card-head"><h2>Possible duplicate payments</h2><span class="sub">${d.pairs.length} pair(s)</span></div>
    <div class="card-body" style="padding:0"><div class="table-wrap"><table><thead><tr><th>Confidence</th><th>Supplier(s)</th><th>Invoices</th><th>Payment dates</th><th class="r">Amount</th><th>Evidence</th><th>Status</th><th></th></tr></thead>
    <tbody>${d.pairs.map((p) => `<tr><td><span class="badge ${p.confidence >= .9 ? 'high' : 'medium'}">${pct(p.confidence, 0)}</span></td>
      <td>${[...new Set(p.suppliers)].map(esc).join('<br>')}</td><td class="mono">${p.invoices.map(esc).join('<br>')}</td><td class="small">${p.dates.map(fmtDate).join('<br>')}</td>
      <td class="r num">${full(p.amount, 2)} ${p.currency}<div class="muted small">${money(p.amount_base)}</div></td>
      <td class="small secondary">${p.reasons.map(esc).join(' · ')}</td><td>${p.review_status.map(statusBadge).join('<br>')}</td>
      <td>${p.payment_ids.map((i) => `<a class="btn sm ghost" href="#/payments/alerts/${i}">#${i}</a>`).join('')}</td></tr>`).join('')
      || '<tr><td colspan="8" class="empty">No duplicates found</td></tr>'}</tbody></table></div></div>
    <div class="card-foot">Matching logic: same supplier and amount, plus same invoice number after removing formatting (e.g. "INV-0012" = "INV 12"), very similar invoice numbers, or same invoice date. Also catches the same invoice paid under two different supplier records.</div></div>`;
}

// ------------------------------------------------------------------ suppliers
async function suppliers(el) {
  const d = await api('/api/payments/suppliers');
  el.innerHTML = `<div class="card"><div class="card-head"><h2>Supplier risk ranking</h2><span class="sub">${d.suppliers.length} suppliers</span></div>
    <div class="card-body" style="padding:0"><div class="table-wrap"><table><thead><tr><th>Risk</th><th>Supplier</th><th>Country</th><th class="r">Payments</th><th class="r">Spend (${d.base})</th><th class="r">Share</th><th>Drivers</th><th>Last paid</th></tr></thead>
    <tbody>${d.suppliers.map((s) => `<tr class="clickable" data-id="${s.supplier_id}"><td>${scoreChip(s.risk_score)}</td><td><b>${esc(s.supplier)}</b></td><td class="small secondary">${esc(s.country)}</td>
      <td class="r num">${s.payments}</td><td class="r num">${money(s.spend_base, '')}</td><td class="r num">${pct(s.spend_share)}</td>
      <td class="small secondary">${s.reasons.map(esc).join(' · ')}</td><td class="small">${fmtDate(s.last_payment)}</td></tr>`).join('')}</tbody></table></div></div>
    <div class="card-foot">Click a supplier to see its payments or record a verified change of bank details</div></div>`;
  el.querySelectorAll('tr[data-id]').forEach((tr) => tr.onclick = async () => {
    const s = d.suppliers.find((x) => x.supplier_id === +tr.dataset.id);
    const p = await api(`/api/payments/list?level=all&status=all&supplier_id=${s.supplier_id}&limit=500`);
    const master = p.items[0]?.master_account || '';
    modal({
      title: esc(s.supplier),
      body: `<dl class="stat-list"><dt>Risk score</dt><dd>${scoreChip(s.risk_score)}</dd><dt>Total spend</dt><dd>${money(s.spend_base)}</dd>
        <dt>Bank account on record</dt><dd class="mono">${esc(master) || '—'}</dd><dt>Bank details last changed</dt><dd>${fmtDate(s.bank_changed_on)}</dd></dl>
        <h3 style="margin-top:14px">Payments (${p.total})</h3>
        <div class="table-wrap" style="max-height:240px"><table><thead><tr><th>Date</th><th class="r">Amount</th><th>Score</th></tr></thead><tbody>
        ${p.items.sort((a, b) => b.payment_date.localeCompare(a.payment_date)).map((x) => `<tr><td class="small">${fmtDate(x.payment_date)}</td><td class="r num">${full(x.amount, 2)} ${x.currency}</td><td>${scoreChip(x.risk_score)}</td></tr>`).join('')}</tbody></table></div>
        <label class="field" style="margin-top:14px">Record verified new bank account<input name="acct" placeholder="Only after confirming with the supplier on a known phone number"></label>`,
      actions: [{ label: 'Close' }, { label: 'Save bank change', kind: 'primary', onClick: async (m) => {
        const v = m.querySelector('[name=acct]').value.trim();
        if (!v) throw new Error('Enter the new account number');
        await api(`/api/payments/suppliers/${s.supplier_id}/bank-account`, { method: 'POST', body: { bank_account: v } });
        toast('Bank details updated; future payments are checked against the new account'); suppliers(el);
      } }],
    });
  });
}

// ------------------------------------------------------------------ analytics
async function analytics(el, _r, s) {
  const m = s.monthly;
  el.innerHTML = `<div class="grid g-2">
    <div class="card"><div class="card-head"><h2>Monthly payment volume</h2><span class="sub">${state.base}</span></div>
      <div class="card-body"><div class="chart"><canvas id="c-m"></canvas></div></div></div>
    <div class="card"><div class="card-head"><h2>Flagged payments per month</h2><span class="sub">medium + high risk</span></div>
      <div class="card-body"><div class="chart"><canvas id="c-f"></canvas></div></div></div>
    </div>
    <div class="grid g-2 mt">
      <div class="card"><div class="card-head"><h2>Risk score distribution</h2></div><div class="card-body"><div class="chart short"><canvas id="c-d"></canvas></div></div></div>
      <div class="card"><div class="card-head"><h2>How scoring works</h2></div><div class="card-body note" style="font-size:13px">
        <p><b>Control rules</b> (each adds points with a written reason): payment to an account not on the supplier record (+35); bank details changed in the last 30 days (+25);
        possible duplicate (+30); split payments around the approval threshold (+30); amount far outside the supplier's range (+12/+25); just under the approval threshold of
        ${money(s.threshold)} (+15); paid before invoice date (+15); new supplier (+10); weekend (+10); large round amount (+5).</p>
        <p><b>Machine learning</b>: an Isolation Forest (unsupervised) is trained on your own payments each time scores are calculated. Payments more unusual than 95% / 98% of all others add +12 / +25.</p>
        <p><b>Levels</b>: High ≥ 60, Medium 35–59, Low &lt; 35. Scores are capped at 100. Thresholds can be changed in Settings.</p></div></div>
    </div>`;
  chart(el.querySelector('#c-m'), { type: 'bar', data: { labels: m.months, datasets: [{ data: m.total, backgroundColor: m.total.map((_, i) => i === m.total.length - 1 ? C.lead : C.neutralMid), barPercentage: .7 }] },
    options: { scales: { y: axisMoney(), x: { grid: { display: false } } }, plugins: { tooltip: { callbacks: { label: (c) => `${money(c.raw)} · ${m.count[c.dataIndex]} payments` } } } } });
  chart(el.querySelector('#c-f'), { type: 'bar', data: { labels: m.months, datasets: [{ data: m.flagged, backgroundColor: m.flagged.map((_, i) => i === m.flagged.length - 1 ? C.lead : C.neutralMid), barPercentage: .7 }] },
    options: { scales: { y: { ticks: { precision: 0 } }, x: { grid: { display: false } } }, plugins: { tooltip: { callbacks: { label: (c) => `${c.raw} flagged` } } } } });
  const bins = ['0–9', '10–19', '20–34', '35–49', '50–59', '60–79', '80–100'];
  chart(el.querySelector('#c-d'), { type: 'bar', data: { labels: bins, datasets: [{ data: s.score_distribution,
    backgroundColor: bins.map((_, i) => i < 3 ? C.neutralMid : i < 5 ? STATUS.warning : STATUS.critical), barPercentage: .7 }] },
    options: { scales: { y: { type: 'logarithmic', title: { display: true, text: 'Payments (log scale)' } }, x: { grid: { display: false }, title: { display: true, text: 'Risk score' } } },
      plugins: { tooltip: { callbacks: { label: (c) => `${c.raw} payments` } } } } });
}
