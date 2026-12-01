/* Who is logged in. The server owns the session (HttpOnly cookie); this holds the user it reported. Pages read `session.activeId`
 * (the logged-in user's id, used for watchlist/dashboard/reports/accounts) and `session.isAdmin`. There is no user switching any more. */
import { api } from '../api/index.js';

const listeners = new Set();

export const session = {
  me: null,
  users: [],                                           // administrators: every user; others: only themselves
  get user() { return this.me; },
  get activeId() { return this.me ? this.me.id : null; },
  get isAdmin() { return !!this.me?.is_admin; },
  onChange(fn) { listeners.add(fn); return () => listeners.delete(fn); },
};

function emit() { listeners.forEach(fn => fn(session)); }

/** Remember the logged-in user (null = logged out). Non-admins get body.non-admin, which hides controls the server would refuse (.admin-only). */
export function setMe(u) {
  session.me = u; document.body.classList.toggle('non-admin', !!u && !u.is_admin); emit();
}

export async function refreshUsers() {
  session.users = session.isAdmin ? await api.users.list() : session.me ? [session.me] : [];
  emit(); return session.users;
}
