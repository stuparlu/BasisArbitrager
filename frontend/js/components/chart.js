import { h, esc } from '../core/dom.js';
import { fmt, fmtTime } from '../core/format.js';

export const COLORS = ['#58a6ff', '#f0883e', '#3fb950', '#d2a8ff', '#ff7b72', '#e3b341', '#79c0ff', '#a5d6ff'];

/** Colour key for a chart: one swatch + name per series. */
export const Legend = names => h('div', {class: 'legend'}, names.map((n, k) => h('span', {}, h('i', {style: {background: COLORS[k % COLORS.length]}}), n)));

/** Canvas line chart with grid, reference lines and a hover tooltip. Returns {el, draw(ts, series, refs, digits)};
 *  draw only after `el` is in a visible page (it measures its size). series: [{name, values}], refs: [{y, color, dash?}]. */
export function LineChart({tall = false} = {}) {
  const cv = h('canvas'), tip = h('div', {class: 'tip', hidden: true});
  const el = h('div', {class: ['chartbox', tall && 'chartbox--tall']}, cv, tip);

  function draw(ts, series, refs = [], digits = 2) {
    const dpr = window.devicePixelRatio || 1, W = cv.clientWidth, H = cv.clientHeight;
    cv.width = W * dpr; cv.height = H * dpr;
    const g = cv.getContext('2d'); g.scale(dpr, dpr); g.clearRect(0, 0, W, H);
    const L = 66, R = 12, T = 8, B = 24, vals = series.flatMap(s => s.values).filter(v => v != null).concat(refs.map(r => r.y));
    g.font = '11px system-ui'; g.fillStyle = '#8b949e'; g.textBaseline = 'middle';
    if (!ts.length || !vals.length) { g.textAlign = 'center'; g.fillText('no data in this range yet', W / 2, H / 2); cv.onmousemove = cv.onmouseleave = null; tip.hidden = true; return; }
    let lo = Math.min(...vals), hi = Math.max(...vals); if (lo === hi) { lo -= 1; hi += 1; } const pad = (hi - lo) * 0.08; lo -= pad; hi += pad;
    const t0 = ts[0], t1 = ts[ts.length - 1], span = Math.max(t1 - t0, 1);
    const X = t => ts.length === 1 ? L + (W - L - R) / 2 : L + (t - t0) / span * (W - L - R), Y = v => T + (hi - v) / (hi - lo) * (H - T - B);
    g.textAlign = 'right'; g.strokeStyle = '#2a3140'; g.lineWidth = 1;
    for (let i = 0; i <= 4; i++) { const v = lo + (hi - lo) * i / 4, y = Y(v); g.beginPath(); g.moveTo(L, y); g.lineTo(W - R, y); g.stroke(); g.fillText(v.toLocaleString(undefined, {minimumFractionDigits: digits, maximumFractionDigits: digits}), L - 6, y); }
    g.textAlign = 'center'; for (let i = 0; i <= 4; i++) { const t = t0 + span * i / 4; g.fillText(fmtTime(t, span), Math.min(Math.max(X(t), L + 36), W - R - 44), H - 8); }
    refs.forEach(r => { g.strokeStyle = r.color; g.setLineDash(r.dash || []); g.beginPath(); g.moveTo(L, Y(r.y)); g.lineTo(W - R, Y(r.y)); g.stroke(); g.setLineDash([]); });
    series.forEach((s, k) => {
      g.strokeStyle = COLORS[k % COLORS.length]; g.fillStyle = g.strokeStyle; g.lineWidth = 1.6; g.beginPath(); let pen = false;
      s.values.forEach((v, i) => { if (v == null) { pen = false; return; } const x = X(ts[i]), y = Y(v); if (pen) g.lineTo(x, y); else { g.moveTo(x, y); pen = true; } });
      g.stroke(); if (ts.length < 60) s.values.forEach((v, i) => { if (v != null) { g.beginPath(); g.arc(X(ts[i]), Y(v), 2.2, 0, 7); g.fill(); } });
    });
    cv.onmousemove = e => {
      const x = e.offsetX; let best = 0, bd = 1e12; ts.forEach((t, i) => { const d = Math.abs(X(t) - x); if (d < bd) { bd = d; best = i; } });
      tip.innerHTML = `<b>${esc(new Date(ts[best]).toLocaleString())}</b>` + series.map((s, k) => `<div><i style="background:${COLORS[k % COLORS.length]};display:inline-block;width:8px;height:8px;border-radius:2px;margin-right:5px"></i>${esc(s.name)}: ${s.values[best] == null ? '–' : fmt(s.values[best], digits)}</div>`).join('');
      tip.hidden = false; const tx = X(ts[best]); tip.style.left = (tx > W / 2 ? tx - tip.offsetWidth - 10 : tx + 10) + 'px'; tip.style.top = '10px';
    };
    cv.onmouseleave = () => { tip.hidden = true; };
  }
  return {el, draw};
}
