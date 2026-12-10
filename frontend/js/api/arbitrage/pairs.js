/* Pairs and the markets under them: list, add a pair, remove, add a market to a pair. */
import {ApiRouteLiterals} from '../../common/literals/routes/ApiRouteLiterals.js';
import { transport } from '../transport/index.js';

const R = ApiRouteLiterals;

export const list = () => transport.get(R.PAIRS);
export const add = body => transport.post(R.PAIRS, body);
export const remove = id => transport.delete(R.withId(R.PAIRS, id));
export const addMarket = (id, body) => transport.post(R.withAction(R.PAIRS, id, R.MARKETS_SUFFIX), body);
