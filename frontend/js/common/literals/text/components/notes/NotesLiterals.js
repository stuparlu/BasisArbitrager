/** Texts of the `notes` kind, read as `NotesLiterals.notes`. Key path `<kind>.<screen>.<group>.<key>`: the first segment is the
 *  kind, then the screen; the old group name is kept, so two groups with the same leaf name do not collide. */
import {TextGroup} from '../../../../text/TextGroup.js';


export class NotesLiterals {
  static notes = new TextGroup('notes', {
    admin: {
      account: {
        note: {changePassword: 'Changing it ends your other sessions. Forgotten passwords are reset by an administrator.', notifications: 'Every new event the collector opens is sent to all the addresses listed here.'},
      },
      accounts: {
        note: {
          accounts: 'Credentials are stored as key/value rows in the database (plain text, as designed). This page only shows the key names, never the values.',
          credHelp: 'Saving a key that already exists replaces its value; other keys are kept. Values are stored as plain text and never shown again. Click "+ key" to add each credential (Bybit needs {k1} and {k2}).',
        },
      },
      exchanges: {
        note: {
          addExchange: 'Adding an exchange only creates the row. A dex also names its chain (solana, ethereum, ...): the tokens of its markets live on that chain. It needs an adapter in {path} before pairs can use it. Each exchange has its own card below: request budget and (for a dex) its quote settings.',
          budget: 'How hard the collector may call {name} over REST: requests per second (spent every cycle, stalest quotes first) and calls in flight at once. Markets that do not fit the budget wait for the next cycle.',
          dexQuotes: 'How {name} swap quotes are made: the size of the two quotes behind a market\'s bid and ask, the size probed when a market is added, and the retry rules.',
        },
      },
      general: {
        note: {
          collector: 'The collector fetches quotes for every enabled watchlist row. Interval and history retention are set in Admin > Settings.',
          scheduler: 'Each cycle every watched market is queued for a REST call, stalest quote first. Each exchange has a request budget per cycle (Admin > Exchanges); markets that do not fit wait for the next cycle. A quote older than Max quote age (Admin > Settings) is shown but not used for gaps.',
          database: 'Clean up resets the database to the state of a first start: no exchanges, accounts, pairs, watchlists, settings, reports or prices, only the user admin. Backup downloads everything, API credentials included in plain text, and password hashes, so keep the file private. Sessions are not included. Load replaces the whole database with a backup file made by the same app version.',
          adapters: 'An exchange needs an adapter in backend/engine/exchanges/ before pairs can use it.',
        },
      },
      settings: {
        note: {
          intro: 'Values are stored in the database. Changes apply immediately: the backend reads them on every use and open pages reload them when they are saved.',
        },
      },
      notifiers: {
        note: {
          add: 'A notifier is the transport: a name, a service and that service\'s connection settings. The recipient is not part of it: every user adds their own addresses on their settings page.',
          delete: 'Deleting a notifier also deletes every address (entry) the users added for it.',
        },
      },
      tokens: {
        note: {
          delete: 'Deleting a token also deletes every market that trades it, with its stored prices.',
          add: 'The address is checked at the chosen DEX and nowhere else: it must be a real token there; symbol and decimals are filled in from it. The token belongs to that DEX\'s chain.',
        },
      },
      users: {
        note: {
          users: 'Users log in with their username or e-mail and a password. A password you set here must be changed by the user at the next login. Setting a password, deactivating or deleting a user ends their sessions. The last active administrator cannot be removed.',
          createUser: 'The password needs the minimum length set in Admin > Settings (Authentication).',
        },
      },
    },
    events: {
      note: {
        log: 'One row per rising edge: it starts at the first collector cycle at or above the opportunity level and ends at the first cycle below it. A gap that dips and returns is two events.',
      },
    },
    history: {
      note: {
        gap: 'One line per buy/sell route; dashed line = this watch\'s min gap, grey line = 0. Fees are the current fees on each market. Only collector cycles that ran are shown, so gaps in the line mean the collector was off. Scroll to zoom, drag to pan (both charts move together), double-click or Reset to go back to the last hour.',
      },
    },
    login: {
      note: {askAdmin: 'Ask an administrator for an account.'},
    },
    opportunities: {
      note: {enabledOnly: 'Only enabled rows are fetched and shown here. A gap at or above "min gap" is highlighted.'},
    },
    pairs: {
      note: {
        addPair: 'No markets are added by default: click "+ market" for each one. Each market is checked against its exchange before saving (Jupiter: swap route between the two tokens; Bybit: symbol exists). A DEX market names its base and quote token: add the tokens first on Admin > Tokens.',
      },
    },
    reports: {
      note: {
        newReport: 'Scans the stored price history of every opportunity of the active user: cross-exchange pairs and triangular loops. Pick a period, or type a number of days (decimals allowed, it overrides the dropdown); history is kept for the number of days set in Admin > Settings. Each opportunity counts when its net gap, after all fees, passes the level configured on that opportunity. Time is counted in collector cycles.',
        pickUser: 'Pick a user first.',
        detail: "Time available = hits x the collector cycle seen in that period. A streak ends when a route drops below the opportunity's level or samples are more than 2.5 cycles apart. Fees and the level are the ones at the time the report was made.",
      },
    },
    triangular: {
      note: {
        foundNow: 'Each card shows the three markets and only the net bps of the triangles found now; click it for every hit, the sizes and the legs. Net is after each market taker fee on all three legs, compounded; the legs are not executed atomically, so it is a gap at that instant, not a profit.',
        watches: 'One row = one triangle on one exchange. Add three markets that form a closed loop, e.g. BTC/USDT, ETH/BTC and ETH/USDT.',
        history: 'Derived from the stored quote history of the legs, like the Reports: a window = consecutive collector cycles at or above the watch\'s level; costs are the markets\' current fees.',
      },
    },
  });
}
