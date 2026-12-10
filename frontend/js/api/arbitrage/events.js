/* The opportunity event log: the list (optionally unread only) and "mark all seen". */
import {ApiRouteLiterals} from '../../common/literals/routes/ApiRouteLiterals.js';
import { transport } from '../transport/index.js';

const R = ApiRouteLiterals;

export const list = (userId, unreadOnly = false) => transport.get(R.EVENTS, {[R.Q_UNREAD_ONLY]: unreadOnly ? 1 : 0, ...(userId == null ? {} : {[R.Q_USER_ID]: userId})});
export const seen = userId => transport.post(R.EVENTS_SEEN, userId == null ? {} : {user_id: userId});
