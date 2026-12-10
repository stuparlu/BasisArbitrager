import { S, fill } from '../../../../common/literals/index.js';
import { h } from '../../../../core/dom/build.js';
import { View } from '../../../../core/view/view.js';
import { session } from '../../../../core/state/session.js';
import { CrossExchangeView } from './cross-exchange/index.js';
import { TriangularView } from './triangular/index.js';
import {RouteLiterals} from '../../../../common/literals/routes/RouteLiterals.js';

/** Opportunities of the active user: two subtabs, each a View of its own — Cross-Exchange (one pair on several exchanges) and
 *  Triangular (three markets of one exchange). This view is only the tab chrome and the switch; the URL keeps the choice
 *  (#arbitrage/opportunities/triangular), and only the visible subtab is subscribed to live data. */
export class OpportunitiesView extends View {
  constructor() {
    super({id: RouteLiterals.VIEWS.arbitrage.opportunities, label: S.titles.nav.tabs.arbitrage.opportunities});
    const scope = h('span', {class: 'mut', text: session.user ? fill(S.messages.opportunities.msg.scope, {user: session.user.username}) : ''});   // "(user)" in the page heading
    this.cross = new CrossExchangeView();
    this.tri = new TriangularView();
    const tabCross = h('a', {class: 'tabs__tab is-active', href: RouteLiterals.href(RouteLiterals.PAGES.arbitrage, RouteLiterals.VIEWS.arbitrage.opportunities), text: S.titles.opportunities.subtab.crossExchange});
    const tabTri = h('a', {class: 'tabs__tab', href: RouteLiterals.href(RouteLiterals.PAGES.arbitrage, RouteLiterals.VIEWS.arbitrage.opportunities, RouteLiterals.VIEWS.arbitrage.triangular), text: S.titles.nav.tabs.arbitrage.triangular});
    this.tri.el.hidden = true;
    this.el = h('section', {}, h('h1', {}, S.titles.nav.tabs.arbitrage.opportunities + ' ', scope), h('nav', {class: 'tabs'}, tabCross, tabTri), this.cross.el, this.tri.el);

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
