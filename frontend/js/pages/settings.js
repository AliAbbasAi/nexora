import { api, esc, toast } from '../ui.js';

export async function renderSettings(view, _rest, ctx) {
  const st = await ctx.refreshStatus();
  const s = st.settings;
  const names = st.currency_names || {};
  view.innerHTML = `<div class="page-head"><div><h1>Settings</h1><p>Three choices that shape every number in Jules Intel</p></div></div>
    <div class="card" style="max-width:760px"><div class="card-body">
      <label class="field">Home currency
        <select name="base_currency">${st.currencies.map((c) => `<option value="${c}" ${c === s.base_currency ? 'selected' : ''}>${c}${names[c] ? ' — ' + esc(names[c]) : ''}</option>`).join('')}</select>
        <span class="note">The currency your company reports in. All totals and risks are shown in it, and it carries no currency risk</span></label>
      <label class="field" style="margin-top:16px">Payment approval limit (${esc(s.base_currency)})
        <input name="approval_threshold" type="number" min="0" step="100" value="${s.approval_threshold}">
        <span class="note">Payments at or above this need extra sign-off. Jules Intel flags payments just under it, and bills split into several smaller payments</span></label>
      <label class="field" style="margin-top:16px">Company-wide cash safety buffer (${esc(s.base_currency)})
        <input name="liquidity_buffer" type="number" min="0" step="1000" value="${s.liquidity_buffer}">
        <span class="note">Jules Intel warns if total cash is expected to fall below this. Leave 0 to check only each account's own minimum</span></label>
      <div class="form-row mt"><button class="btn primary" id="save">Save settings</button></div>
    </div></div>`;
  view.querySelector('#save').onclick = async (e) => {
    const body = {
      base_currency: view.querySelector('[name=base_currency]').value,
      approval_threshold: parseFloat(view.querySelector('[name=approval_threshold]').value) || 0,
      liquidity_buffer: parseFloat(view.querySelector('[name=liquidity_buffer]').value) || 0,
    };
    e.target.disabled = true;
    try { await api('/api/settings', { method: 'PUT', body }); toast('Settings saved'); window.dispatchEvent(new Event('nexora:data-changed')); await ctx.refreshStatus(); }
    catch (err) { toast(err.message, 'error'); }
    finally { e.target.disabled = false; }
  };
}
