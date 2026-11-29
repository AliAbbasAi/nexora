// Shared helpers: API access, formatting, small components, charts, modals, toasts.

export const state = { status: null, base: 'USD' };

// ------------------------------------------------------------------ API
export async function api(path, opts = {}) {
  const init = { ...opts, headers: { ...(opts.headers || {}) } };
  if (opts.body && !(opts.body instanceof FormData)) {
    init.body = JSON.stringify(opts.body);
    init.headers['Content-Type'] = 'application/json';
  }
  const res = await fetch(path, init);
  const text = await res.text();
  let data;
  try { data = text ? JSON.parse(text) : null; } catch { data = text; }
  if (res.status === 401 && !path.startsWith('/api/cron')) { location.href = '/login'; }
  if (!res.ok) {
    const detail = data && data.detail !== undefined ? data.detail : data;
    const err = new Error(typeof detail === 'string' ? detail : (detail && detail.message) || `Request failed (${res.status})`);
    err.detail = detail;
    err.status = res.status;
    throw err;
  }
  return data;
}

// ------------------------------------------------------------------ formatting
export const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

export function money(v, ccy = state.base, opts = {}) {
  if (v === null || v === undefined || Number.isNaN(v)) return '—';
  const a = Math.abs(v);
  let s;
  if (opts.compact !== false && a >= 1e9) s = (a / 1e9).toFixed(2) + 'bn';
  else if (opts.compact !== false && a >= 1e6) s = (a / 1e6).toFixed(2) + 'm';
  else if (opts.compact !== false && a >= 1e4) s = (a / 1e3).toFixed(1) + 'k';
  else s = a.toLocaleString('en-US', { maximumFractionDigits: opts.dp ?? (a < 100 ? 2 : 0) });
  return `${v < 0 ? '−' : ''}${s}${ccy ? ' ' + ccy : ''}`;
}
export const full = (v, dp = 0) => (v === null || v === undefined) ? '—' : Number(v).toLocaleString('en-US', { minimumFractionDigits: dp, maximumFractionDigits: dp });
export const pct = (v, dp = 1) => (v === null || v === undefined || Number.isNaN(v)) ? '—' : `${(v * 100).toFixed(dp)}%`;
export const signedPct = (v, dp = 2) => (v === null || v === undefined) ? '—' : `${v > 0 ? '+' : v < 0 ? '−' : ''}${Math.abs(v * 100).toFixed(dp)}%`;
export const rate = (v) => v >= 100 ? v.toFixed(2) : v >= 1 ? v.toFixed(4) : v.toPrecision(5);
export const fmtDate = (d) => d ? new Date(d + 'T00:00:00').toLocaleDateString('en-GB', { day: '2-digit', month: 'short', year: 'numeric' }) : '—';
export const shortDate = (d) => new Date(d + 'T00:00:00').toLocaleDateString('en-GB', { day: '2-digit', month: 'short' });

// ------------------------------------------------------------------ components
const ICONS = {
  critical: '<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2.2"><path d="M12 9v4M12 17h.01M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z"/></svg>',
  warning: '<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2.2"><circle cx="12" cy="12" r="9"/><path d="M12 8v4M12 16h.01"/></svg>',
  info: '<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2.2"><circle cx="12" cy="12" r="9"/><path d="M12 16v-4M12 8h.01"/></svg>',
  good: '<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2.4"><path d="M20 6 9 17l-5-5"/></svg>',
};
export const icon = (k) => ICONS[k] || '';

export function riskBadge(level) {
  const map = { high: ['high', 'critical', 'High'], medium: ['medium', 'warning', 'Medium'], low: ['low', 'good', 'Low'] };
  const [cls, ic, label] = map[level] || ['neutral', 'info', level];
  return `<span class="badge ${cls}">${icon(ic)}${label}</span>`;
}
export function scoreChip(score) {
  const bg = score >= 60 ? 'rgba(229,72,77,.14)' : score >= 35 ? 'rgba(250,178,25,.10)' : 'transparent';
  const fg = score >= 60 ? '#ff9592' : score >= 35 ? '#f5c15a' : 'var(--text-muted)';
  return `<span class="score num" style="background:${bg};color:${fg}">${score}</span>`;
}
export function statusBadge(s) {
  return { open: '<span class="badge neutral">Not reviewed</span>', cleared: `<span class="badge good">${icon('good')}Fine</span>`,
    confirmed_issue: `<span class="badge critical">${icon('critical')}Problem</span>` }[s] || s;
}
export const demoTag = (src) => src === 'demo' ? '<span class="badge demo" title="Synthetic sample record">Demo</span>' : '';

