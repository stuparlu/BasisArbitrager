/* Users (admin): list, add, patch, rename, set a password, remove. */
import {ApiRouteLiterals} from '../../common/literals/routes/ApiRouteLiterals.js';
import { transport } from '../transport/index.js';

const R = ApiRouteLiterals;

export const list = () => transport.get(R.USERS);
export const add = body => transport.post(R.USERS, body);                    // {username, email?, password?, is_admin?}
export const patch = (id, body) => transport.patch(R.withId(R.USERS, id), body);     // {username?, email?, is_admin?, is_active?}
export const rename = (id, username) => transport.patch(R.withId(R.USERS, id), {username});
export const setPassword = (id, new_password) => transport.post(R.withAction(R.USERS, id, R.PASSWORD), {new_password});
export const remove = id => transport.delete(R.withId(R.USERS, id));
