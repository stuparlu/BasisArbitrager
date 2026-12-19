import { Tabs } from '../../components/shell/tabs.js';
import { h } from '../../core/dom/build.js';
import { Page } from '../../core/view/page.js';
import { S } from '../../common/literals/index.js';
import {RouteLiterals} from '../../common/literals/routes/RouteLiterals.js';
import { AccountView } from './views/account.js';
import { AccountsView } from './views/accounts.js';
import { ExchangesView } from './views/exchanges.js';
import { GeneralView } from './views/general.js';
import { NotifiersView } from './views/notifiers.js';
import { SettingsView } from './views/settings.js';
import { TokensView } from './views/tokens.js';
import { UsersView } from './views/users.js';

export const DEFAULT_VIEW = RouteLiterals.DEFAULT_VIEW.admin;
const USER_VIEWS = RouteLiterals.USER_VIEWS;          // what a normal user may open

/** Administration: overview + collector, users, exchanges, tokens, accounts & credentials, settings. One tab per View subclass. */
export class AdminPage extends Page {
  constructor({isAdmin = true} = {}) {
    super();
    const all = [new GeneralView(), new UsersView(), new ExchangesView(), new TokensView(), new NotifiersView(), new AccountsView(), new SettingsView(), new AccountView()];
    this.views = new Map(all.filter(v => isAdmin || USER_VIEWS.includes(v.id)).map(v => [v.id, v]));
    this.current = null;
    this.home = isAdmin ? DEFAULT_VIEW : RouteLiterals.USER_HOME;
    this.tabs = Tabs({tabs: [...this.views.values()].map(v => ({id: v.id, label: v.label, href: RouteLiterals.href(RouteLiterals.PAGES.admin, v.id)}))});
    this.views.forEach(v => { v.el.hidden = true; });
    this.el = h('div', {}, h('h1', {text: isAdmin ? S.titles.nav.pages.admin : S.titles.nav.pages.account}), this.tabs.el, [...this.views.values()].map(v => v.el));
  }

  /** sub: view id from the URL (unknown or empty falls back to the overview). Calling it again for the same view reloads it. */
  onShow(sub) {
    const view = this.views.get(sub) ?? this.views.get(this.home);
    if (this.current && this.current !== view) { this.current.hide(); this.current.el.hidden = true; }
    this.current = view; view.el.hidden = false; this.tabs.setActive(view.id);
    view.show();
  }

  onHide() { if (this.current) { this.current.hide(); this.current.el.hidden = true; this.current = null; } }
}
