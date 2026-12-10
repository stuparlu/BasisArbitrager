/* The ONE class that talks HTTP. It wraps fetch, adds the session cookie (same-origin), turns an error answer
 * {detail, error:{key, params}} into a JS Error carrying `status` and `key` (the text shown is OUR text for the key —
 * S.errors, same key path as the backend — the backend's `detail` only when the key is unknown), and reports a 401 that
 * happens AFTER login to the hook the app installs, so the user is sent back to the login page.
 *
 * Nothing here knows an endpoint: every caller passes the path it got from ApiRouteLiterals (with its query object),
 * and the body it wants sent. ONE instance (`transport`, at the bottom).
 */
import { S, fill } from '../../common/literals/index.js';
import {ApiRouteLiterals} from '../../common/literals/routes/ApiRouteLiterals.js';

const R = ApiRouteLiterals;
const JSON_HEADERS = {'Content-Type': 'application/json'};
const FILE_HEADERS = {'Content-Type': 'application/octet-stream'};
const UNAUTHENTICATED_PREFIX = R.AUTH_LOGIN.split(R.SEPARATOR)[0];      // 'auth' + separator: a failed login must not bounce the page

/** The text to show for an error answer: our S.errors[key] filled with its params, else the given fallback. */
export const errorText = (error, fallback) => {
  let t = S; for (const p of (error?.key ?? '').split('.')) t = t?.[p];
  return t instanceof String ? fill(t, error.params) : fallback;
};

export class Transport {
  constructor() {
    this.unauthorized = null;          // set by the app once logged in: a 401 later on (session ended) sends the user back to the login page
  }

  /** The hook the app installs; called for a 401 on any path except the login one. */
  onUnauthorized(fn) { this.unauthorized = fn; }

  /** Absolute URL of a path, for a plain browser download (the database backup). */
  url(path) { return R.PREFIX + path; }

  /** One request; `opt` is a fetch init. Returns the parsed JSON body, throws an Error(status, key) on a non-2xx answer. */
  async request(path, opt) {
    const r = await fetch(R.PREFIX + path, opt);                     // the session cookie travels with every same-origin request
    if (!r.ok) {
      if (r.status === 401 && this.unauthorized && !path.startsWith(UNAUTHENTICATED_PREFIX + R.SEPARATOR)) this.unauthorized();
      let msg, body = {}; try { body = await r.json(); msg = body.detail; } catch { msg = r.statusText; }
      const e = new Error(errorText(body.error, typeof msg === 'string' ? msg : JSON.stringify(msg)));
      e.status = r.status; e.key = body.error?.key;
      throw e;
    }
    return r.json();
  }

  /** `query` is an object of query names (from ApiRouteLiterals) to values; omit it for a plain path. */
  get(path, query) { return this.request(query ? R.withQuery(path, query) : path); }

  post(path, body) { return this.request(path, {method: 'POST', headers: JSON_HEADERS, body: body === undefined ? undefined : JSON.stringify(body)}); }

  patch(path, body) { return this.request(path, {method: 'PATCH', headers: JSON_HEADERS, body: body === undefined ? undefined : JSON.stringify(body)}); }

  put(path, body) { return this.request(path, {method: 'PUT', headers: JSON_HEADERS, body: body === undefined ? undefined : JSON.stringify(body)}); }

  delete(path, query) { return this.request(query ? R.withQuery(path, query) : path, {method: 'DELETE'}); }

  /** Send a File/Blob as the raw body (the database load). */
  upload(path, file) { return this.request(path, {method: 'POST', headers: FILE_HEADERS, body: file}); }
}

export const transport = new Transport();
