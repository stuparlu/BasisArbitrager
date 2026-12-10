/* Exchange accounts: list, add, patch, remove, credentials, the account check. */
import {ApiRouteLiterals} from '../../common/literals/routes/ApiRouteLiterals.js';
import { transport } from '../transport/index.js';

const R = ApiRouteLiterals;

export const list = userId => transport.get(R.ACCOUNTS, userId == null ? null : {[R.Q_USER_ID]: userId});
export const add = body => transport.post(R.ACCOUNTS, body);
export const patch = (id, body) => transport.patch(R.withId(R.ACCOUNTS, id), body);
export const remove = id => transport.delete(R.withId(R.ACCOUNTS, id));
export const setCredentials = (id, credentials) => transport.put(R.withAction(R.ACCOUNTS, id, R.CREDENTIALS), {credentials});
export const removeCredential = (id, key) => transport.delete(R.withAction(R.ACCOUNTS, id, R.CREDENTIALS) + R.SEPARATOR + encodeURIComponent(key));
export const test = id => transport.post(R.withAction(R.ACCOUNTS, id, R.TEST));
