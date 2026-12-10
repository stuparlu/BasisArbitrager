import { CollectorStatus } from '../../components/feedback/collector-status.js';
import { Tabs } from '../../components/shell/tabs.js';
import { h } from '../../core/dom/build.js';
import { Page } from '../../core/view/page.js';
import { S } from '../../common/literals/index.js';
import {RouteLiterals} from '../../common/literals/routes/RouteLiterals.js';
import { DashboardView } from './views/dashboard/index.js';
import { EventsView } from './views/events/index.js';
import { HistoryView } from './views/history/index.js';
import { LiveView } from './views/live/index.js';
import { OpportunitiesView } from './views/opportunities/index.js';
import { PairsView } from './views/pairs/index.js';

export const DEFAULT_VIEW = RouteLiterals.DEFAULT_VIEW.arbitrage;
const VIEW_ALIASES = RouteLiterals.ARBITRAGE_ALIASES;          // old URLs keep working

/** The arbitrage monitor: one tab per view. Each view is a View subclass; only the active one is shown (and subscribed to live data). */
export class ArbitragePage extends Page {
  constructor() {
    super();
    let liveTarget = null;
    const ctx = {
      openLive(target) { liveTarget = target; location.hash = RouteLiterals.href(RouteLiterals.PAGES.arbitrage, RouteLiterals.VIEWS.arbitrage.live); },          // "View live" on a market
      takeLiveTarget() { const t = liveTarget; liveTarget = null; return t; },
    };
    this.views = new Map([new DashboardView(), new OpportunitiesView(), new EventsView(), new HistoryView(), new PairsView(ctx), new LiveView(ctx)]
      .map(v => [v.id, v]));
    this.current = null;
    this.tabs = Tabs({tabs: [...this.views.values()].map(v => ({id: v.id, label: v.label, href: RouteLiterals.href(RouteLiterals.PAGES.arbitrage, v.id)}))});
    this.views.forEach(v => { v.el.hidden = true; });
    this.status = CollectorStatus();                                                         // collector on/off, visible on every tab
    this.el = h('div', {}, h('div', {class: 'page-head'}, h('h1', {text: S.titles.nav.pages.arbitrage}), this.status.el), this.tabs.el, [...this.views.values()].map(v => v.el));
  }

  /** sub: view id from the URL (unknown or empty falls back to the dashboard). Calling it again for the same view reloads it. */
  onShow(sub) {
    if (sub === RouteLiterals.VIEWS.arbitrage.triangular) history.replaceState(null, '', RouteLiterals.href(RouteLiterals.PAGES.arbitrage, RouteLiterals.VIEWS.arbitrage.opportunities, RouteLiterals.VIEWS.arbitrage.triangular));   // old top-level tab
    sub = VIEW_ALIASES[sub] ?? sub;
    const view = this.views.get(sub) ?? this.views.get(DEFAULT_VIEW);
    if (this.current && this.current !== view) { this.current.hide(); this.current.el.hidden = true; }
    this.current = view; view.el.hidden = false; this.tabs.setActive(view.id);
    this.status.start(); view.show();
  }

  onHide() { this.status.stop(); if (this.current) { this.current.hide(); this.current.el.hidden = true; this.current = null; } }
}
