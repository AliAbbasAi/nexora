import { api, esc, money, toast, fmtDate, loadDemoCompany } from '../ui.js';

// Command Center: what Jules Intel does, where you stand, what needs attention.
export async function renderOverview(view, _rest, ctx) {
  const o = await api('/api/overview');
  const st = o.status;
  const fx = o.fx, pay = o.payments, liq = o.liquidity;
  const anyData = st.has_demo || st.has_user;
  const stepsLeft = o.checklist.filter((c) => !c.done).length;

  const card = ({ href, title, question, gives, figure, figureLabel, foot, tone, empty }) => `
    <a class="card module-card" href="${href}">
      <div class="module-top"><h2>${title}</h2><span class="module-open">Open</span></div>
      <p class="module-q">${question}</p>
      ${empty
        ? `<div class="module-empty">${empty}</div>`
        : `<div class="module-figure ${tone || ''}">${figure}</div><div class="module-label">${figureLabel}</div><div class="module-foot">${foot}</div>`}
      <div class="module-gives">${gives}</div>
    </a>`;

  view.innerHTML = `
    <div class="page-head"><div><h1>Command Center</h1>
      <p>Jules Intel helps a company that has expanded into other countries keep three things under control: currency risk, supplier payments and cash</p></div>
      ${anyData ? '<div class="actions"><button class="btn" id="refresh">Refresh</button></div>' : ''}</div>

    <ol class="how">
      <li><span class="how-n">1</span><div><b>Add your data</b><span>Four simple spreadsheet files, or the demo company</span></div></li>
      <li><span class="how-n">2</span><div><b>Jules Intel checks it</b><span>Against real ECB exchange rates, updated every weekday</span></div></li>
      <li><span class="how-n">3</span><div><b>You act on the alerts</b><span>Each one links to the evidence behind it</span></div></li>
    </ol>

    ${st.has_demo ? `<div class="card story mt"><div class="card-body">
        <div class="story-head"><span class="badge demo">Demo</span><h2>${esc(st.company.name)}</h2></div>
        <p class="secondary">${esc(st.company.story)}</p>
        <details><summary>What has been planted in the demo for you to find (${st.planted_issues.length})</summary>
          <ul class="reasons">${st.planted_issues.map((p) => `<li>${esc(p)}</li>`).join('')}</ul></details>
      </div></div>` : ''}

    <div class="grid g-3 mt">
      ${card({ href: '#/fx/exposure', title: 'Currency risk', question: 'How much could exchange-rate moves cost us, and should we hedge?',
        gives: 'Exposure per currency · bad-day loss · hedge planner · rate outlook',
        figure: fx ? money(fx.var95_1d) : '', figureLabel: 'Possible loss on a bad day (1 day in 20)',
        foot: fx ? `${money(fx.abs_exposure)} exposed across ${fx.currencies} foreign currencies` : '',
        empty: fx ? '' : 'Add foreign-currency items to see this' })}
      ${card({ href: '#/payments/alerts', title: 'Payment checks', question: 'Are supplier payments going to the right place, and only once?',
        gives: 'Risk score with reasons · duplicate invoices · supplier list',
        figure: pay ? String(pay.open_high + pay.open_medium) : '', tone: pay && pay.open_high ? 'bad' : pay && pay.open_medium ? 'warn' : 'good',
        figureLabel: 'Payments waiting for your review',
        foot: pay ? `${pay.duplicate_pairs} possible duplicate${pay.duplicate_pairs === 1 ? '' : 's'} · ${pay.payments} payments checked` : '',
        empty: pay ? '' : 'Add supplier payments to see this' })}
      ${card({ href: '#/liquidity/forecast', title: 'Cash outlook', question: 'Will every office have enough cash over the next 13 weeks?',
        gives: 'Cash by country · 13-week forecast · what-if tests',
        figure: liq ? money(liq.total) : '', figureLabel: 'Cash today, all accounts',
        tone: liq && liq.breaches.length ? 'warn' : '',
        foot: liq ? (liq.breaches.length ? `${liq.breaches.length} account${liq.breaches.length === 1 ? '' : 's'} heading below its minimum` : `Lowest point ${money(liq.min_13w)} on ${fmtDate(liq.min_date)}`) : '',
        empty: liq ? '' : 'Add bank accounts and cash flows to see this' })}
    </div>

    <div class="grid g-2-1 mt">
      <div class="card"><div class="card-head"><h2>Needs your attention</h2><span class="sub">${o.insights.length ? `${o.insights.length} items` : ''}</span></div>
        <div class="card-body" style="padding-top:4px">${o.insights.map((i) => `
          <a class="insight-row" href="${i.link}"><span class="dot-${i.level}"></span>
            <span class="insight-text"><span class="insight-mod">${esc(i.module)}</span>${esc(i.text)}</span><span class="insight-go">View</span></a>`).join('')
          || `<div class="empty">${anyData ? 'Nothing needs your attention right now' : 'Add data to see alerts here'}</div>`}
          ${o.insights.length ? '<p class="note" style="margin:12px 0 0">Written by fixed rules from the numbers on each page, not by a language model</p>' : ''}
        </div></div>
      <div class="card"><div class="card-head"><h2>Getting started</h2><span class="sub">${stepsLeft ? `${4 - stepsLeft} of 4 done` : 'All set'}</span></div>
        <div class="card-body" style="padding-top:8px">
          <ul class="checklist">${o.checklist.map((c) => `<li class="${c.done ? 'done' : ''}"><span class="check">${c.done ? '✓' : ''}</span>
            <div><b>${esc(c.label)}</b><span>${esc(c.detail)}</span></div></li>`).join('')}</ul>
          <div class="form-row" style="margin-top:16px">
            ${st.has_demo ? '' : '<button class="btn primary" id="load-demo">Try the demo company</button>'}
            <a class="btn" href="#/data">${anyData ? 'Manage your data' : 'Use your own files'}</a></div>
        </div></div>
    </div>`;

  const r = view.querySelector('#refresh');
  if (r) r.onclick = () => renderOverview(view, _rest, ctx);
  const ld = view.querySelector('#load-demo');
  if (ld) ld.onclick = async () => {
    ld.disabled = true;
    try { await loadDemoCompany(ld); } catch (err) { toast(err.message, 'error'); ld.disabled = false; return; }
    toast('Demo company loaded');
    window.dispatchEvent(new Event('nexora:data-changed'));
    await ctx.refreshStatus();
    renderOverview(view, _rest, ctx);
  };
}
