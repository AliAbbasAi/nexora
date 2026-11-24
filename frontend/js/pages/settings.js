import { api, esc, toast } from '../ui.js';

export async function renderSettings(view, _rest, ctx) {
  const st = await ctx.refreshStatus();
  const s = st.settings;
  const names = st.currency_names || {};
  view.innerHTML = `<div class="page-head"><div><h1>Settings</h1><p>These choices affect calculations across all modules.</p></div></div>
    <div class="card" style="max-width:760px"><div class="card-body">
      <div class="form-grid">
        <label class="field">Reporting (base) currency
          <select name="base_currency">${st.currencies.map((c) => `<option value="${c}" ${c === s.base_currency ? 'selected' : ''}>${c}${names[c] ? ' — ' + esc(names[c]) : ''}</option>`).join('')}</select>
          <span class="note">All totals, risk and forecasts are shown in this currency.</span></label>
        <label class="field">Payment approval threshold (base currency)
          <input name="approval_threshold" type="number" min="0" step="100" value="${s.approval_threshold}">
          <span class="note">Used to detect payments just under the limit and split payments.</span></label>
        <label class="field">FX risk history (trading days)
          <select name="risk_lookback_days">${[[250, '1 year (250)'], [500, '2 years (500)'], [750, '3 years (750)']].map(([v, l]) => `<option value="${v}" ${+s.risk_lookback_days === v ? 'selected' : ''}>${l}</option>`).join('')}</select>
          <span class="note">Longer = more stable VaR; shorter = more reactive to recent markets.</span></label>
        <label class="field">Group minimum liquidity buffer (base currency)
          <input name="liquidity_buffer" type="number" min="0" step="1000" value="${s.liquidity_buffer}">
          <span class="note">0 = only per-account minimums are checked.</span></label>
      </div>
      <label class="small secondary" style="display:flex;gap:8px;align-items:center;margin-top:16px"><input type="checkbox" name="include_cash_in_fx" ${s.include_cash_in_fx ? 'checked' : ''}>
        Treat foreign-currency bank balances as FX exposure (recommended)</label>
      <div class="form-row mt"><button class="btn primary" id="save">Save settings</button></div>
    </div></div>`;
  view.querySelector('#save').onclick = async (e) => {
    const body = {};
    view.querySelectorAll('[name]').forEach((i) => { body[i.name] = i.type === 'checkbox' ? i.checked : i.value; });
    body.approval_threshold = parseFloat(body.approval_threshold) || 0;
    body.liquidity_buffer = parseFloat(body.liquidity_buffer) || 0;
    body.risk_lookback_days = parseInt(body.risk_lookback_days, 10);
    e.target.disabled = true;
    try { await api('/api/settings', { method: 'PUT', body }); toast('Settings saved'); window.dispatchEvent(new Event('nexora:data-changed')); await ctx.refreshStatus(); }
    catch (err) { toast(err.message, 'error'); }
    finally { e.target.disabled = false; }
  };
}
