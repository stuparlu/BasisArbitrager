/* Admin > Notifiers in jsdom: the table, the add form built from the service descriptor, the config card and its actions.
 * Data is a stubbed fetch; every request is recorded. */
import { JSDOM } from 'jsdom';
const dom = new JSDOM('<!doctype html><body></body>', {url: 'http://app.test/', pretendToBeVisual: true});
const g = globalThis;
for (const k of ['window', 'document', 'location', 'HTMLElement', 'Node', 'HTMLCanvasElement']) if (dom.window[k]) Object.defineProperty(g, k, {value: dom.window[k], configurable: true, writable: true});
Object.defineProperty(g, 'navigator', {value: dom.window.navigator, configurable: true});
g.requestAnimationFrame = f => setTimeout(f, 0);

let bad = 0;
const ok = (c, m) => { console.log((c ? 'ok   ' : 'FAIL ') + m); if (!c) bad = 1; };
const wait = ms => new Promise(r => setTimeout(r, ms));
const NOW = Date.now();
const SERVICES = [{service: 'email', fields: ['host', 'port', 'security', 'username', 'password', 'from'], secrets: ['password'],
  choices: {security: ['none', 'starttls', 'ssl']}, required: ['host', 'from']}];
const NOTIFIERS = [
  {id: 1, name: 'Admin mailbox', service: 'email', enabled: true, created_at: NOW, users_count: 2, secrets_set: ['password'],
    config: {host: 'smtp.example.com', port: '587', security: 'starttls', username: 'mailer', from: 'bot@example.com'}},
  {id: 2, name: 'Backup mail', service: 'email', enabled: false, created_at: NOW, users_count: 0, secrets_set: [], config: {host: 'smtp2.example.com'}},
];
const calls = [];
let MINE = {notifiers: [], entries: []};
const j = x => ({ok: true, status: 200, json: async () => x});
g.fetch = async (url, opt = {}) => {
  const u = String(url), method = (opt.method ?? 'GET').toUpperCase();
  calls.push({method, url: u, body: opt.body ? JSON.parse(opt.body) : null});
  if (u.endsWith('/api/notifiers/services')) return j(SERVICES);
  if (method === 'GET' && u.endsWith('/api/notifiers/mine')) return j(MINE);
  if (method === 'GET' && u.endsWith('/api/notifiers')) return j(NOTIFIERS);
  if (method === 'POST' && u.endsWith('/api/notifiers/1/test')) return j({ok: true, detail: 'the service answered'});
  if (method === 'PUT' && u.endsWith('/api/notifiers/1/config')) return j(NOTIFIERS[0]);
  if (method === 'POST' && u.endsWith('/api/notifiers/mine')) return j({id: 8, notifier_id: 2, address: 'x@y.co'});
  if (method === 'POST' && u.endsWith('/api/notifiers')) return j(NOTIFIERS[1]);
  if (method === 'DELETE') return j({deleted: 1});
  return j({});
};

const { NotifiersView } = await import('../../frontend/js/pages/admin/views/notifiers.js');
const view = new NotifiersView(); document.body.append(view.el);
view.show();
await wait(30);

const fieldOf = (root, label) => [...root.querySelectorAll('label.field')].find(l => l.querySelector('span')?.textContent === label);
const controlOf = (root, label) => fieldOf(root, label)?.querySelector('input,select');
const buttons = (root, label) => [...root.querySelectorAll('button')].filter(b => b.textContent === label);

const table = view.el.querySelector('table');
ok(table && table.textContent.includes('Admin mailbox') && table.textContent.includes('Backup mail') && table.textContent.includes('2'),
  'the table lists both notifiers with their users count');
ok(!view.el.textContent.includes('s3cret') && !view.el.textContent.includes('top-secret'), 'no secret value in the DOM');

const form = view.el.querySelector('form');
const serviceSelect = controlOf(form, 'Service');
ok(serviceSelect && [...serviceSelect.options].some(o => o.textContent === 'Email'), 'the service select offers the titled service names');
serviceSelect.value = 'email'; serviceSelect.dispatchEvent(new dom.window.Event('change'));
await wait(10);
ok(['Host', 'Port', 'Security', 'Username', 'Password', 'From'].every(l => fieldOf(form, l)), 'choosing email renders the six transport fields');
ok(!fieldOf(form, 'To') && !fieldOf(form, 'Recipient'), 'no recipient field: the address is the user entry');
ok(controlOf(form, 'Password').type === 'password', 'the password field is a password box');
const security = controlOf(form, 'Security');
ok(security.tagName === 'SELECT' && security.options.length === 3 && [...security.options].map(o => o.textContent).join(',') === 'None,Starttls,Ssl',
  'the security field is a select with the three choices');

controlOf(form, 'Name').value = 'Work mail';
controlOf(form, 'Host').value = 'smtp.work.test';
controlOf(form, 'Port').value = '465';
controlOf(form, 'Security').value = 'ssl';
controlOf(form, 'Username').value = 'mailer';
controlOf(form, 'Password').value = 'top-secret';
controlOf(form, 'From').value = 'bot@work.test';
form.dispatchEvent(new dom.window.Event('submit', {cancelable: true, bubbles: true}));
await wait(30);
const add = calls.find(c => c.method === 'POST' && c.url.endsWith('/api/notifiers'));
ok(add && add.body.name === 'Work mail' && add.body.service === 'email' && add.body.config.host === 'smtp.work.test'
   && add.body.config.security === 'ssl' && add.body.config.password === 'top-secret' && Object.keys(add.body.config).length === 6,
  'add posts the name, the service and the typed values only');

