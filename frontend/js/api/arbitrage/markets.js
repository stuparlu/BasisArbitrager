/* One market (a pair on one exchange): patch, remove, its quote history and its live order book. */
import {ApiRouteLiterals} from '../../common/literals/routes/ApiRouteLiterals.js';
import { transport } from '../transport/index.js';

const R = ApiRouteLiterals;

export const patch = (id, body) => transport.patch(R.withId(R.MARKETS, id), body);
export const remove = id => transport.delete(R.withId(R.MARKETS, id));
export const history = (id, minutes) => transport.get(R.withAction(R.MARKETS, id, R.HISTORY), {[R.Q_MINUTES]: minutes});
export const book = (id, depth) => transport.get(R.withAction(R.MARKETS, id, R.BOOK), {[R.Q_DEPTH]: depth});
