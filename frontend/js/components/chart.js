import { h, esc } from '../core/dom.js';
import { S } from '../strings.js';
import { fmt, fmtTime } from '../core/format.js';
import { panView, zoomView } from '../core/viewport.js';

const COLORS = ['#58a6ff', '#f0883e', '#3fb950', '#d2a8ff', '#ff7b72', '#e3b341', '#79c0ff', '#a5d6ff'];
const L = 66, R = 12, T = 8, B = 24;                                  // plot margins (px)

/** Colour key for a chart: one swatch + name per series. */
export const Legend = names => h('div', {class: 'legend'}, names.map((n, k) => h('span', {}, h('i', {style: {background: COLORS[k % COLORS.length]}}), n)));

/** Canvas line chart with grid, reference lines and a hover tooltip. Returns {el, draw(ts, series, refs, digits), setView(v), setLimits(lim)}.
 *  draw only after `el` is in a visible page (it measures its size). series: [{name, values}], refs: [{y, color, dash?}]; `digits` = decimals (number) or a formatter `v -> string`.
 *  Zoomable mode (`interactive`): wheel = zoom around the cursor, drag = pan, two fingers = pinch, double click = `onReset()`.
 *  The chart owns no state: a gesture only calls `onView({from, to})` with the new view; the owner then calls `setView` (and refetches data).
 *  The view {from, to} (unix ms) is the visible x range (null = all data); the y axis fits the points inside it. `setLimits({min, max})` bounds gestures. */
