/* Saved report snapshots: list, create, read one, delete. */
import {ApiRouteLiterals} from '../../common/literals/routes/ApiRouteLiterals.js';
import { transport } from '../transport/index.js';

const R = ApiRouteLiterals;

export const list = userId => transport.get(R.REPORTS, userId == null ? null : {[R.Q_USER_ID]: userId});
export const create = body => transport.post(R.REPORTS, body);
export const get = id => transport.get(R.withId(R.REPORTS, id));
export const remove = id => transport.delete(R.withId(R.REPORTS, id));
