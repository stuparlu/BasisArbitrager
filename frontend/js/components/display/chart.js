import { h, esc } from '../../core/dom/build.js';
import { S } from '../../common/literals/index.js';
import { fmt, fmtTime } from '../../common/format/index.js';
import { panView, zoomView } from './viewport.js';
import {ColourLiterals} from '../../common/literals/colours/ColourLiterals.js';
import {CountLiterals} from '../../common/literals/counts/CountLiterals.js';
import {DimensionLiterals} from '../../common/literals/dimensions/DimensionLiterals.js';
import {RatioLiterals} from '../../common/literals/ratios/RatioLiterals.js';
import {TimeLiterals} from '../../common/literals/time/TimeLiterals.js';

const L = DimensionLiterals.CHART_PLOT_LEFT, R = DimensionLiterals.CHART_PLOT_RIGHT,
      T = DimensionLiterals.CHART_PLOT_TOP, B = DimensionLiterals.CHART_PLOT_BOTTOM;   // plot margins (px)

/** Colour key for a chart: one swatch + name per series. */
export const Legend = names => h('div', {class: 'legend'}, names.map((n, k) => h('span', {}, h('i', {style: {background: ColourLiterals.SERIES[k % ColourLiterals.SERIES.length]}}), n)));

/** Canvas line chart with grid, reference lines and a hover tooltip. Returns {el, draw(ts, series, refs, digits), setView(v), setLimits(lim)}.
 *  draw only after `el` is in a visible page (it measures its size). series: [{name, values}], refs: [{y, color, dash?}]; `digits` = decimals (number) or a formatter `v -> string`.
 *  Zoomable mode (`interactive`): wheel = zoom around the cursor, drag = pan, two fingers = pinch, double click = `onReset()`.
 *  The chart owns no state: a gesture only calls `onView({from, to})` with the new view; the owner then calls `setView` (and refetches data).
 *  The view {from, to} (unix ms) is the visible x range (null = all data); the y axis fits the points inside it. `setLimits({min, max})` bounds gestures.
 *  Sizes, counts and colours come from common/literals (dimensions, counts, ratios, colours); the muted text and grid colours are CSS tokens. */
