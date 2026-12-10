/* What the cards show: the dashboard payload on demand, and one watch's quote history. */
import {ApiRouteLiterals} from '../../common/literals/routes/ApiRouteLiterals.js';
import { transport } from '../transport/index.js';

const R = ApiRouteLiterals;

/** `range` = minutes (last N minutes) or {from, to} in unix ms (any window, up to all stored data). */
export const history = (watchId, range) => transport.get(R.HISTORY, typeof range === 'object'
  ? {[R.Q_WATCH_ID]: watchId, [R.Q_FROM_TS]: Math.round(range.from), [R.Q_TO_TS]: Math.round(range.to)}
  : {[R.Q_WATCH_ID]: watchId, [R.Q_MINUTES]: range});

export const dashboard = userId => transport.get(R.DASHBOARD, {[R.Q_USER_ID]: userId});
