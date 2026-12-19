/** Texts of the `titles` kind, read as `TitlesLiterals.titles`. Key path `<kind>.<screen>.<group>.<key>`: the first segment is the
 *  kind, then the screen; the old group name is kept, so two groups with the same leaf name do not collide. */
import {TextGroup} from '../../../../text/TextGroup.js';


export class TitlesLiterals {
  static titles = new TextGroup('titles', {
    admin: {
      account: {
        title: {login: 'Login', changePassword: 'Change password', notifications: 'Notifications', deleteEntry: 'Delete address'},
      },
      accounts: {
        title: {
          addAccount: 'Add account',
          credentials: 'Credentials — {user} / {exchange} / {label}',
          removeCredential: 'Remove credential',
          deleteAccount: 'Delete account',
        },
        col: {id: 'ID', user: 'User', label: 'Label', mode: 'Mode', storedKeys: 'Stored credential keys'},
      },
      exchanges: {
        title: {
          addExchange: 'Add exchange',
          budget: 'Request budget (REST)',
          dexQuotes: 'DEX quotes',
          editApiUrl: 'Edit API URL',
          deleteExchange: 'Delete exchange',
        },
        col: {id: 'ID', apiBase: 'API base', fetcher: 'Fetcher', canDo: 'Can do'},
      },
      general: {
        title: {
          overview: 'Overview',
          collector: 'Collector',
          scheduler: 'Scheduler',
          database: 'Database',
          adapters: 'Exchange adapters',
          deleteEverything: 'Delete everything',
          wroteItDown: 'I wrote it down',
          loadBackup: 'Load backup',
        },
        col: {requestsUsed: 'Requests used this cycle', budgetLeft: 'Budget left', adapter: 'Adapter'},
      },
      notifiers: {
        title: {notifiers: 'Notifiers', addNotifier: 'Add notifier', config: 'Configure notifier — {name}', deleteNotifier: 'Delete notifier'},
        col: {id: 'ID'},
      },
      tokens: {
        title: {tokens: 'Tokens', addToken: 'Add token', deleteToken: 'Delete token'},
        col: {id: 'ID', address: 'Address', decimals: 'Decimals'},
      },
      users: {
        title: {
          createUser: 'Create user',
          renameUser: 'Rename user',
          emailOf: 'E-mail of {name}',
          setPassword: 'Set password',
          deleteUser: 'Delete user',
        },
        col: {id: 'ID', username: 'Username', email: 'E-mail', admin: 'Admin', active: 'Active', lastLogin: 'Last login'},
      },
    },
    components: {
      dialog: {
        title: {confirm: 'Please confirm', edit: 'Edit'},
      },
      orderBook: {
        cols: ['Price', 'Size (coins)', 'Total (coins)', 'Total ($)'],
      },
      settingsCard: {
        col: {setting: 'Setting', default: 'Default', allowed: 'Allowed'},
      },
    },
    dashboard: {
      col: {
        market: 'Market',
        bid: 'Bid',
        ask: 'Ask',
        bidSize: 'Bid size',
        askSize: 'Ask size',
        feeBps: 'Fee bps',
        route: 'Route',
        impactBps: 'Impact bps',
        gasBps: 'Gas bps',
        age: 'Age',
        buy: 'Buy',
        sell: 'Sell',
        grossBps: 'Gross bps',
        netBps: 'Net bps',
        coins: 'Coins',
      },
    },
    events: {
      title: {list: 'Event log', withUnread: 'Events ({unread} unread)'},
      col: {
        started: 'Started',
        opportunity: 'Opportunity',
        netStart: 'Net start bps',
        netMax: 'Net max bps',
        size: 'Size',
        status: 'Status',
        seen: 'Seen',
      },
    },
    history: {
      title: {price: 'Price (mid)', netGap: 'Net gap after fees (bps)'},
    },
    live: {
      title: {price: 'Price ', orderBook: 'Order book'},
    },
    login: {
      title: {forcePassword: 'Choose your own password'},
    },
    nav: {
      brand: 'BasisArbitrager',
      pages: {arbitrage: 'Arbitrage', reports: 'Reports', admin: 'Admin', account: 'Account'},
      tabs: {
        arbitrage: {
          dashboard: 'Dashboard',
          opportunities: 'Opportunities',
          events: 'Events',
          triangular: 'Triangular',
          history: 'History',
          pairs: 'Pairs & markets',
          live: 'Live market',
        },
        admin: {
          general: 'Overview & collector',
          users: 'Users',
          exchanges: 'Exchanges',
          tokens: 'Tokens',
          accounts: 'Accounts & credentials',
          notifiers: 'Notifiers',
          settings: 'Settings',
          login: 'My login',
        },
      },
    },
    opportunities: {
      subtab: {crossExchange: 'Cross-Exchange'},
      title: {watched: 'Watched pairs', add: 'Add an opportunity'},
      col: {id: 'ID', minGapBps: 'Min gap bps'},
    },
    pairs: {
      title: {addPair: 'Add pair', marketsOf: 'Markets of {name}'},
      col: {id: 'ID', watchers: 'Watchers', takerFee: 'Taker fee bps'},
    },
    reports: {
      title: {newReport: 'New report', saved: 'Saved reports', routes: 'Routes', whenAvailable: 'When it was available', crossExchange: 'Cross-Exchange', triangular: 'Triangular'},
      col: {
        created: 'Created',
        netAbove: 'Net above',
        pairsFound: 'Pairs found',
        trianglesFound: 'Triangles found',
        path: 'Path',
        legs: 'Legs',
        largestNet: 'Largest net',
        averageNet: 'Average net',
        longestStreak: 'Longest streak',
        firstLast: 'First → last seen',
        bestRoute: 'Best route',
        buy: 'Buy',
        sell: 'Sell',
        fees: 'Fees',
        lasted: 'Lasted',
      },
    },
    triangular: {
      title: {watches: 'Watches', addWatch: 'Add a watch', history: 'History'},
      col: {
        route: 'Route',
        foundAtNetBps: 'Found at net ≥ bps',
        bestNetBps: 'Best net bps',
        path: 'Path',
        netBps: 'Net bps',
        grossBps: 'Gross bps',
        size: 'Size',
        profit: 'Profit',
        legs: 'Legs',
        lasted: 'Lasted',
        avgNetBps: 'Avg net bps',
        longest: 'Longest',
      },
    },
  });
}