export function kpi({ label, value, foot = '', color = 'var(--accent)', title = '' }) {
  return `<div class="card kpi" ${title ? `title="${esc(title)}"` : ''}>
    <div class="label">${label}</div><div class="value num">${value}</div><div class="foot">${foot}</div></div>`;
}

export function empty(msg, action = '') {
  return `<div class="card"><div class="empty">${msg}${action ? `<div style="margin-top:14px">${action}</div>` : ''}</div></div>`;
}
export const loading = () => '<div class="loading"><div class="spinner"></div></div>';

export function errorBox(err) {
  return `<div class="callout bad"><b>Something went wrong</b> · ${esc(err.message || err)}</div>`;
}

export function tabs(items, active) {
  return `<nav class="tabs">${items.map(([id, label, href]) => `<a href="${href}" class="${id === active ? 'active' : ''}">${label}</a>`).join('')}</nav>`;
}

// ------------------------------------------------------------------ toasts & modals
export function toast(msg, kind = 'success') {
  const el = document.createElement('div');
  el.className = `toast ${kind}`;
  el.textContent = msg;
  document.getElementById('toasts').appendChild(el);
  setTimeout(() => el.remove(), kind === 'error' ? 7000 : 3500);
}

export function modal({ title, body, actions = [] }) {
  const wrap = document.createElement('div');
  wrap.className = 'modal-backdrop';
  wrap.innerHTML = `<div class="modal" role="dialog" aria-modal="true"><div class="modal-head"><h2>${title}</h2>
    <button class="btn ghost sm x" data-close aria-label="Close">✕</button></div>
    <div class="modal-body">${body}</div><div class="modal-foot"></div></div>`;
  const foot = wrap.querySelector('.modal-foot');
  const close = () => { wrap.remove(); document.removeEventListener('keydown', onKey); };
  const onKey = (e) => { if (e.key === 'Escape') close(); };
  document.addEventListener('keydown', onKey);
  wrap.addEventListener('click', (e) => { if (e.target === wrap || e.target.closest('[data-close]')) close(); });
  actions.forEach((a) => {
    const b = document.createElement('button');
    b.className = `btn ${a.kind || ''}`;
    b.textContent = a.label;
    b.onclick = async () => {
      if (!a.onClick) return close();
      b.disabled = true;
      try { const keep = await a.onClick(wrap.querySelector('.modal-body')); if (keep !== false) close(); }
      catch (err) { toast(err.message, 'error'); }
      finally { b.disabled = false; }
    };
    foot.appendChild(b);
  });
  document.body.appendChild(wrap);
  const first = wrap.querySelector('input,select,textarea');
  if (first) first.focus();
  return { el: wrap, close };
}

export function confirmDialog(title, text, okLabel = 'Confirm', danger = true) {
  return new Promise((resolve) => {
    const m = modal({ title, body: `<p class="secondary" style="margin:0">${text}</p>`, actions: [
      { label: 'Cancel', onClick: () => resolve(false) },
      { label: okLabel, kind: danger ? 'danger' : 'primary', onClick: () => resolve(true) },
    ] });
    m.el.addEventListener('click', (e) => { if (e.target === m.el) resolve(false); });
  });
}

// ------------------------------------------------------------------ charts
export const SERIES = ['#3987e5', '#d95926', '#199e70', '#c98500', '#d55181', '#0ca30c', '#9085e9', '#e66767'];
export const STATUS = { good: '#4cc38a', warning: '#fab219', serious: '#ec835a', critical: '#e5484d' };
// Chart colour roles: one lead (the accent) per chart, everything else in neutral steps.
// Semantic colours only where they carry meaning (a loss tail, a breach).
export const C = {
  lead: '#6fa3f8', leadFill: 'rgba(111,163,248,.16)', leadFaint: 'rgba(111,163,248,.08)',
  neutral: '#3b4252', neutralMid: '#5b6376', neutralLight: '#8a91a3', neutralFill: 'rgba(138,145,163,.45)',
  neg: '#d9545a', pos: '#4cc38a',
};
export function leadGradient(ctx, alpha = 0.22) {
  const c = ctx.chart;
  if (!c.chartArea) return `rgba(111,163,248,${alpha})`;
  const g = c.ctx.createLinearGradient(0, c.chartArea.top, 0, c.chartArea.bottom);
  g.addColorStop(0, `rgba(111,163,248,${alpha})`);
  g.addColorStop(1, 'rgba(111,163,248,0)');
  return g;
}
const charts = new Set();

