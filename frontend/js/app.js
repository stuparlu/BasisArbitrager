import { Sidebar } from './components/sidebar.js';
import { h } from './core/dom.js';
import { chooseUser, session } from './core/session.js';
import { createAdminPage } from './pages/admin/index.js';
import { createArbitragePage } from './pages/arbitrage/index.js';

/** Old single-level URLs (#dashboard, #credentials, ...) still work: they open the matching Arbitrage tab. */
const LEGACY = {dashboard: 'dashboard', watchlist: 'watchlist', history: 'history', pairs: 'pairs', live: 'live', exchanges: 'exchanges', users: 'users', credentials: 'accounts'};

const NAV = [
  {id: 'arbitrage', label: 'Arbitrage', icon: '⇄', href: '#arbitrage'},
  {id: 'admin', label: 'Admin', icon: '⚙', href: '#admin'},
];

export async function startApp(root = document.body) {
  await chooseUser();

  const pages = {arbitrage: createArbitragePage(), admin: createAdminPage()};
  const userName = h('b', {text: '–'});
  const switchLink = h('a', {href: '#', text: 'switch', onClick: e => { e.preventDefault(); chooseUser(true); }});
  const sidebar = Sidebar({brand: 'trade-hydra', subtitle: 'database v0.1', items: NAV, footer: ['Active user', h('br'), userName, ' ', switchLink]});
  const main = h('main', {}, Object.values(pages).map(p => p.el));
  root.append(sidebar.el, main);

  let current = null;
  function route() {
    const [first, second] = (location.hash || '').replace(/^#\/?/, '').split('/');
    const legacy = LEGACY[first];
    const id = legacy ? 'arbitrage' : pages[first] ? first : 'arbitrage', sub = legacy ?? second;
    if (current && current !== id) pages[current].hide();
    current = id; sidebar.setActive(id);
    Object.entries(pages).forEach(([k, p]) => { p.el.hidden = k !== id; });
    pages[id].show(sub);
  }

  let shownUser = session.activeId;
  session.onChange(() => {
    userName.textContent = session.user ? `${session.user.name} (id ${session.user.id})` : session.users.length ? '–' : 'none';
    if (session.activeId !== shownUser) { shownUser = session.activeId; route(); }          // another user: every view reloads for them
  });
  userName.textContent = session.user ? `${session.user.name} (id ${session.user.id})` : 'none';
  window.addEventListener('hashchange', route);
  route();
}