export function LineChart({tall = false, interactive = false, onView = null, onReset = null, minSpan = TimeLiterals.CHART_MIN_SPAN_MS} = {}) {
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
    g.font = DimensionLiterals.CHART_FONT; g.fillStyle = ColourLiterals.token(ColourLiterals.TOKEN_MUTED); g.textBaseline = 'middle';
    const t0 = view ? view.from : ts[0], t1 = view ? view.to : ts[ts.length - 1];
    const inView = ts.map(t => t >= t0 && t <= t1), vals = series.flatMap(s => s.values.filter((v, i) => v != null && inView[i])).concat(refs.map(r => r.y));
    if (!ts.length || vals.length === refs.length) {
      g.textAlign = 'center'; g.fillText(ts.length ? S.messages.components.chart.msg.noDataView : S.messages.components.chart.msg.noDataRange, W / 2, H / 2); tip.hidden = true;
      cv.onmousemove = cv.onmouseleave = null; return;
    }
    let lo = Math.min(...vals), hi = Math.max(...vals); if (lo === hi) { lo -= 1; hi += 1; } const pad = (hi - lo) * RatioLiterals.CHART_Y_PADDING; lo -= pad; hi += pad;
    const span = Math.max(t1 - t0, 1), single = !view && ts.length === 1;
    const X = t => single ? L + (W - L - R) / 2 : L + (t - t0) / span * (W - L - R), Y = v => T + (hi - v) / (hi - lo) * (H - T - B);
    g.textAlign = 'right'; g.strokeStyle = ColourLiterals.token(ColourLiterals.TOKEN_BORDER); g.lineWidth = DimensionLiterals.CHART_AXIS_WIDTH;
    for (let i = 0; i <= CountLiterals.CHART_TICKS; i++) { const v = lo + (hi - lo) * i / CountLiterals.CHART_TICKS, y = Y(v); g.beginPath(); g.moveTo(L, y); g.lineTo(W - R, y); g.stroke(); g.fillText(label(v), L - DimensionLiterals.CHART_LABEL_GAP, y); }
    g.textAlign = 'center'; for (let i = 0; i <= CountLiterals.CHART_TICKS; i++) { const t = t0 + span * i / CountLiterals.CHART_TICKS; g.fillText(fmtTime(t, span), Math.min(Math.max(X(t), L + DimensionLiterals.CHART_LABEL_CLAMP_LEFT), W - R - DimensionLiterals.CHART_LABEL_CLAMP_RIGHT), H - DimensionLiterals.CHART_LABEL_BOTTOM); }
    g.save(); g.beginPath(); g.rect(L, 0, W - L - R, H - B + DimensionLiterals.CHART_CLIP_EXTRA); g.clip();         // lines of points outside the view must not spill over the axes
    refs.forEach(r => { g.strokeStyle = r.color; g.setLineDash(r.dash || []); g.beginPath(); g.moveTo(L, Y(r.y)); g.lineTo(W - R, Y(r.y)); g.stroke(); g.setLineDash([]); });
    const shown = inView.filter(Boolean).length;
    series.forEach((s, k) => {
      g.strokeStyle = ColourLiterals.SERIES[k % ColourLiterals.SERIES.length]; g.fillStyle = g.strokeStyle; g.lineWidth = DimensionLiterals.CHART_LINE_WIDTH; g.beginPath(); let pen = false;
      s.values.forEach((v, i) => { if (v == null) { pen = false; return; } const x = X(ts[i]), y = Y(v); if (pen) g.lineTo(x, y); else { g.moveTo(x, y); pen = true; } });
      g.stroke(); if (shown < CountLiterals.CHART_POINT_LIMIT) s.values.forEach((v, i) => { if (v != null && inView[i]) { g.beginPath(); g.arc(X(ts[i]), Y(v), DimensionLiterals.CHART_POINT_RADIUS, 0, RatioLiterals.FULL_TURN); g.fill(); } });
    });
    g.restore();
    cv.onmousemove = e => {
      if (dragging) return;
      const x = e.offsetX; let best = -1, bd = Number.MAX_SAFE_INTEGER; ts.forEach((t, i) => { if (!inView[i]) return; const d = Math.abs(X(t) - x); if (d < bd) { bd = d; best = i; } });
      if (best < 0) { tip.hidden = true; return; }
      const swatch = `display:inline-block;width:${DimensionLiterals.CHART_SWATCH_SIZE}px;height:${DimensionLiterals.CHART_SWATCH_SIZE}px;border-radius:${DimensionLiterals.CHART_SWATCH_RADIUS}px;margin-right:${DimensionLiterals.CHART_SWATCH_MARGIN}px`;
      tip.innerHTML = `<b>${esc(new Date(ts[best]).toLocaleString())}</b>` + series.map((s, k) => `<div><i style="background:${ColourLiterals.SERIES[k % ColourLiterals.SERIES.length]};${swatch}"></i>${esc(s.name)}: ${s.values[best] == null ? S.messages.components.chart.msg.noValue : label(s.values[best])}</div>`).join('');
      tip.hidden = false; const tx = X(ts[best]); tip.style.left = (tx > W / 2 ? tx - tip.offsetWidth - DimensionLiterals.CHART_TOOLTIP_GAP : tx + DimensionLiterals.CHART_TOOLTIP_GAP) + 'px'; tip.style.top = DimensionLiterals.CHART_TOOLTIP_TOP + 'px';
    };
    cv.onmouseleave = () => { tip.hidden = true; };
  }

  // ---- gestures (interactive only)
  let dragging = false; const pointers = new Map();
  if (interactive) {
    const emit = v => { if (v && onView) onView(v); };
    cv.addEventListener('wheel', e => {
      const v = viewNow(); if (!v || !limits) return; e.preventDefault();
      const step = e.deltaMode === 1 ? RatioLiterals.CHART_WHEEL_ZOOM_STEP : RatioLiterals.CHART_WHEEL_ZOOM_STEP_FINE;
      emit(zoomView(v, limits, frac(e.offsetX), Math.exp(e.deltaY * step), minSpan));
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
