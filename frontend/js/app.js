import { Button } from './components/primitives/button.js';
import { api } from './api/index.js';
import { Sidebar } from './components/shell/sidebar.js';
import { h } from './core/dom/build.js';
import { settings } from './core/state/settings.js';
import { socket } from './core/connection/index.js';
import { session } from './core/state/session.js';
import { forcePasswordChange, showLogin } from './pages/authentication/login.js';
import { AdminPage } from './pages/admin/index.js';
import { ArbitragePage } from './pages/arbitrage/index.js';
import { ReportsPage } from './pages/reports/index.js';
import { S, fill } from './common/literals/index.js';
import {IconLiterals} from './common/literals/icons/IconLiterals.js';
import {RouteLiterals} from './common/literals/routes/RouteLiterals.js';
import {TimeLiterals} from './common/literals/time/TimeLiterals.js';
import {VocabularyLiterals} from './common/literals/vocabulary/VocabularyLiterals.js';

const nav = isAdmin => [
  {id: RouteLiterals.PAGES.arbitrage, label: S.titles.nav.pages.arbitrage, icon: IconLiterals.ARBITRAGE, href: RouteLiterals.href(RouteLiterals.PAGES.arbitrage)},
  {id: RouteLiterals.PAGES.reports, label: S.titles.nav.pages.reports, icon: IconLiterals.REPORTS, href: RouteLiterals.href(RouteLiterals.PAGES.reports)},
  {id: RouteLiterals.PAGES.admin, label: isAdmin ? S.titles.nav.pages.admin : S.titles.nav.pages.account, icon: IconLiterals.ADMIN, href: RouteLiterals.href(RouteLiterals.PAGES.admin)},          // a normal user gets their accounts and password here, nothing else
];

export async function startApp(root = document.body) {
  let me = await api.auth.me().catch(() => null);               // the session cookie, if it is still alive
  if (!me) me = await showLogin(root);
  if (me.must_change_password) me = await forcePasswordChange(root);
  session.setMe(me); api.onUnauthorized(() => location.reload());       // the session ended later on: back to the login page
  await session.refreshUsers();
  await settings.load();
  const version = await api.info().then(i => i.version, () => null);          // image version baked in at docker build time ('dev' outside docker)

  const pages = {[RouteLiterals.PAGES.arbitrage]: new ArbitragePage(), [RouteLiterals.PAGES.reports]: new ReportsPage(), [RouteLiterals.PAGES.admin]: new AdminPage({isAdmin: session.isAdmin})};
  const userName = h('b', {text: me.is_admin ? fill(S.messages.app.msg.userAdmin, {name: me.username}) : me.username});
  const logout = Button({label: S.buttons.app.btn.logout, variant: 'secondary', size: 'sm', onClick: async () => { await api.auth.logout().catch(() => {}); location.hash = ''; location.reload(); }});
  const sidebar = Sidebar({brand: S.titles.nav.brand, subtitle: version ? (/^\d/.test(version) ? fill(S.messages.app.msg.version, {version}) : version) : '', items: nav(session.isAdmin), footer: [S.messages.app.msg.loggedInAs, h('br'), userName, h('div', {class: 'sidebar__switch'}, logout)]});
  const banner = h('div', {class: 'live-banner', hidden: true, role: 'alert'});             // the page is live-only: say so when the connection is down
  const main = h('main', {}, banner, Object.values(pages).map(p => p.el));
  root.append(sidebar.el, main);

  let bannerTimer = null;
  socket.onUnauthorized(() => location.reload());                                  // the session ended while the page was open
  socket.onStatus((connected, refused) => {
    clearTimeout(bannerTimer);
    if (connected) { banner.hidden = true; return; }
    banner.textContent = refused ? fill(S.messages.app.msg.refused, {reason: refused}) : S.messages.app.msg.connectionLost;
    bannerTimer = setTimeout(() => { banner.hidden = false; }, refused ? TimeLiterals.RELOAD_IMMEDIATE_MS : TimeLiterals.BANNER_DELAY_MS);          // not for a blink during page load or a quick reconnect
  });
  socket.start();
  let current = null;
  async function route() {
    await settings.load();                                         // settings changed in another tab apply from the next navigation on
    const [first, second] = (location.hash || '').replace(RouteLiterals.HASH_PATTERN, '').split(RouteLiterals.SEPARATOR);
    const legacy = RouteLiterals.LEGACY[first] ?? (first === RouteLiterals.PAGES.arbitrage && RouteLiterals.MOVED_TO_ADMIN.includes(second) ? [RouteLiterals.PAGES.admin, second] : null);
    const id = legacy ? legacy[0] : pages[first] ? first : RouteLiterals.PAGES.arbitrage, sub = legacy ? legacy[1] : second;
    if (current && current !== id) pages[current].hide();
    current = id; sidebar.setActive(id);
    Object.entries(pages).forEach(([k, p]) => { p.el.hidden = k !== id; });
    pages[id].show(sub);
  }

  socket.subscribe(VocabularyLiterals.TOPICS.changed, {}, m => { if (m.what === VocabularyLiterals.CHANGED.settings) settings.load(); });      // an administrator saved settings: every open tab picks them up
  window.addEventListener('hashchange', route);
  route();
}
