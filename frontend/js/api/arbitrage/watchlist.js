/* Cross-exchange opportunities (the watchlist tab): list, add, patch, remove. */
import {ApiRouteLiterals} from '../../common/literals/routes/ApiRouteLiterals.js';
import { transport } from '../transport/index.js';

const R = ApiRouteLiterals;

export const list = userId => transport.get(R.WATCHLIST, {[R.Q_USER_ID]: userId});
export const add = body => transport.post(R.WATCHLIST, body);
export const patch = (id, body) => transport.patch(R.withId(R.WATCHLIST, id), body);
export const remove = id => transport.delete(R.withId(R.WATCHLIST, id));
