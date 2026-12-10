/* The admin-tweakable settings rows: list, save a batch of values, reset one key to its default. */
import {ApiRouteLiterals} from '../../common/literals/routes/ApiRouteLiterals.js';
import { transport } from '../transport/index.js';

const R = ApiRouteLiterals;

export const list = () => transport.get(R.SETTINGS);
export const patch = values => transport.patch(R.SETTINGS, {values});
export const reset = key => transport.delete(R.withId(R.SETTINGS, encodeURIComponent(key)));
