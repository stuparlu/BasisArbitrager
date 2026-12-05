import { CollectorStatus } from '../../components/collector-status.js';
import { Tabs } from '../../components/tabs.js';
import { h } from '../../core/dom.js';
import { createDashboard } from './views/dashboard.js';
import { createHistory } from './views/history.js';
import { createLive } from './views/live.js';
import { createPairs } from './views/pairs.js';
import { createWatchlist } from './views/watchlist.js';

export const DEFAULT_VIEW = 'dashboard';

/** The arbitrage monitor: one tab per view. Each view is {id, label, el, show(), hide()}; only the active one is shown (and subscribed to live data). */
export function createArbitragePage() {
  let liveTarget = null, current = null;
  const ctx = {
    openLive(target) { liveTarget = target; location.hash = '#arbitrage/live'; },          // "View live" on a market
    takeLiveTarget() { const t = liveTarget; liveTarget = null; return t; },
  };
  const views = new Map([createDashboard(), createWatchlist(), createHistory(), createPairs(ctx), createLive(ctx)]
    .map(v => [v.id, v]));
  const tabs = Tabs({tabs: [...views.values()].map(v => ({id: v.id, label: v.label, href: `#arbitrage/${v.id}`}))});
  views.forEach(v => { v.el.hidden = true; });
  const status = CollectorStatus();                                                         // collector on/off, visible on every tab
  const el = h('div', {}, h('div', {class: 'page-head'}, h('h1', {text: 'Arbitrage'}), status.el), tabs.el, [...views.values()].map(v => v.el));

  return {
    el,
    /** sub: view id from the URL (unknown or empty falls back to the dashboard). Calling it again for the same view reloads it. */
    show(sub) {
      const view = views.get(sub) ?? views.get(DEFAULT_VIEW);
      if (current && current !== view) { current.hide(); current.el.hidden = true; }
      current = view; view.el.hidden = false; tabs.setActive(view.id);
      status.start(); view.show();
    },
    hide() { status.stop(); if (current) { current.hide(); current.el.hidden = true; current = null; } },
  };
}
