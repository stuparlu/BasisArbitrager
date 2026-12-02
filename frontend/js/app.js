import { Button } from './components/button.js';
import { api } from './api/index.js';
import { Sidebar } from './components/sidebar.js';
import { h } from './core/dom.js';
import { loadSettings } from './core/settings.js';
import { refreshUsers, session, setMe } from './core/session.js';
import { forcePasswordChange, showLogin } from './pages/login.js';
import { createAdminPage } from './pages/admin/index.js';
import { createArbitragePage } from './pages/arbitrage/index.js';
import { createReportsPage } from './pages/reports/index.js';

/** Old URLs still work: #dashboard, #credentials, #arbitrage/users ... open the view in the page it lives in now. */
const LEGACY = {dashboard: ['arbitrage', 'dashboard'], watchlist: ['arbitrage', 'watchlist'], history: ['arbitrage', 'history'], pairs: ['arbitrage', 'pairs'], live: ['arbitrage', 'live'],
  exchanges: ['admin', 'exchanges'], users: ['admin', 'users'], credentials: ['admin', 'accounts']};
const MOVED_TO_ADMIN = new Set(['users', 'exchanges', 'accounts']);

const nav = isAdmin => [
  {id: 'arbitrage', label: 'Arbitrage', icon: '⇄', href: '#arbitrage'},
  {id: 'reports', label: 'Reports', icon: '▤', href: '#reports'},
  {id: 'admin', label: isAdmin ? 'Admin' : 'Account', icon: '⚙', href: '#admin'},          // a normal user gets their accounts and password here, nothing else
];

export async function startApp(root = document.body) {
  let me = await api.auth.me().catch(() => null);               // the session cookie, if it is still alive
  if (!me) me = await showLogin(root);
  if (me.must_change_password) me = await forcePasswordChange(root);
  setMe(me); api.onUnauthorized(() => location.reload());       // the session ended later on: back to the login page
  await refreshUsers();
  await loadSettings();
  const version = await api.info().then(i => i.version, () => null);          // image version baked in at docker build time ('dev' outside docker)

  const pages = {arbitrage: createArbitragePage(), reports: createReportsPage(), admin: createAdminPage({isAdmin: session.isAdmin})};
  const userName = h('b', {text: `${me.username}${me.is_admin ? ' (admin)' : ''}`});
  const logout = Button({label: 'Log out', variant: 'secondary', size: 'sm', onClick: async () => { await api.auth.logout().catch(() => {}); location.hash = ''; location.reload(); }});
  const sidebar = Sidebar({brand: 'BasisArbitrager', subtitle: version ? (/^\d/.test(version) ? `v${version}` : version) : '', items: nav(session.isAdmin), footer: ['Logged in as', h('br'), userName, h('div', {class: 'sidebar__switch'}, logout)]});
  const main = h('main', {}, Object.values(pages).map(p => p.el));
  root.append(sidebar.el, main);

  let current = null;
  async function route() {
    await loadSettings();                                         // settings changed in another tab apply from the next navigation on
    const [first, second] = (location.hash || '').replace(/^#\/?/, '').split('/');
    const legacy = LEGACY[first] ?? (first === 'arbitrage' && MOVED_TO_ADMIN.has(second) ? ['admin', second] : null);
    const id = legacy ? legacy[0] : pages[first] ? first : 'arbitrage', sub = legacy ? legacy[1] : second;
    if (current && current !== id) pages[current].hide();
    current = id; sidebar.setActive(id);
    Object.entries(pages).forEach(([k, p]) => { p.el.hidden = k !== id; });
    pages[id].show(sub);
  }

  window.addEventListener('hashchange', route);
  route();
}
