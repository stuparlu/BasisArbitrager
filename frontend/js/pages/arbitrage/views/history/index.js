import { S } from '../../../../common/literals/index.js';
import { h } from '../../../../core/dom/build.js';
import { View } from '../../../../core/view/view.js';
import { CrossExchangeHistoryView } from './cross-exchange/index.js';
import { TriangularHistoryView } from './triangular/index.js';
import {RouteLiterals} from '../../../../common/literals/routes/RouteLiterals.js';

/** History: two subtabs, each a View of its own — Cross-Exchange (price and net-gap charts of one watchlist row) and Triangular
 *  (the stored triangles/windows of one triangular opportunity). This view is only the tab chrome and the switch; the URL keeps
 *  the choice (#arbitrage/history/triangular), and only the visible subtab is subscribed to the collector's state push. */
export class HistoryView extends View {
  constructor() {
    super({id: RouteLiterals.VIEWS.arbitrage.history, label: S.titles.nav.tabs.arbitrage.history});
    this.cross = new CrossExchangeHistoryView();
    this.tri = new TriangularHistoryView();
    const tabCross = h('a', {class: 'tabs__tab is-active', href: RouteLiterals.href(RouteLiterals.PAGES.arbitrage, RouteLiterals.VIEWS.arbitrage.history), text: S.titles.opportunities.subtab.crossExchange});
    const tabTri = h('a', {class: 'tabs__tab', href: RouteLiterals.href(RouteLiterals.PAGES.arbitrage, RouteLiterals.VIEWS.arbitrage.history, RouteLiterals.VIEWS.arbitrage.triangular), text: S.titles.nav.tabs.arbitrage.triangular});
    this.tri.el.hidden = true;
    this.el = h('section', {}, h('h1', {text: S.titles.nav.tabs.arbitrage.history}), h('nav', {class: 'tabs'}, tabCross, tabTri), this.cross.el, this.tri.el);

    const selectTab = tab => {
      const tri = tab === 'tri';
      tabCross.classList.toggle('is-active', !tri);
      tabTri.classList.toggle('is-active', tri);
      this.cross.el.hidden = tri; this.tri.el.hidden = !tri;
      if (tri) { this.cross.hide(); this.tri.show(); } else { this.tri.hide(); this.cross.show(); }
    };

    this.onShow = () => selectTab(location.hash.split(RouteLiterals.SEPARATOR)[2] === RouteLiterals.VIEWS.arbitrage.triangular ? 'tri' : 'cross');
    this.onHide = () => { this.cross.hide(); this.tri.hide(); };
  }
}
