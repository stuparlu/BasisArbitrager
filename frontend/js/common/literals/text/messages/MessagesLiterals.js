/** Texts of the `messages` kind, read as `MessagesLiterals.messages`. Key path `<kind>.<screen>.<group>.<key>`: the first segment is the
 *  kind, then the screen; the old group name is kept, so two groups with the same leaf name do not collide. */
import {TextGroup} from '../../../text/TextGroup.js';


export class MessagesLiterals {
  static messages = new TextGroup('messages', {
    admin: {
      account: {
        msg: {entryAdded: 'Address added', entryDeleted: 'Address deleted', needAddress: 'Choose a notifier and type the address'},
        confirm: {deleteEntry: 'Delete the address {address}?'},
      },
      accounts: {
        tip: {removeKey: 'remove this key'},
        msg: {
          scopeAll: '(all users)',
          scopeUser: '(user {name})',
          addKeyFirst: 'Click "+ key" to add a credential first',
          credSaved: 'Credentials saved',
          testing: 'Testing…',
          deleted: 'Account deleted',
          added: 'Account added',
        },
        confirm: {
          removeKey: 'Remove credential "{key}" from {exchange}/{label}?',
          delete: 'Delete account {user} / {exchange} / {label}?\n\nIts {n} stored credential(s) are deleted too.',
        },
      },
      exchanges: {
        msg: {deleted: '{name} deleted', added: 'Exchange added'},
        prompt: {apiBase: 'API base URL for {name}:'},
        confirm: {
          delete: 'Delete exchange "{name}"?\n\nThis also deletes {accounts} account(s) with their credentials and {markets} market(s), and removes it from watchlists. This cannot be undone.',
        },
      },
      general: {
        msg: {
          collectingEvery: '● collecting every {s}s',
          collectorOff: '● collector is off',
          runs: ' · {runs} runs',
          runsLast: ' · {runs} runs, last {s}s',
          noData: 'no data yet',
          schedSummary: '{markets} markets on REST · last cycle queued {queued}, waiting {deferred} · oldest quote {oldest} · never fetched {never} · overruns {overruns}',
          unlimited: 'unlimited',
          yes: 'yes',
          no: 'no',
          db: '{engine} · {size} · {rows} rows ({history} price history)',
          dbConnections: '{engine} · {size} · {rows} rows ({history} price history) · connections {used} of {limit}',
          cleaning: 'Cleaning…',
          dbReset: 'Database reset',
          backupStarted: 'Backup download started. The file contains API credentials in plain text and password hashes.',
          loading: 'Loading…',
          backupLoaded: 'Backup loaded',
          collecting: 'Collecting',
          stopped: 'Stopped',
        },
        confirm: {
          cleanUp: 'Reset the database to the state of a first start?\n\nThis deletes ALL of it: {exchanges} exchange(s), {accounts} account(s) with their credentials, {pairs} pair(s) with {pairMarkets} market(s), {watchlist} watchlist row(s), {reports} report(s), {history} price history row(s), all saved settings, and every user except \'admin\' (which is created again with a new password: ADMIN_PASSWORD from the environment, else a random one shown once). Everybody is logged out.\n\nThis cannot be undone. Make a Backup first if you may need any of it.',
          adminPassword: 'Everybody is logged out. The administrator \'admin\' has a new one-time password. Write it down, it is not shown again:\n\n{password}\n\nIt must be changed at the next login.',
          loadFile: 'Replace the WHOLE database with "{name}" ({size})?\n\nEvery user, exchange, account, pair, watchlist, setting, report and price in the database now is deleted and replaced by the file\'s content. If the file is damaged nothing is changed. Make a Backup first if you may need the current data.',
        },
      },
      tokens: {
        confirm: {
          delete: 'Delete token {symbol} ({chain})?\n\nThis also deletes the {n} market(s) that trade it, with their stored prices. This cannot be undone.',
        },
        msg: {
          deleted: '{symbol} deleted',
          added: 'Token added',
          needBoth: 'Choose the DEX that looks the token up and enter the token address',
        },
      },
      notifiers: {
        msg: {
          added: 'Notifier added',
          deleted: '{name} deleted',
          configSaved: 'Configuration saved',
          needName: 'Enter a name and choose a service',
        },
        confirm: {
          delete: 'Delete notifier "{name}"?\n\n{users} user(s) have addresses on it: their entries are deleted too. This cannot be undone.',
        },
      },
      users: {
        prompt: {
          newUsername: 'New username:',
          email: 'E-mail (empty removes it):',
          password: 'New password for "{name}". They must change it at the next login and every session of theirs ends.',
        },
        confirm: {
          delete: 'Delete user "{name}"?\n\nThis also deletes {accounts} account(s) with their credentials, {watchlist} watchlist row(s), their reports and their login sessions. This cannot be undone.',
        },
        msg: {
          renamed: 'Renamed',
          emailSaved: 'E-mail saved',
          passwordSet: 'Password set',
          deleted: '{name} deleted',
          created: 'User created',
          enterUsername: 'Enter a username',
        },
      },
    },
    app: {
      msg: {
        userAdmin: '{name} (admin)',
        version: 'v{version}',
        loggedInAs: 'Logged in as',
        refused: 'Live updates were refused ({reason}). Reload the page.',
        connectionLost: 'Connection to the server lost. Live data is paused, reconnecting…',
      },
    },
    common: {
      msg: {saved: 'Saved', removed: 'Removed'},
    },
    components: {
      button: {
        tip: {remove: 'remove'},
      },
      chart: {
        msg: {noDataView: 'no data in this view', noDataRange: 'no data in this range yet', noValue: '–'},
      },
      collectorStatus: {
        msg: {collecting: '● collecting every {seconds}s', off: '● collector is off'},
      },
      orderBook: {
        msg: {
          market: '{pair} · {exchange} {type}',
          none: '–',
          bps: '{value} bps',
          usd: '${value}',
          midRow: 'mid {mid} · spread {spread}',
          quote: 'A DEX has no order book. This is the latest quote the collector stored for this market: the price of swapping about ${usd} each way, {age} s old{route}. It updates only while the market is on a watchlist and the collector is on.',
          route: ' ({route})',
          routeImpact: ' ({route}, price impact {impact} bps)',
        },
      },
      passwordForm: {
        msg: {
          fillIn: 'Fill in the current and the new password.',
          mismatch: 'The new passwords are not the same.',
          changed: 'Password changed',
        },
      },
      settingsCard: {
        msg: {
          on: 'on',
          off: 'off',
          noRange: '–',
          range: '{min} – {max}',
          enterValue: '{label}: enter a value',
          unchanged: 'Nothing changed',
          saved: 'Settings saved',
          reset: '{label} reset',
        },
      },
    },
    core: {
      socket: {
        msg: {forbidden: 'forbidden'},
      },
    },
    dashboard: {
      msg: {
        noData: 'no data',
        notUsed: ' · not used',
        buyRoute: 'buy {coin}',
        sellRoute: 'sell {coin}',
        alertAt: 'alert at net ≥ {bps} bps',
        runs: '{n} runs',
        lastTook: ', last {s}s',
        oldestQuote: ' · oldest quote {s}s',
        waiting: ' · {n} waiting for budget',
        overruns: ' · {n} overrun(s)',
        marketErrors: '{n} market error(s): {first}',
        collecting: 'Collecting',
        stopped: 'Stopped',
        intervalSaved: 'Interval saved',
      },
    },
    events: {
      msg: {seen: 'Events marked as seen'},
    },
    history: {
      msg: {
        badDates: 'Pick a From and a To date; To must be after From.',
        watchOption: '{pair} ({exchanges})',
        addPair: 'Add a pair to the watchlist first.',
        stats: '{raw} snapshots in view · {from} – {to} · best net {best} bps, worst {worst} · at/above min gap {pct}% of the time',
        statsShowing: '{raw} snapshots in view (showing {points}) · {from} – {to} · best net {best} bps, worst {worst} · at/above min gap {pct}% of the time',
        noHistory: 'No history in this range. Start the collector on the Dashboard page; one point is saved per cycle.',
        pausedFollow: 'paused (not at the latest data) – Reset to follow',
      },
    },
    live: {
      msg: {
        marketOption: '{exchange} · {type} · {symbol}',
        noMarkets: 'This pair has no markets yet. Add one on the Pairs & markets page.',
        paused: 'paused: tick "live" to receive updates',
        updated: 'updated {time} · live',
        updatedCached: 'updated {time} (cached) · live',
        bookPending: 'Waiting for the collector: the book is fetched in the next cycle (every few seconds).',
        bookAge: '{s} s old',
        storedSource: '· stored history (mid)',
        liveSource: '· live ticks since you opened this view (mid)',
        storedCount: '{n} stored snapshots in this range.',
        noStored: 'No stored history for this market. Put its pair on the watchlist with this exchange and start the collector to keep history; until then the chart fills in from the live ticks.',
      },
    },
    login: {
      msg: {
        enterCredentials: 'Enter your user name (or e-mail) and password.',
        forcePassword: 'An administrator set your current password. Choose a new one to continue.',
      },
    },
    opportunities: {
      msg: {scope: '({user})', paused: 'Paused', noPair: 'No pair to add', added: 'Opportunity added'},
      confirm: {stop: 'Remove {pair} from your opportunities?', stopBtn: 'Remove'},
    },
    pairs: {
      msg: {
        rowIncomplete: 'Each market needs an exchange and a symbol (a DEX: both tokens), or remove the row (✕)',
        pairAdded: 'Pair added',
        pairDeleted: '{name} deleted',
        chooseMarket: 'Choose an exchange and a symbol (a DEX: both tokens)',
        marketAdded: 'Market added',
        feeSaved: 'Fee saved',
        marketEnabled: 'Market enabled',
        marketPaused: 'Market paused',
        marketRemoved: 'Market removed',
      },
      confirm: {
        deletePair: 'Delete pair {name}?\n\nThis also deletes its {markets} market(s) and removes it from {watchers} watchlist(s). This cannot be undone.',
        deletePairTitle: 'Delete pair',
        removeMarket: 'Remove this market?\n\nWatchlists lose this exchange if it was the pair\'s last market there.',
        removeMarketTitle: 'Remove market',
      },
    },
    reports: {
      msg: {
        scanning: 'Scanning…',
        customDays: 'Custom days must be more than 0',
        reportSaved: 'Report saved',
        reportDeleted: 'Report deleted',
        pairsOf: '{total} of {checked}',
        windowsShown: 'showing the {shown} longest of {total} windows',
        windowsCount: '{n} window(s)',
      },
      confirm: {
        deleteReport: 'Delete report "{name}"?\n\nThis also deletes its {pairs} pair summaries and {triangles} triangle summaries with their routes and availability windows. This cannot be undone.',
        deleteReportTitle: 'Delete report',
      },
    },
    triangular: {
      msg: {
        chooseWatch: 'Choose a watch',
        histInfo: '{samples} samples of {markets} watched market(s)',
        histInfoEmpty: '{samples} samples of {markets} watched market(s) — nothing stored yet (the collector must run with these markets on the Opportunities page)',
        chooseExchange: 'Choose an exchange',
        chooseMarkets: 'Pick three different markets of that exchange.',
        watchAdded: 'Opportunity added',
        cardSummary: '{found} found now · {priced} priced · {stale} stale · best {best} bps',
      },
      confirm: {stop: 'Stop looking for triangles on {name}?'},
    },
  });
}