buttons(view.el, 'Config')[0].click();
await wait(10);
const card = view.el.querySelectorAll('.card')[1];
ok(card && !card.hidden && card.textContent.includes('Admin mailbox'), 'the config card opens for the clicked row');
ok(controlOf(card, 'Host').value === 'smtp.example.com' && controlOf(card, 'Port').value === '587' && controlOf(card, 'Security').value === 'starttls'
   && controlOf(card, 'Username').value === 'mailer' && controlOf(card, 'Password').value === '',
  'the config card is prefilled with the non-secret values and an empty password box');
controlOf(card, 'Port').value = '466';
[...card.querySelectorAll('button')].find(b => b.textContent === 'Save').click();
await wait(30);
const put = calls.find(c => c.method === 'PUT' && c.url.endsWith('/api/notifiers/1/config'));
ok(put && put.body.config.port === '466' && put.body.config.host === 'smtp.example.com' && !('password' in put.body.config),
  'saving the config sends the changed values and no empty password');

buttons(view.el, 'Test')[0].click();
await wait(30);
ok(calls.some(c => c.method === 'POST' && c.url.endsWith('/api/notifiers/1/test')), 'Test posts to the notifier test route');
ok([...document.querySelectorAll('.toast')].some(t => t.textContent === 'the service answered'), 'the test answer is toasted');

buttons(view.el, 'Delete')[0].click();
await wait(10);
const dialog = document.querySelector('.modal');
ok(dialog && dialog.textContent.includes('Admin mailbox') && dialog.textContent.includes('2'), 'delete asks for confirmation, naming the notifier and its users');
[...dialog.querySelectorAll('button')].find(b => b.textContent === 'Delete notifier').click();
await wait(30);
ok(calls.some(c => c.method === 'DELETE' && c.url.endsWith('/api/notifiers/1')), 'the confirm deletes the notifier');

// ---- the user's own addresses: Admin > Account, the Notifications card
MINE = {notifiers: [{id: 1, name: 'Mail', service: 'email'}, {id: 2, name: 'Work', service: 'email'}],
        entries: [{id: 7, notifier_id: 1, address: 'me@example.com'}]};
const { AccountView } = await import('../../frontend/js/pages/admin/views/account.js');
calls.length = 0;
const account = new AccountView(); document.body.append(account.el);
account.show();
await wait(30);
const notifications = [...account.el.querySelectorAll('.card')].find(c => c.textContent.includes('Notifications'));
const entryTable = notifications?.querySelector('table');
ok(entryTable && entryTable.textContent.includes('Mail') && entryTable.textContent.includes('me@example.com'),
  'the Notifications card lists the user entries with the notifier name (titled) and the address');

const entryForm = notifications.querySelector('form');
const notifierSelect = controlOf(entryForm, 'Notifier');
ok([...notifierSelect.options].some(o => o.textContent === 'Work') && [...notifierSelect.options].some(o => o.textContent === 'Mail'),
  'the notifier select offers the enabled notifiers by name');
notifierSelect.value = '2'; controlOf(entryForm, 'Address').value = 'x@y.co';
entryForm.dispatchEvent(new dom.window.Event('submit', {cancelable: true, bubbles: true}));
await wait(30);
const postEntry = calls.find(c => c.method === 'POST' && c.url.endsWith('/api/notifiers/mine'));
ok(postEntry && postEntry.body.notifier_id === 2 && postEntry.body.address === 'x@y.co', 'adding sends the notifier and the address');

calls.length = 0;
const freshForm = notifications.querySelector('form');
controlOf(freshForm, 'Address').value = '';
freshForm.dispatchEvent(new dom.window.Event('submit', {cancelable: true, bubbles: true}));
await wait(10);
ok(!calls.some(c => c.method === 'POST' && c.url.endsWith('/api/notifiers/mine')), 'an empty address sends nothing');
ok([...document.querySelectorAll('.toast')].some(t => t.textContent.includes('type the address')), 'an empty address shows a message');

buttons(notifications, 'Delete')[0].click();
await wait(10);
const confirmBox = document.querySelector('.modal');
ok(confirmBox && confirmBox.textContent.includes('me@example.com'), 'deleting an address asks for confirmation, naming it');
[...confirmBox.querySelectorAll('button')].find(b => b.textContent === 'Delete').click();
await wait(30);
ok(calls.some(c => c.method === 'DELETE' && c.url.endsWith('/api/notifiers/mine/7')), 'the confirm deletes the address');

MINE = {notifiers: [], entries: []};
const account2 = new AccountView(); document.body.append(account2.el);
account2.show();
await wait(30);
const notifications2 = [...account2.el.querySelectorAll('.card')].find(c => c.textContent.includes('Notifications'));
ok(notifications2.textContent.includes('No enabled notifiers yet') && notifications2.textContent.includes('no addresses yet') && !notifications2.querySelector('form'),
  'without an enabled notifier the empty texts show and no add form');
process.exit(bad);