export function LineChart({tall = false, interactive = false, onView = null, onReset = null, minSpan = 30_000} = {}) {
  const cv = h('canvas'), tip = h('div', {class: 'tip', hidden: true});
  const el = h('div', {class: ['chartbox', tall && 'chartbox--tall', interactive && 'chartbox--zoom']}, cv, tip);
  let last = null, view = null, limits = null;                         // last = arguments of the latest draw(), kept so setView can redraw at once

  const plotW = () => Math.max(cv.clientWidth - L - R, 1);
  const frac = x => Math.min(Math.max((x - L) / plotW(), 0), 1);
  const viewNow = () => view ?? (last && last.ts.length ? {from: last.ts[0], to: last.ts[last.ts.length - 1]} : null);

  function draw(ts, series, refs = [], digits = 2) {
    last = {ts, series, refs, digits};
    const label = typeof digits === 'function' ? digits : v => fmt(v, digits);
    const dpr = window.devicePixelRatio || 1, W = cv.clientWidth, H = cv.clientHeight;
    cv.width = W * dpr; cv.height = H * dpr;
    const g = cv.getContext('2d'); g.scale(dpr, dpr); g.clearRect(0, 0, W, H);
    g.font = '11px system-ui'; g.fillStyle = '#8b949e'; g.textBaseline = 'middle';
    const t0 = view ? view.from : ts[0], t1 = view ? view.to : ts[ts.length - 1];
    const inView = ts.map(t => t >= t0 && t <= t1), vals = series.flatMap(s => s.values.filter((v, i) => v != null && inView[i])).concat(refs.map(r => r.y));
    if (!ts.length || vals.length === refs.length) {
      g.textAlign = 'center'; g.fillText(ts.length ? S.components.chart.msg.noDataView : S.components.chart.msg.noDataRange, W / 2, H / 2); tip.hidden = true;
      cv.onmousemove = cv.onmouseleave = null; return;
    }
    let lo = Math.min(...vals), hi = Math.max(...vals); if (lo === hi) { lo -= 1; hi += 1; } const pad = (hi - lo) * 0.08; lo -= pad; hi += pad;
    const span = Math.max(t1 - t0, 1), single = !view && ts.length === 1;
    const X = t => single ? L + (W - L - R) / 2 : L + (t - t0) / span * (W - L - R), Y = v => T + (hi - v) / (hi - lo) * (H - T - B);
    g.textAlign = 'right'; g.strokeStyle = '#2a3140'; g.lineWidth = 1;
    for (let i = 0; i <= 4; i++) { const v = lo + (hi - lo) * i / 4, y = Y(v); g.beginPath(); g.moveTo(L, y); g.lineTo(W - R, y); g.stroke(); g.fillText(label(v), L - 6, y); }
    g.textAlign = 'center'; for (let i = 0; i <= 4; i++) { const t = t0 + span * i / 4; g.fillText(fmtTime(t, span), Math.min(Math.max(X(t), L + 36), W - R - 44), H - 8); }
    g.save(); g.beginPath(); g.rect(L, 0, W - L - R, H - B + 4); g.clip();         // lines of points outside the view must not spill over the axes
    refs.forEach(r => { g.strokeStyle = r.color; g.setLineDash(r.dash || []); g.beginPath(); g.moveTo(L, Y(r.y)); g.lineTo(W - R, Y(r.y)); g.stroke(); g.setLineDash([]); });
    const shown = inView.filter(Boolean).length;
    series.forEach((s, k) => {
      g.strokeStyle = COLORS[k % COLORS.length]; g.fillStyle = g.strokeStyle; g.lineWidth = 1.6; g.beginPath(); let pen = false;
      s.values.forEach((v, i) => { if (v == null) { pen = false; return; } const x = X(ts[i]), y = Y(v); if (pen) g.lineTo(x, y); else { g.moveTo(x, y); pen = true; } });
      g.stroke(); if (shown < 60) s.values.forEach((v, i) => { if (v != null && inView[i]) { g.beginPath(); g.arc(X(ts[i]), Y(v), 2.2, 0, 7); g.fill(); } });
    });
    g.restore();
    cv.onmousemove = e => {
      if (dragging) return;
      const x = e.offsetX; let best = -1, bd = 1e12; ts.forEach((t, i) => { if (!inView[i]) return; const d = Math.abs(X(t) - x); if (d < bd) { bd = d; best = i; } });
      if (best < 0) { tip.hidden = true; return; }
      tip.innerHTML = `<b>${esc(new Date(ts[best]).toLocaleString())}</b>` + series.map((s, k) => `<div><i style="background:${COLORS[k % COLORS.length]};display:inline-block;width:8px;height:8px;border-radius:2px;margin-right:5px"></i>${esc(s.name)}: ${s.values[best] == null ? S.components.chart.msg.noValue : label(s.values[best])}</div>`).join('');
      tip.hidden = false; const tx = X(ts[best]); tip.style.left = (tx > W / 2 ? tx - tip.offsetWidth - 10 : tx + 10) + 'px'; tip.style.top = '10px';
    };
    cv.onmouseleave = () => { tip.hidden = true; };
  }

  // ---- gestures (interactive only)
  let dragging = false; const pointers = new Map();
  if (interactive) {
    const emit = v => { if (v && onView) onView(v); };
    cv.addEventListener('wheel', e => {
      const v = viewNow(); if (!v || !limits) return; e.preventDefault();
      emit(zoomView(v, limits, frac(e.offsetX), Math.exp(e.deltaY * (e.deltaMode === 1 ? 0.03 : 0.0015)), minSpan));
    }, {passive: false});
    let start = null;                                                  // {view, x, d, mid} at the moment the gesture began
    const reset = () => { const [a, b] = [...pointers.values()]; start = {view: viewNow(), x: a?.x, d: b ? Math.hypot(a.x - b.x, a.y - b.y) : 0, mid: b ? (a.x + b.x) / 2 : 0}; };
    cv.addEventListener('pointerdown', e => { if (!limits) return; cv.setPointerCapture(e.pointerId); pointers.set(e.pointerId, {x: e.offsetX, y: e.offsetY}); dragging = true; tip.hidden = true; reset(); });
    cv.addEventListener('pointermove', e => {
      if (!pointers.has(e.pointerId) || !start?.view) return;
      pointers.set(e.pointerId, {x: e.offsetX, y: e.offsetY});
      const sv = start.view, span = sv.to - sv.from;
      if (pointers.size >= 2) { const [a, b] = [...pointers.values()], d = Math.hypot(a.x - b.x, a.y - b.y) || 1; emit(zoomView(sv, limits, frac(start.mid), start.d / d, minSpan)); }
      else emit(panView(sv, limits, -(e.offsetX - start.x) / plotW() * span, minSpan));
    });
    const up = e => { pointers.delete(e.pointerId); if (pointers.size) reset(); else dragging = false; };
    cv.addEventListener('pointerup', up); cv.addEventListener('pointercancel', up);
    cv.addEventListener('dblclick', () => onReset && onReset());
  }

  return {
    el, draw,
    setView(v, redraw = true) { view = v; if (redraw && last) draw(last.ts, last.series, last.refs, last.digits); },
    setLimits(l) { limits = l; },
  };
}
