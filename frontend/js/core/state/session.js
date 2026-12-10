/* Who is logged in. The server owns the session (HttpOnly cookie); this holds the user it reported. Pages read `session.activeId`
 * (the logged-in user's id, used for watchlist/dashboard/reports/accounts) and `session.isAdmin`. There is no user switching.
 * ONE instance (`session`, at the bottom); every operation is a method of it. */
import { api } from '../../api/index.js';

export class Session {
  constructor() {
    this.me = null;
    this.users = [];                                   // administrators: every user; others: only themselves
    this.listeners = new Set();
  }

  get user() { return this.me; }
  get activeId() { return this.me ? this.me.id : null; }
  get isAdmin() { return !!this.me?.is_admin; }

  onChange(fn) { this.listeners.add(fn); return () => this.listeners.delete(fn); }

  /** Remember the logged-in user (null = logged out). Non-admins get body.non-admin, which hides controls the server would refuse (.admin-only). */
  setMe(u) {
    this.me = u;
    document.body.classList.toggle('non-admin', !!u && !u.is_admin);
    this._emit();
  }

  async refreshUsers() {
    this.users = this.isAdmin ? await api.users.list() : this.me ? [this.me] : [];
    this._emit(); return this.users;
  }

  _emit() { this.listeners.forEach(fn => { try { fn(this); } catch { /* a listener must not break the session */ } }); }
}

export const session = new Session();
