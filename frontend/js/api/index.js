/* HTTP access to the backend. Pages call these; nothing else in the UI knows a URL.
 * An error answer is {detail, error: {key, params}}: the text shown is OUR text for the key (S.errors, same key path as the backend), the backend's `detail` only when the key is unknown. */
import { S, fill } from '../strings.js';

export const errorText = (error, fallback) => {
  let t = S; for (const p of (error?.key ?? '').split('.')) t = t?.[p];
  return typeof t === 'string' ? fill(t, error.params) : fallback;
};
let onUnauthorized = null;          // set by the app once logged in: a 401 later on (session ended) sends the user back to the login page

async function request(path, opt) {
  const r = await fetch('/api/' + path, opt);                     // the session cookie travels with every same-origin request
  if (!r.ok) {
    if (r.status === 401 && onUnauthorized && !path.startsWith('auth/')) onUnauthorized();
    let msg, body = {}; try { body = await r.json(); msg = body.detail; } catch { msg = r.statusText; }
    const e = new Error(errorText(body.error, typeof msg === 'string' ? msg : JSON.stringify(msg))); e.status = r.status; e.key = body.error?.key;
    throw e;
  }
  return r.json();
}
const send = (method, path, body) => request(path, {method, headers: {'Content-Type': 'application/json'}, body: body === undefined ? undefined : JSON.stringify(body)});

export const api = {
  onUnauthorized: fn => { onUnauthorized = fn; },
  auth: {
    login: (login, password) => send('POST', 'auth/login', {login, password}),
    logout: () => send('POST', 'auth/logout'),
    me: () => request('auth/me'),
    changePassword: (current_password, new_password) => send('POST', 'auth/password', {current_password, new_password}),
  },
  state: () => request('state'),
  events: {
    list: (userId, unreadOnly = false) => request(`events?unread_only=${unreadOnly ? 1 : 0}` + (userId == null ? '' : `&user_id=${userId}`)),
    seen: userId => send('POST', 'events/seen', userId == null ? {} : {user_id: userId}),
  },
  collector: {set: collecting => send('POST', 'collector', {collecting})},
  feeds: {set: enabled => send('POST', 'feeds', {enabled})},
  settings: {
    list: () => request('settings'),
    patch: values => send('PATCH', 'settings', {values}),
    reset: key => send('DELETE', `settings/${encodeURIComponent(key)}`),
  },
  refresh: () => send('POST', 'refresh'),
  dashboard: userId => request(`dashboard?user_id=${userId}`),
  /** `range` = minutes (last N minutes) or {from, to} in unix ms (any window, up to all stored data). */
  history: (watchId, range) => request(`history?watch_id=${watchId}&` + (typeof range === 'object' ? `from_ts=${Math.round(range.from)}&to_ts=${Math.round(range.to)}` : `minutes=${range}`)),

  info: () => request('info'),
  database: {
    info: () => request('database'),
    cleanup: () => send('POST', 'database/cleanup'),
    backupUrl: '/api/database/backup',
    load: file => request('database/load', {method: 'POST', headers: {'Content-Type': 'application/octet-stream'}, body: file}),
  },
  reports: {
    list: userId => request(userId == null ? 'reports' : `reports?user_id=${userId}`),
    create: body => send('POST', 'reports', body),
    get: id => request(`reports/${id}`),
    remove: id => send('DELETE', `reports/${id}`),
  },

  users: {
    list: () => request('users'),
    add: body => send('POST', 'users', body),                    // {username, email?, password?, is_admin?}
    patch: (id, body) => send('PATCH', `users/${id}`, body),     // {username?, email?, is_admin?, is_active?}
    rename: (id, username) => send('PATCH', `users/${id}`, {username}),
    setPassword: (id, new_password) => send('POST', `users/${id}/password`, {new_password}),
    remove: id => send('DELETE', `users/${id}`),
  },
  exchanges: {
    list: () => request('exchanges'),
    add: body => send('POST', 'exchanges', body),
    patch: (id, body) => send('PATCH', `exchanges/${id}`, body),
    remove: id => send('DELETE', `exchanges/${id}`),
  },
  tokens: {
    list: () => request('tokens'),
    add: body => send('POST', 'tokens', body),
    patch: (id, body) => send('PATCH', `tokens/${id}`, body),
    remove: id => send('DELETE', `tokens/${id}`),
  },
  accounts: {
    list: userId => request(userId == null ? 'accounts' : `accounts?user_id=${userId}`),
    add: body => send('POST', 'accounts', body),
    patch: (id, body) => send('PATCH', `accounts/${id}`, body),
    remove: id => send('DELETE', `accounts/${id}`),
    setCredentials: (id, credentials) => send('PUT', `accounts/${id}/credentials`, {credentials}),
    removeCredential: (id, key) => send('DELETE', `accounts/${id}/credentials/${encodeURIComponent(key)}`),
    test: id => send('POST', `accounts/${id}/test`),
  },
  pairs: {
    list: () => request('pairs'),
    add: body => send('POST', 'pairs', body),
    remove: id => send('DELETE', `pairs/${id}`),
    addMarket: (id, body) => send('POST', `pairs/${id}/markets`, body),
  },
  markets: {
    patch: (id, body) => send('PATCH', `markets/${id}`, body),
    remove: id => send('DELETE', `markets/${id}`),
    history: (id, minutes) => request(`markets/${id}/history?minutes=${minutes}`),
    book: (id, depth) => request(`markets/${id}/book?depth=${depth}`),
  },
  triangular: {
    list: userId => request(`triangular?user_id=${userId}`),
    exchanges: () => request('triangular/exchanges'),
    history: (id, minutes) => request(`triangular/${id}/history?minutes=${minutes}`),
    add: body => send('POST', 'triangular', body),
    patch: (id, body) => send('PATCH', `triangular/${id}`, body),
    remove: id => send('DELETE', `triangular/${id}`),
  },
  watchlist: {
    list: userId => request(`watchlist?user_id=${userId}`),
    add: body => send('POST', 'watchlist', body),
    patch: (id, body) => send('PATCH', `watchlist/${id}`, body),
    remove: id => send('DELETE', `watchlist/${id}`),
  },
};
