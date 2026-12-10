/* Tokens (DEX legs): list, add, patch, remove. */
import {ApiRouteLiterals} from '../../common/literals/routes/ApiRouteLiterals.js';
import { transport } from '../transport/index.js';

const R = ApiRouteLiterals;

export const list = () => transport.get(R.TOKENS);
export const add = body => transport.post(R.TOKENS, body);
export const patch = (id, body) => transport.patch(R.withId(R.TOKENS, id), body);
export const remove = id => transport.delete(R.withId(R.TOKENS, id));
