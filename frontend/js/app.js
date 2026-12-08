import { Button } from './components/button.js';
import { api } from './api/index.js';
import { Sidebar } from './components/sidebar.js';
import { h } from './core/dom.js';
import { loadSettings } from './core/settings.js';
import { socket } from './core/socket.js';
import { refreshUsers, session, setMe } from './core/session.js';
import { forcePasswordChange, showLogin } from './pages/login.js';
import { AdminPage } from './pages/admin/index.js';
import { ArbitragePage } from './pages/arbitrage/index.js';
import { ReportsPage } from './pages/reports/index.js';
import { S, fill } from './strings.js';

/** Old URLs still work: #dashboard, #credentials, #arbitrage/users ... open the view in the page it lives in now. */
const LEGACY = {dashboard: ['arbitrage', 'dashboard'], watchlist: ['arbitrage', 'opportunities'], history: ['arbitrage', 'history'], pairs: ['arbitrage', 'pairs'], live: ['arbitrage', 'live'], triangular: ['arbitrage', 'triangular'],
  exchanges: ['admin', 'exchanges'], users: ['admin', 'users'], credentials: ['admin', 'accounts']};
const MOVED_TO_ADMIN = new Set(['users', 'exchanges', 'accounts']);

const nav = isAdmin => [
  {id: 'arbitrage', label: S.nav.pages.arbitrage, icon: '⇄', href: '#arbitrage'},
  {id: 'reports', label: S.nav.pages.reports, icon: '▤', href: '#reports'},
  {id: 'admin', label: isAdmin ? S.nav.pages.admin : S.nav.pages.account, icon: '⚙', href: '#admin'},          // a normal user gets their accounts and password here, nothing else
];

export async function startApp(root = document.body) {
  let me = await api.auth.me().catch(() => null);               // the session cookie, if it is still alive
  if (!me) me = await showLogin(root);
  if (me.must_change_password) me = await forcePasswordChange(root);
  setMe(me); api.onUnauthorized(() => location.reload());       // the session ended later on: back to the login page
  await refreshUsers();
  await loadSettings();
  const version = await api.info().then(i => i.version, () => null);          // image version baked in at docker build time ('dev' outside docker)

  const pages = {arbitrage: new ArbitragePage(), reports: new ReportsPage(), admin: new AdminPage({isAdmin: session.isAdmin})};
  const userName = h('b', {text: me.is_admin ? fill(S.app.msg.userAdmin, {name: me.username}) : me.username});
  const logout = Button({label: S.app.btn.logout, variant: 'secondary', size: 'sm', onClick: async () => { await api.auth.logout().catch(() => {}); location.hash = ''; location.reload(); }});
  const sidebar = Sidebar({brand: S.nav.brand, subtitle: version ? (/^\d/.test(version) ? fill(S.app.msg.version, {version}) : version) : '', items: nav(session.isAdmin), footer: [S.app.msg.loggedInAs, h('br'), userName, h('div', {class: 'sidebar__switch'}, logout)]});
  const banner = h('div', {class: 'live-banner', hidden: true, role: 'alert'});             // the page is live-only: say so when the connection is down
  const main = h('main', {}, banner, Object.values(pages).map(p => p.el));
  root.append(sidebar.el, main);

  let bannerTimer = null;
  socket.onUnauthorized(() => location.reload());                                  // the session ended while the page was open
  socket.onStatus((connected, refused) => {
    clearTimeout(bannerTimer);
    if (connected) { banner.hidden = true; return; }
    banner.textContent = refused ? fill(S.app.msg.refused, {reason: refused}) : S.app.msg.connectionLost;
    bannerTimer = setTimeout(() => { banner.hidden = false; }, refused ? 0 : 1500);          // not for a blink during page load or a quick reconnect
  });
  socket.start();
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

  socket.subscribe('changed', {}, m => { if (m.what === 'settings') loadSettings(); });      // an administrator saved settings: every open tab picks them up
  window.addEventListener('hashchange', route);
  route();
}
