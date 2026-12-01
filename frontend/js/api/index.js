/* HTTP access to the backend. Pages call these; nothing else in the UI knows a URL. */
async function request(path, opt) {
  const r = await fetch('/api/' + path, opt);
  if (!r.ok) {
    let msg; try { msg = (await r.json()).detail; } catch { msg = r.statusText; }
    throw new Error(typeof msg === 'string' ? msg : JSON.stringify(msg));
  }
  return r.json();
}
const send = (method, path, body) => request(path, {method, headers: {'Content-Type': 'application/json'}, body: body === undefined ? undefined : JSON.stringify(body)});

export const api = {
  state: () => request('state'),
  collector: {set: collecting => send('POST', 'collector', {collecting})},
  settings: {
    list: () => request('settings'),
    patch: values => send('PATCH', 'settings', {values}),
    reset: key => send('DELETE', `settings/${encodeURIComponent(key)}`),
  },
  refresh: () => send('POST', 'refresh'),
  dashboard: userId => request(`dashboard?user_id=${userId}`),
  history: (watchId, minutes) => request(`history?watch_id=${watchId}&minutes=${minutes}`),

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
    add: username => send('POST', 'users', {username}),
    rename: (id, username) => send('PATCH', `users/${id}`, {username}),
    remove: id => send('DELETE', `users/${id}`),
  },
  exchanges: {
    list: () => request('exchanges'),
    add: body => send('POST', 'exchanges', body),
    patch: (id, body) => send('PATCH', `exchanges/${id}`, body),
    remove: id => send('DELETE', `exchanges/${id}`),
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
  watchlist: {
    list: userId => request(`watchlist?user_id=${userId}`),
    add: body => send('POST', 'watchlist', body),
    patch: (id, body) => send('PATCH', `watchlist/${id}`, body),
    remove: id => send('DELETE', `watchlist/${id}`),
  },
};