export function destroyCharts() { charts.forEach((c) => c.destroy()); charts.clear(); }

if (window.Chart) {
  Chart.defaults.color = '#7a8296';
  Chart.defaults.font.family = '"IBM Plex Mono", ui-monospace, Consolas, monospace';
  Chart.defaults.font.size = 11;
  Chart.defaults.borderColor = 'rgba(238,240,245,.06)';
  Chart.defaults.animation.duration = 400;
  Chart.defaults.animation.easing = 'easeOutQuart';
  Chart.defaults.plugins.legend.display = false;
  Object.assign(Chart.defaults.plugins.tooltip, {
    backgroundColor: '#1a1e28', borderColor: 'rgba(238,240,245,.14)', borderWidth: 1, titleColor: '#eef0f5', bodyColor: '#a3a9b8',
    padding: 12, cornerRadius: 8, boxPadding: 4, usePointStyle: true,
    titleFont: { family: '"IBM Plex Sans", system-ui', weight: '500', size: 12 }, bodyFont: { family: '"IBM Plex Mono", monospace', size: 12 },
  });
  Chart.defaults.elements.line.borderWidth = 2;
  Chart.defaults.elements.point.radius = 0;
  Chart.defaults.elements.point.hoverRadius = 4;
  Chart.defaults.elements.bar.borderRadius = 4;
  Chart.defaults.maintainAspectRatio = false;
}

export function chart(canvas, config) {
  if (!window.Chart) {
    canvas.parentElement.innerHTML = '<div class="note">Charts need an internet connection to load the chart library.</div>';
    return null;
  }
  const c = new Chart(canvas, config);
  charts.add(c);
  return c;
}

export const axisMoney = (ccy = state.base) => ({ ticks: { callback: (v) => money(v, '') }, grid: { color: 'rgba(238,240,245,.05)' }, border: { display: false }, title: { display: !!ccy, text: ccy } });
export const lineOpts = (extra = {}) => ({
  interaction: { mode: 'index', intersect: false },
  scales: { x: { grid: { display: false }, ticks: { maxTicksLimit: 8, maxRotation: 0 } }, y: { grid: { color: 'rgba(238,240,245,.05)' }, border: { display: false } } },
  ...extra,
});

export function legend(items) {
  return `<div class="legend">${items.map(([label, color, kind]) => `<span><i class="${kind || ''}" style="background:${color}"></i>${label}</span>`).join('')}</div>`;
}

// Clickable table rows are reachable and operable by keyboard.
new MutationObserver(() => {
  document.querySelectorAll('tr.clickable:not([tabindex])').forEach((tr) => { tr.tabIndex = 0; });
}).observe(document.documentElement, { childList: true, subtree: true });
document.addEventListener('keydown', (e) => {
  if ((e.key === 'Enter' || e.key === ' ') && e.target.matches && e.target.matches('tr.clickable')) { e.preventDefault(); e.target.click(); }
});

// Loads the demo company, first downloading any missing rupee (PKR) history in chunks
export async function loadDemoCompany(button) {
  const label = button ? button.textContent : '';
  for (let i = 0; i < 12; i += 1) {
    const r = await api('/api/rates/refresh-secondary', { method: 'POST' });
    const left = r.PKR ? r.PKR.remaining : 0;
    if (!left) break;
    if (button) button.textContent = `Downloading rupee rates… ${left} days left`;
  }
  if (button) button.textContent = 'Loading the demo company…';
  const res = await api('/api/demo/load', { method: 'POST' });
  if (button) button.textContent = label;
  return res;
}

export function download(url) {
  const a = document.createElement('a');
  a.href = url;
  a.download = '';
  document.body.appendChild(a);
  a.click();
  a.remove();
}
