/* Venues: list, add, patch (name, api_base, enabled, ...), remove. */
import {ApiRouteLiterals} from '../../common/literals/routes/ApiRouteLiterals.js';
import { transport } from '../transport/index.js';

const R = ApiRouteLiterals;

export const list = () => transport.get(R.EXCHANGES);
export const add = body => transport.post(R.EXCHANGES, body);
export const patch = (id, body) => transport.patch(R.withId(R.EXCHANGES, id), body);
export const remove = id => transport.delete(R.withId(R.EXCHANGES, id));
