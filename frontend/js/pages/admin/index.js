import { Tabs } from '../../components/tabs.js';
import { h } from '../../core/dom.js';
import { createAccount } from './views/account.js';
import { createAccounts } from './views/accounts.js';
import { createExchanges } from './views/exchanges.js';
import { createGeneral } from './views/general.js';
import { createTokens } from './views/tokens.js';
import { createSettings } from './views/settings.js';
import { createUsers } from './views/users.js';

export const DEFAULT_VIEW = 'general';
const USER_VIEWS = ['accounts', 'login'];          // what a normal user may open

/** Administration: overview + collector, users, exchanges, tokens, accounts & credentials, settings. One tab per view; each view is {id, label, el, show(), hide()}. */
export function createAdminPage({isAdmin = true} = {}) {
  let current = null;
  const all = [createGeneral(), createUsers(), createExchanges(), createTokens(), createAccounts(), createSettings(), createAccount()];
  const views = new Map(all.filter(v => isAdmin || USER_VIEWS.includes(v.id)).map(v => [v.id, v]));
  const home = isAdmin ? DEFAULT_VIEW : 'accounts';
  const tabs = Tabs({tabs: [...views.values()].map(v => ({id: v.id, label: v.label, href: `#admin/${v.id}`}))});
  views.forEach(v => { v.el.hidden = true; });
  const el = h('div', {}, h('h1', {text: isAdmin ? 'Admin' : 'Account'}), tabs.el, [...views.values()].map(v => v.el));

  return {
    el,
    /** sub: view id from the URL (unknown or empty falls back to the overview). Calling it again for the same view reloads it. */
    show(sub) {
      const view = views.get(sub) ?? views.get(home);
      if (current && current !== view) { current.hide(); current.el.hidden = true; }
      current = view; view.el.hidden = false; tabs.setActive(view.id);
      view.show();
    },
    hide() { if (current) { current.hide(); current.el.hidden = true; current = null; } },
  };
}
