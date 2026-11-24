import { api, state, esc, money, pct, kpi, icon, chart, lineOpts, axisMoney, legend, shortDate, fmtDate, riskBadge, scoreChip, SERIES, STATUS, C, leadGradient, toast } from '../ui.js';

export async function renderOverview(view, _rest, ctx) {
  const o = await api('/api/overview');
  const base = o.base;
  const st = o.status;

  if (!st.has_demo && !st.has_user) {
    view.innerHTML = `
      <div class="page-head"><div><h1>Get started</h1>
      <p>One place to monitor currency risk, payment fraud and global cash. Exchange rates come live from the European Central Bank; your company data comes from simple CSV files.</p></div></div>
      <div class="grid g-2">
        <div class="card"><div class="card-body">
          <h2>Explore with sample data</h2>
          <p class="secondary">Loads a clearly labelled, synthetic company (suppliers, payments, bank accounts, FX exposures) so every feature can be tried. Remove it with one click later.</p>
          <button class="btn primary" id="load-demo">Load demo data</button>
        </div></div>
        <div class="card"><div class="card-body">
          <h2>Use your own data</h2>
          <p class="secondary">Download templates, fill them from your ERP or bank exports and upload them. Everything stays on this computer.</p>
          <a class="btn" href="#/data">Go to Data Sources →</a>
        </div></div>
      </div>`;
    view.querySelector('#load-demo').onclick = async (e) => {
      e.target.disabled = true; e.target.textContent = 'Loading…';
      await api('/api/demo/load', { method: 'POST' });
      toast('Demo data loaded');
      window.dispatchEvent(new Event('nexora:data-changed'));
      await ctx.refreshStatus();
      renderOverview(view, _rest, ctx);
    };
    return;
  }

  const fx = o.fx, pay = o.payments, liq = o.liquidity;
  view.innerHTML = `
    <div class="page-head"><div><h1>Command Center</h1>
      <p>Currency risk, supplier payments and cash across the group, in ${esc(base)}</p></div>
      <div class="actions"><button class="btn" id="refresh">Refresh</button></div></div>

    <div class="grid g-4">
      ${kpi({ label: 'Total liquidity', value: liq ? money(liq.total, '') + `<small>${base}</small>` : '—',
              foot: liq ? `13-week low ${money(liq.min_13w)} · ${shortDate(liq.min_date)}` : 'No bank accounts', color: SERIES[0] })}
      ${kpi({ label: 'Net FX exposure', value: fx ? money(fx.abs_exposure, '') + `<small>${base}</small>` : '—',
              foot: fx ? `Across ${fx.currencies} foreign currencies (absolute net)` : 'No exposures', color: SERIES[2] })}
      ${kpi({ label: 'FX Value-at-Risk (95%, 1-day)', value: fx ? money(fx.var95_1d, '') + `<small>${base}</small>` : '—',
              foot: fx ? `10-day: ${money(fx.var95_10d)} · real ECB history` : '', color: SERIES[3],
              title: 'Loss exceeded on 1 day in 20, based on actual historical exchange-rate moves applied to today\'s positions.' })}
      ${kpi({ label: 'High-risk payments open', value: pay ? `${pay.open_high}` : '—',
              foot: pay ? `${pay.duplicate_pairs} possible duplicates · ${money(pay.duplicate_value_base)}` : 'No payments', color: STATUS.critical })}
    </div>

    <div class="grid g-2-1 mt">
      <div class="card"><div class="card-head"><h2>13-week cash outlook</h2><span class="sub">${esc(base)} · scheduled items + statistical baseline</span>
        <div class="right"><a href="#/liquidity/forecast" class="btn sm ghost">Open forecast →</a></div></div>
        <div class="card-body">${liq ? legend([['Projected balance', C.lead, 'line'], ['80% range', C.leadFill]]) + '<div class="chart"><canvas id="c-liq"></canvas></div>' : '<div class="empty">No bank accounts</div>'}</div></div>
      <div class="card"><div class="card-head"><h2>Automated insights</h2><span class="sub">${o.insights.length} findings</span></div>
        <div class="card-body" style="padding-top:4px;max-height:392px;overflow:auto">${o.insights.map((i) => `
          <div class="insight"><div class="ico ${i.level}">${icon(i.level)}</div><div class="txt">
            <div class="mod">${{ fx: 'FX', payments: 'Payments', liquidity: 'Liquidity' }[i.module] || esc(i.module)} · ${i.level}</div><div>${esc(i.text)}</div>
            <a class="small" href="${i.link}">View evidence</a></div></div>`).join('') || '<div class="empty">No findings</div>'}
          <div class="note" style="margin-top:8px">Written by fixed rules from the figures on each module page, not by a language model</div>
        </div></div>
    </div>

    <div class="grid g-2 mt">
      <div class="card"><div class="card-head"><h2>Largest currency positions</h2><span class="sub">net, valued in ${esc(base)}</span>
        <div class="right"><a href="#/fx/exposure" class="btn sm ghost">FX Intelligence →</a></div></div>
        <div class="card-body">${fx ? rankList(fx.top) : '<div class="empty">No exposures</div>'}</div></div>
      <div class="card"><div class="card-head"><h2>Payments needing review</h2><span class="sub">highest risk first</span>
        <div class="right"><a href="#/payments/alerts" class="btn sm ghost">Review queue →</a></div></div>
        <div class="card-body" style="padding:0">${pay && pay.top_alerts.length ? `<table><thead><tr><th>Score</th><th>Supplier</th><th class="r">Amount</th><th>Main reason</th></tr></thead><tbody>
          ${pay.top_alerts.map((p) => `<tr class="clickable" data-href="#/payments/alerts/${p.id}"><td>${scoreChip(p.risk_score)}</td><td>${esc(p.supplier)}<div class="muted small">${fmtDate(p.payment_date)}</div></td>
            <td class="r num">${money(p.amount, p.currency)}</td><td class="small secondary">${esc(p.reasons[0] || '')}</td></tr>`).join('')}</tbody></table>`
          : '<div class="empty">No open high-risk payments</div>'}</div></div>
    </div>`;

  view.querySelector('#refresh').onclick = () => renderOverview(view, _rest, ctx);
  view.querySelectorAll('tr[data-href]').forEach((tr) => tr.onclick = () => { location.hash = tr.dataset.href; });

  if (liq) {
    chart(view.querySelector('#c-liq'), {
      type: 'line',
      data: { labels: liq.dates.map(shortDate), datasets: [
        { label: '80% high', data: liq.hi80, borderWidth: 0, backgroundColor: C.leadFaint, fill: '+1', pointHitRadius: 0 },
        { label: '80% low', data: liq.lo80, borderWidth: 0, fill: false, pointHitRadius: 0 },
        { label: 'Projected', data: liq.path, borderColor: C.lead, backgroundColor: (ctx) => leadGradient(ctx, 0.18), fill: 'start', cubicInterpolationMode: 'monotone' },
      ] },
      options: lineOpts({ scales: { x: { grid: { display: false }, ticks: { maxTicksLimit: 7, maxRotation: 0 } }, y: axisMoney(base) },
        plugins: { tooltip: { callbacks: { label: (c) => `${c.dataset.label}: ${money(c.raw)}` } } } }),
    });
  }
}

// Secondary data is a ranked list with thin bars, not a second chart competing with the outlook
function rankList(top) {
  const max = Math.max(...top.map((t) => Math.abs(t.net_base)), 1);
  return `<div class="rank-head"><span>Ccy</span><span>Net position</span><span class="r">${state.base}</span><span class="r">Hedged</span></div>
    ${top.map((t, i) => `<div class="rank-row"><span class="mono">${t.currency}</span>
      <div class="rank-bar"><span class="${i === 0 ? 'lead' : ''}" style="width:${(Math.abs(t.net_base) / max) * 100}%"></span></div>
      <span class="num r">${money(t.net_base, '')}</span><span class="num r muted">${pct(t.hedge_ratio, 0)}</span></div>`).join('')}
    <p class="note" style="margin:12px 0 0">Negative means you owe the currency</p>`;
}
