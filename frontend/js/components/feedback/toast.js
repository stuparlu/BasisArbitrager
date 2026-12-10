import { h } from '../../core/dom/build.js';
import {TimeLiterals} from '../../common/literals/time/TimeLiterals.js';

let host = null;

/** Short message in the corner. kind: 'good' | 'bad' | '' */
export function toast(msg, kind = '') {
  if (!host) { host = h('div', {class: 'toast-host'}); document.body.append(host); }
  const t = h('div', {class: ['toast', kind && `toast--${kind}`], text: msg});
  host.append(t);
  setTimeout(() => t.remove(), kind === 'bad' ? TimeLiterals.TOAST_BAD_MS : TimeLiterals.TOAST_SHORT_MS);
}

/** Run an async action; toast the result. Returns the action's result (true when it returns nothing) or null on failure. */
export async function act(fn, okMsg) {
  try { const r = await fn(); if (okMsg) toast(okMsg, 'good'); return r ?? true; }
  catch (e) { toast(e.message, 'bad'); return null; }
}
