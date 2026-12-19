/* HTTP access to the backend. ONE class sends (`transport/`), the resource modules only describe what to send — grouped the way
 * the UI is: `arbitrage/` (the Arbitrage page's data) and `administration/` (the Admin page's) hold the resources of a page; every
 * other group is its own folder with an `index.js` named after the backend controller that answers it — `authentication/`,
 * `collector/` (state·refresh·switch), `system/` (info) and `reports/`. This file is the single import point:
 * pages call `api.<resource>.<action>(...)` and never know a module name or a URL (the paths live in ApiRouteLiterals).
 * `api.onUnauthorized(fn)` installs the session-ended hook. */
import * as authentication from './authentication/index.js';
import * as collector from './collector/index.js';
import * as system from './system/index.js';
import * as reports from './reports/index.js';
import * as dashboard from './arbitrage/dashboard.js';
import * as events from './arbitrage/events.js';
import * as markets from './arbitrage/markets.js';
import * as pairs from './arbitrage/pairs.js';
import * as triangular from './arbitrage/triangular.js';
import * as watchlist from './arbitrage/watchlist.js';
import * as accounts from './administration/accounts.js';
import * as database from './administration/database.js';
import * as exchanges from './administration/exchanges.js';
import * as notifiers from './administration/notifiers.js';
import * as settings from './administration/settings.js';
import * as tokens from './administration/tokens.js';
import * as users from './administration/users.js';
import { transport } from './transport/index.js';

export { errorText } from './transport/index.js';

export const api = {
  onUnauthorized: fn => transport.onUnauthorized(fn),
  auth: authentication,
  state: collector.state,
  refresh: collector.refresh,
  info: system.info,
  collector: collector.collector,
  reports,
  dashboard: dashboard.dashboard,
  history: dashboard.history,
  events,
  markets,
  pairs,
  triangular,
  watchlist,
  accounts,
  database,
  exchanges,
  notifiers,
  settings,
  tokens,
  users,
};
