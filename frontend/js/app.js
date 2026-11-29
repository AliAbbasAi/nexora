// Router + global chrome (rate status, demo banner, alert counter).
import { api, state, esc, destroyCharts, loading, errorBox, fmtDate } from './ui.js';
import { renderOverview } from './pages/overview.js';
import { renderFx } from './pages/fx.js';
import { renderPayments } from './pages/payments.js';
import { renderLiquidity } from './pages/liquidity.js';
import { renderData } from './pages/data.js';
import { renderSettings } from './pages/settings.js';

const ROUTES = {
  overview: { title: 'Command Center', render: renderOverview },
  fx: { title: 'Currency risk', render: renderFx },
  payments: { title: 'Payment checks', render: renderPayments },
  liquidity: { title: 'Cash outlook', render: renderLiquidity },
  data: { title: 'Your data', render: renderData },
  settings: { title: 'Settings', render: renderSettings },
};

export async function refreshStatus() {
  const s = await api('/api/status');
  state.status = s;
  state.base = s.settings.base_currency;
  document.querySelector('#chip-base b').textContent = state.base;
  const r = s.rates;
  document.querySelector('#chip-rates b').textContent = r.latest_date ? fmtDate(r.latest_date) : 'not loaded';
  const ageDays = r.latest_date ? (Date.now() - new Date(r.latest_date + 'T16:00:00Z')) / 864e5 : 99;
  document.getElementById('rate-foot').innerHTML = r.latest_date
    ? `<span class="dot ${ageDays > 4 ? 'stale' : ''}"></span>ECB reference rates<br><span>as of ${fmtDate(r.latest_date)} · ${r.trading_days} days of history</span>`
    : '<span class="dot stale"></span>No exchange-rate data yet';
  if (s.auth_enabled) document.getElementById('rate-foot').insertAdjacentHTML('beforeend', '<br><a href="/logout">Sign out</a>');
  const banner = document.getElementById('demo-banner');
  banner.innerHTML = s.has_demo
    ? `<div class="demo-banner"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="9"/><path d="M12 8v4M12 16h.01"/></svg>
       <span>You are looking at <b>${esc(s.company.name)}</b>, a fictional company. Its payments, balances and currency items are <b>synthetic samples</b>; the exchange rates are real (ECB, plus a labelled source for the rupee).</span>
       <a href="#/data" style="margin-left:auto;white-space:nowrap">Use your own data →</a></div>` : '';
  return s;
}

async function updateAlertCount() {
  try {
    const p = await api('/api/payments/summary');
    const el = document.getElementById('nav-alerts');
    if (p.open_high) { el.textContent = p.open_high; el.hidden = false; } else el.hidden = true;
  } catch { /* no payments yet */ }
}

async function route() {
  const hash = location.hash.replace(/^#\/?/, '') || 'overview';
  const [page, ...rest] = hash.split('/');
  const r = ROUTES[page] || ROUTES.overview;
  document.querySelectorAll('#nav a').forEach((a) => a.classList.toggle('active', a.dataset.route === (ROUTES[page] ? page : 'overview')));
  document.getElementById('crumbs').innerHTML = `Jules Intel / <b>${esc(r.title)}</b>`;
  // Each navigation renders into a fresh container. If the user navigates again before a slow
  // page finishes, the old page keeps writing into a detached element and never overwrites the new one.
  const view = document.getElementById('view');
  destroyCharts();
  const holder = document.createElement('div');
  holder.innerHTML = loading();
  view.replaceChildren(holder);
  try {
    if (!state.status) await refreshStatus();
    await r.render(holder, rest, { refreshStatus, updateAlertCount });
  } catch (err) {
    console.error(err);
    holder.innerHTML = errorBox(err);
  }
  window.scrollTo(0, 0);
}

window.addEventListener('hashchange', route);
window.addEventListener('nexora:data-changed', async () => { await refreshStatus(); updateAlertCount(); });
// Wait for the web fonts so charts (drawn on canvas) use Roboto Mono rather than a fallback.
const fontsReady = document.fonts
  ? Promise.all(['400 11px "Roboto Mono"', '500 12px "Roboto Mono"', '400 12px "Switzer"', '600 12px "Switzer"', '400 40px "Anton"']
      .map((f) => document.fonts.load(f))).catch(() => null)
  : null;
Promise.all([refreshStatus(), fontsReady]).then(() => { route(); updateAlertCount(); }).catch((e) => {
  document.getElementById('view').innerHTML = errorBox(e);
});
