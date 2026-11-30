/* Who is using the app. The choice is kept per browser tab; pages read `session.activeId` and re-run when it changes. */
import { api } from '../api/index.js';
import { pickUser } from '../components/dialog.js';

const KEY = 'hydra_user';
const listeners = new Set();

export const session = {
  users: [],
  activeId: null,
  get user() { return this.users.find(u => u.id === this.activeId) ?? null; },
  onChange(fn) { listeners.add(fn); return () => listeners.delete(fn); },
};

function emit() { listeners.forEach(fn => fn(session)); }

export function setUser(id) {
  session.activeId = id; sessionStorage.setItem(KEY, String(id)); emit();
}

export async function refreshUsers() { session.users = await api.users.list(); emit(); return session.users; }

/** Load the users and pick the active one: the saved choice, else ask. force = ask even when a choice is saved (the "Switch user" button):
 *  then the dialog can be cancelled and the current user stays. Returns false when cancelled. */
export async function chooseUser(force = false) {
  await refreshUsers();
  if (!session.users.length) { session.activeId = null; emit(); return true; }
  const saved = +sessionStorage.getItem(KEY);
  if (!force && session.users.some(u => u.id === saved)) { setUser(saved); return true; }
  const keep = force && session.users.some(u => u.id === session.activeId);        // switching, and the current user still exists
  const id = await pickUser(session.users, {cancelable: keep, current: session.activeId});
  if (id == null) return false;
  setUser(id); return true;
}
