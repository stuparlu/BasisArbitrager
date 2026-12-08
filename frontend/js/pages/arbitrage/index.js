import { CollectorStatus } from '../../components/collector-status.js';
import { Tabs } from '../../components/tabs.js';
import { h } from '../../core/dom.js';
import { Page } from '../../core/page.js';
import { S } from '../../strings.js';
import { DashboardView } from './views/dashboard.js';
import { EventsView } from './views/events.js';
import { HistoryView } from './views/history.js';
import { LiveView } from './views/live.js';
import { OpportunitiesView } from './views/opportunities.js';
import { PairsView } from './views/pairs.js';

export const DEFAULT_VIEW = 'dashboard';
const VIEW_ALIASES = {watchlist: 'opportunities', triangular: 'opportunities'};          // old URLs keep working

/** The arbitrage monitor: one tab per view. Each view is a View subclass; only the active one is shown (and subscribed to live data). */
export class ArbitragePage extends Page {
  constructor() {
    super();
    let liveTarget = null;
    const ctx = {
      openLive(target) { liveTarget = target; location.hash = '#arbitrage/live'; },          // "View live" on a market
      takeLiveTarget() { const t = liveTarget; liveTarget = null; return t; },
    };
    this.views = new Map([new DashboardView(), new OpportunitiesView(), new EventsView(), new HistoryView(), new PairsView(ctx), new LiveView(ctx)]
      .map(v => [v.id, v]));
    this.current = null;
    this.tabs = Tabs({tabs: [...this.views.values()].map(v => ({id: v.id, label: v.label, href: `#arbitrage/${v.id}`}))});
    this.views.forEach(v => { v.el.hidden = true; });
    this.status = CollectorStatus();                                                         // collector on/off, visible on every tab
    this.el = h('div', {}, h('div', {class: 'page-head'}, h('h1', {text: S.nav.pages.arbitrage}), this.status.el), this.tabs.el, [...this.views.values()].map(v => v.el));
  }

  /** sub: view id from the URL (unknown or empty falls back to the dashboard). Calling it again for the same view reloads it. */
  onShow(sub) {
    if (sub === 'triangular') history.replaceState(null, '', '#arbitrage/opportunities/triangular');   // old top-level tab
    sub = VIEW_ALIASES[sub] ?? sub;
    const view = this.views.get(sub) ?? this.views.get(DEFAULT_VIEW);
    if (this.current && this.current !== view) { this.current.hide(); this.current.el.hidden = true; }
    this.current = view; view.el.hidden = false; this.tabs.setActive(view.id);
    this.status.start(); view.show();
  }

  onHide() { this.status.stop(); if (this.current) { this.current.hide(); this.current.el.hidden = true; this.current = null; } }
}
