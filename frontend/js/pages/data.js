import { api, esc, fmtDate, toast, confirmDialog, download } from '../ui.js';

const ORDER = ['bank_accounts', 'cash_flows', 'suppliers', 'payments', 'exposures', 'hedges'];

export async function renderData(view, _rest, ctx) {
  const [st, tpl] = await Promise.all([ctx.refreshStatus(), api('/api/templates')]);
  const r = st.rates;
  view.innerHTML = `<div class="page-head"><div><h1>Data Sources</h1>
    <p>Where every number in NEXORA comes from. Market data is real and downloaded automatically; company data is imported from CSV files you control.</p></div></div>
    <div class="grid g-2">
      <div class="card"><div class="card-head"><h2>Market data · live</h2><span class="badge good">Real data</span></div><div class="card-body">
        <dl class="stat-list"><dt>Source</dt><dd>${esc(r.source)}</dd><dt>Latest fixing</dt><dd>${fmtDate(r.latest_date)}</dd>
          <dt>History</dt><dd>${fmtDate(r.first_date)} – ${fmtDate(r.latest_date)} (${r.trading_days} days)</dd>
          <dt>Last checked</dt><dd>${r.last_checked_utc ? new Date(r.last_checked_utc + 'Z').toLocaleString() : '—'}</dd><dt>Currencies</dt><dd>${st.currencies.length}</dd></dl>
        <div class="form-row mt"><button class="btn primary" id="refresh">Check for new rates</button></div>
        <p class="note">Checked automatically every time NEXORA starts. Free, no API key. Cached locally so the app works offline with the last downloaded data.</p></div></div>
      <div class="card"><div class="card-head"><h2>Demo dataset</h2>${st.has_demo ? '<span class="badge demo">Loaded</span>' : '<span class="badge neutral">Not loaded</span>'}</div><div class="card-body">
        <p class="secondary" style="margin-top:0">A fictional company used to explore features. All records are tagged “Demo” and excluded the moment you remove them. Known issues are deliberately planted so you can verify detection:</p>
        ${st.planted_issues.length ? `<ul class="reasons">${st.planted_issues.map((p) => `<li>${esc(p)}</li>`).join('')}</ul>` : ''}
        <div class="form-row mt"><button class="btn ${st.has_demo ? '' : 'primary'}" id="load-demo">${st.has_demo ? 'Reset demo data' : 'Load demo data'}</button>
          ${st.has_demo ? '<button class="btn danger" id="clear-demo">Remove demo data</button>' : ''}</div></div></div>
    </div>
    <div class="card mt"><div class="card-head"><h2>Your company data</h2><span class="sub">CSV import · validated before anything is saved</span>
      ${st.has_user ? '<div class="right"><button class="btn sm danger" id="clear-user">Delete all my imported data</button></div>' : ''}</div>
      <div class="card-body"><p class="note" style="margin-top:0">Recommended order: bank accounts → cash flows → suppliers → payments → exposures → hedges. Dates as YYYY-MM-DD. Download a template to see the exact columns.</p>
      <div class="grid g-3">${ORDER.map((k) => {
        const t = tpl[k], c = st.counts[k];
        return `<div class="card" style="background:var(--surface-2)"><div class="card-body">
          <div style="display:flex;align-items:center"><h3>${esc(t.title)}</h3><span class="muted small" style="margin-left:auto">${c.user} yours${c.demo ? ` · ${c.demo} demo` : ''}</span></div>
          <p class="note">${esc(t.help)}</p>
          <p class="small"><span class="muted">Required:</span> <span class="mono">${t.required.join(', ')}</span><br><span class="muted">Optional:</span> <span class="mono">${t.optional.join(', ') || '—'}</span></p>
          <div class="dropzone" data-kind="${k}" tabindex="0" role="button">Drop CSV here or click to upload</div>
          <input type="file" accept=".csv,text/csv" hidden data-file="${k}">
          <div class="form-row" style="margin-top:10px"><button class="btn sm ghost" data-tpl="${k}">Download template</button>
            <label class="small muted" style="margin-left:auto"><input type="checkbox" data-replace="${k}"> replace my existing</label></div>
          <div data-result="${k}"></div></div></div>`;
      }).join('')}</div></div></div>
    <div class="card mt"><div class="card-body note">
      <b>Privacy:</b> all company data is stored only in <span class="mono">data/nexora.db</span> on this computer. The only outbound connection is the download of public ECB exchange rates.
      <b>Data integrity:</b> NEXORA never invents rates or company data. If a currency has no ECB rate it is rejected at import with a clear message.</div></div>`;

  const after = async (msg) => { toast(msg); window.dispatchEvent(new Event('nexora:data-changed')); renderData(view, _rest, ctx); };
  view.querySelector('#refresh').onclick = async (e) => {
    e.target.disabled = true;
    try { const res = await api('/api/rates/refresh', { method: 'POST' }); await after(res.added_days ? `Added ${res.added_days} new day(s) of ECB rates` : 'Rates already up to date'); }
    catch (err) { toast(err.message, 'error'); e.target.disabled = false; }
  };
  view.querySelector('#load-demo').onclick = async (e) => {
    e.target.disabled = true; e.target.textContent = 'Loading…';
    await api('/api/demo/load', { method: 'POST' }); await after('Demo data loaded');
  };
  const cd = view.querySelector('#clear-demo');
  if (cd) cd.onclick = async () => {
    if (!(await confirmDialog('Remove demo data?', 'All synthetic demo records will be deleted. Your own imported data and exchange rates are kept.', 'Remove demo data'))) return;
    await api('/api/demo/clear', { method: 'POST' }); await after('Demo data removed');
  };
  const cu = view.querySelector('#clear-user');
  if (cu) cu.onclick = async () => {
    if (!(await confirmDialog('Delete all your imported data?', 'Every record you imported or entered (accounts, flows, suppliers, payments, exposures, hedges and review notes) will be permanently deleted. This cannot be undone.', 'Delete permanently'))) return;
    await api('/api/data/clear-user?dataset=all', { method: 'POST' }); await after('Your data was deleted');
  };
  view.querySelectorAll('[data-tpl]').forEach((b) => b.onclick = () => download(`/api/templates/${b.dataset.tpl}.csv`));

  const upload = async (kind, file) => {
    const box = view.querySelector(`[data-result="${kind}"]`);
    box.innerHTML = '<p class="note">Uploading…</p>';
    const fd = new FormData();
    fd.append('file', file);
    fd.append('replace', view.querySelector(`[data-replace="${kind}"]`).checked ? 'true' : 'false');
    try {
      const res = await api(`/api/import/${kind}`, { method: 'POST', body: fd });
      await after(`Imported ${res.imported} row(s)${res.new_suppliers ? `, created ${res.new_suppliers} supplier(s)` : ''}`);
    } catch (err) {
      const probs = err.detail && err.detail.problems;
      box.innerHTML = `<div class="callout bad" style="margin-top:10px">${esc(err.message)}${probs ? `<ul class="err-list">${probs.map((p) => `<li>${esc(p)}</li>`).join('')}</ul>` : ''}</div>`;
    }
  };
  view.querySelectorAll('.dropzone').forEach((dz) => {
    const kind = dz.dataset.kind;
    const input = view.querySelector(`[data-file="${kind}"]`);
    dz.onclick = () => input.click();
    dz.onkeydown = (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); input.click(); } };
    input.onchange = () => input.files[0] && upload(kind, input.files[0]);
    dz.ondragover = (e) => { e.preventDefault(); dz.classList.add('over'); };
    dz.ondragleave = () => dz.classList.remove('over');
    dz.ondrop = (e) => { e.preventDefault(); dz.classList.remove('over'); if (e.dataTransfer.files[0]) upload(kind, e.dataTransfer.files[0]); };
  });
}
