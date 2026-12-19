/* Notifiers: the admin's notification targets (list, services, add, patch, config, test, delete) and the logged-in
 * user's own entries (the addresses they added). One module per backend resource. */
import {ApiRouteLiterals} from '../../common/literals/routes/ApiRouteLiterals.js';
import { transport } from '../transport/index.js';

const R = ApiRouteLiterals;

export const list = () => transport.get(R.NOTIFIERS);
export const services = () => transport.get(R.NOTIFIERS_SERVICES);
export const add = body => transport.post(R.NOTIFIERS, body);
export const patch = (id, body) => transport.patch(R.withId(R.NOTIFIERS, id), body);
export const remove = id => transport.delete(R.withId(R.NOTIFIERS, id));
export const setConfig = (id, config) => transport.put(R.withAction(R.NOTIFIERS, id, R.NOTIFIERS_CONFIG), {config});
export const test = id => transport.post(R.withAction(R.NOTIFIERS, id, R.TEST));
export const mine = () => transport.get(R.NOTIFIERS_MINE);
export const addEntry = (notifier_id, address) => transport.post(R.NOTIFIERS_MINE, {notifier_id, address});
export const removeEntry = id => transport.delete(R.withId(R.NOTIFIERS_MINE, id));
