import { api, esc, fmtDate, toast, confirmDialog, download, loadDemoCompany } from '../ui.js';

// "Your data": the four files Jules Intel needs, explained with real example rows.
export async function renderData(view, _rest, ctx) {
  const [st, g] = await Promise.all([ctx.refreshStatus(), api('/api/data-guide')]);
  const r = st.rates;

  const fileCard = (f) => {
    const mine = f.count.user, demo = f.count.demo;
    return `<div class="card mt" id="file-${f.kind}"><div class="card-body">
      <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
        <span class="file-step">${f.step}</span><h2>${esc(f.title)}</h2>
        <span class="small muted">· switches on <b class="secondary">${esc(f.feeds)}</b></span>
        <span class="small muted" style="margin-left:auto">${mine ? `${mine} rows of yours` : 'None of yours yet'}${demo ? ` · ${demo} demo rows` : ''}</span>
      </div>
      <p class="secondary" style="margin:8px 0 4px">${esc(f.help)}</p>
      <p class="small muted" style="margin:0">Where to get it: ${esc(f.where)}</p>
      <div class="example-table"><table><thead><tr>${f.column_order.map((c) => `<th>${esc(c)}${f.required.includes(c) ? '' : ' <span class="muted">(optional)</span>'}</th>`).join('')}</tr></thead>
        <tbody>${f.example.map((row) => `<tr>${row.map((v) => `<td class="mono">${esc(v)}</td>`).join('')}</tr>`).join('')}</tbody></table></div>
      <details style="margin-top:12px"><summary>What each column means</summary>
        <dl class="col-guide">${f.column_order.map((c) => `<dt>${esc(c)}</dt><dd>${esc(f.columns[c] || '')}</dd>`).join('')}</dl></details>
      <div class="grid g-2" style="margin-top:16px;align-items:start">
        <div><div class="dropzone" data-kind="${f.kind}" tabindex="0" role="button">Drop your CSV file here, or click to choose it</div>
          <input type="file" accept=".csv,text/csv" hidden data-file="${f.kind}">
          <label class="small muted" style="display:block;margin-top:8px"><input type="checkbox" data-replace="${f.kind}"> Replace the ${esc(f.title.toLowerCase())} I uploaded before</label>
          <div data-result="${f.kind}"></div></div>
        <div class="form-row"><button class="btn sm" data-tpl="${f.kind}">Download empty template</button>
          ${g.has_demo ? `<button class="btn sm ghost" data-sample="${f.kind}">Download the demo company's file</button>` : ''}</div>
      </div></div></div>`;
  };

  view.innerHTML = `<div class="page-head"><div><h1>Your data</h1>
    <p>Jules Intel needs four simple spreadsheet files saved as CSV. Each one switches on part of the app; upload them in the order shown</p></div></div>

    <div class="card"><div class="card-body">
      ${g.has_demo ? `<div style="display:flex;align-items:center;gap:12px;flex-wrap:wrap"><span class="badge demo">Demo</span><h2>${esc(g.company.name)} is loaded</h2></div>
        <p class="secondary" style="margin:8px 0 12px">${esc(g.company.story)}</p>
        <div class="explain"><b>Learning tip:</b> download the demo company's file under each step below and open it in Excel. That is exactly the format to use for your own data. When you are ready, remove the demo and upload your files.</div>
        <div class="form-row"><button class="btn danger" id="clear-demo">Remove demo company</button><button class="btn ghost" id="load-demo">Reset demo</button></div>`
      : `<h2>Not ready with your own files?</h2>
        <p class="secondary" style="margin:8px 0 12px">Load a small fictional company: a home-textile exporter in Faisalabad, Pakistan, selling to the US, UK and Europe. Loading it sets your home currency to Pakistani rupees. Every record is labelled "Demo" and can be removed in one click.</p>
        <button class="btn primary" id="load-demo">Load the demo company</button>`}
    </div></div>

    ${g.files.map(fileCard).join('')}

    <div class="grid g-2 mt">
      <div class="card"><div class="card-head"><h2>Exchange rates</h2><span class="badge good">Real data, automatic</span></div><div class="card-body">
        <p class="secondary" style="margin-top:0">${esc(r.source)}. Latest: <b>${fmtDate(r.latest_date)}</b> · ${r.trading_days} days of history. Nothing to upload.</p>
        ${Object.entries(r.secondary || {}).map(([c, x]) => `<p class="note" style="margin-top:0"><b>${c}:</b> ${esc(x.source)}. ${x.days ? `${x.days} days, ${fmtDate(x.first_date)} to ${fmtDate(x.latest_date)}` : 'Not downloaded yet'}${x.remaining ? ` · ${x.remaining} days still to download` : ''}</p>`).join('')}
        <button class="btn sm" id="refresh">Check for new rates</button></div></div>
      <div class="card"><div class="card-head"><h2>Privacy and rules</h2></div><div class="card-body note" style="font-size:13px">
        <p style="margin-top:0">Your files are stored only in Jules Intel's own database. The only outside connection is the download of public ECB exchange rates.</p>
        <p>Dates are written YYYY-MM-DD. If any row is wrong, nothing is saved and you get a list of the exact problems, by row.</p>
        ${st.has_user ? '<button class="btn sm danger" id="clear-user">Delete all data I uploaded</button>' : ''}</div></div>
    </div>`;

  const after = async (msg) => { toast(msg); window.dispatchEvent(new Event('nexora:data-changed')); renderData(view, _rest, ctx); };
  view.querySelector('#refresh').onclick = async (e) => {
    e.target.disabled = true;
    try { const res = await api('/api/rates/refresh', { method: 'POST' }); await after(res.added_days ? `Added ${res.added_days} new day(s) of ECB rates` : 'Rates already up to date'); }
    catch (err) { toast(err.message, 'error'); e.target.disabled = false; }
  };
  view.querySelector('#load-demo').onclick = async (e) => {
    e.target.disabled = true;
    try { await loadDemoCompany(e.target); } catch (err) { toast(err.message, 'error'); e.target.disabled = false; return; }
    await after('Demo company loaded');
  };
  const cd = view.querySelector('#clear-demo');
  if (cd) cd.onclick = async () => {
    if (!(await confirmDialog('Remove the demo company?', 'All demo records are deleted. Anything you uploaded yourself is kept.', 'Remove demo'))) return;
    await api('/api/demo/clear', { method: 'POST' }); await after('Demo company removed');
  };
  const cu = view.querySelector('#clear-user');
  if (cu) cu.onclick = async () => {
    if (!(await confirmDialog('Delete all your uploaded data?', 'Everything you uploaded or typed in (accounts, cash flows, suppliers, payments, currency items and review notes) is permanently deleted. This cannot be undone.', 'Delete permanently'))) return;
    await api('/api/data/clear-user?dataset=all', { method: 'POST' }); await after('Your data was deleted');
  };
  view.querySelectorAll('[data-tpl]').forEach((b) => b.onclick = () => download(`/api/templates/${b.dataset.tpl}.csv`));
  view.querySelectorAll('[data-sample]').forEach((b) => b.onclick = () => download(`/api/samples/${b.dataset.sample}.csv`));

  const upload = async (kind, file) => {
    const box = view.querySelector(`[data-result="${kind}"]`);
    box.innerHTML = '<p class="note">Uploading…</p>';
    const fd = new FormData();
    fd.append('file', file);
    fd.append('replace', view.querySelector(`[data-replace="${kind}"]`).checked ? 'true' : 'false');
    try {
      const res = await api(`/api/import/${kind}`, { method: 'POST', body: fd });
      await after(`Imported ${res.imported} row(s)${res.new_suppliers ? `, including ${res.new_suppliers} new supplier(s)` : ''}`);
    } catch (err) {
      const probs = err.detail && err.detail.problems;
      box.innerHTML = `<div class="callout bad" style="margin-top:12px">${esc(err.message)}${probs ? `<ul class="err-list">${probs.map((p) => `<li>${esc(p)}</li>`).join('')}</ul>` : ''}</div>`;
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
