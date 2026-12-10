/* Triangular opportunities: list, the exchanges the add form offers, history, add, patch, remove. */
import {ApiRouteLiterals} from '../../common/literals/routes/ApiRouteLiterals.js';
import { transport } from '../transport/index.js';

const R = ApiRouteLiterals;

export const list = userId => transport.get(R.TRIANGULAR, {[R.Q_USER_ID]: userId});
export const exchanges = () => transport.get(R.TRIANGULAR_EXCHANGES);
/** `range` = minutes (last N minutes) or {from, to} in unix ms (any window, up to all stored data). */
export const history = (id, range) => transport.get(R.withAction(R.TRIANGULAR, id, R.HISTORY), typeof range === 'object'
  ? {[R.Q_FROM_TS]: Math.round(range.from), [R.Q_TO_TS]: Math.round(range.to)}
  : {[R.Q_MINUTES]: range});
export const add = body => transport.post(R.TRIANGULAR, body);
export const patch = (id, body) => transport.patch(R.withId(R.TRIANGULAR, id), body);
export const remove = id => transport.delete(R.withId(R.TRIANGULAR, id));
