/* The collector (backend BACollectorController): the live state snapshot, the on/off switch and a forced cycle. */
import {ApiRouteLiterals} from '../../common/literals/routes/ApiRouteLiterals.js';
import { transport } from '../transport/index.js';

const R = ApiRouteLiterals;

export const state = () => transport.get(R.STATE);
export const refresh = () => transport.post(R.REFRESH);
export const collector = { set: collecting => transport.post(R.COLLECTOR, {collecting}) };
