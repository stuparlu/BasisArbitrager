/** Texts of the `labels` kind, read as `LabelsLiterals.labels`. Key path `<kind>.<screen>.<group>.<key>`: the first segment is the
 *  kind, then the screen; the old group name is kept, so two groups with the same leaf name do not collide. */
import {TextGroup} from '../../../../text/TextGroup.js';


export class LabelsLiterals {
  static labels = new TextGroup('labels', {
    admin: {
      account: {
        label: {userName: 'User name: ', email: 'E-mail: ', role: 'Role: ', roleAdmin: 'administrator', roleUser: 'user', notifier: 'Notifier', address: 'Address'},
      },
      accounts: {
        label: {keyName: 'Key name', showAll: 'show accounts of all users', user: 'User', label: 'Label', demo: 'demo account'},
      },
      exchanges: {
        label: {chain: 'Chain (dex only)', apiBase: 'API base URL'},
      },
      tokens: {
        label: {lookUpAt: 'Look up at', address: 'Token address'},
      },
      notifiers: {
        label: {service: 'Service'},
        field: {host: 'Host', port: 'Port', security: 'Security', username: 'Username', password: 'Password', from: 'From'},
      },
      users: {
        label: {username: 'Username', email: 'E-mail (optional)', admin: 'administrator'},
      },
    },
    common: {
      label: {
        markets: 'Markets',
        enabled: 'Enabled',
        exchange: 'Exchange',
        exchanges: 'Exchanges',
        accounts: 'Accounts',
        pair: 'Pair',
        pairs: 'Pairs',
        password: 'Password',
        from: 'From',
        to: 'To',
        watching: 'Watching',
        users: 'Users',
        kind: 'Kind',
        chain: 'Chain',
        symbol: 'Symbol',
        value: 'Value',
        name: 'Name',
        period: 'Period',
        hits: 'Hits',
        available: 'Available',
        windows: 'Windows',
      },
      unit: {
        bps: '{value} bps',
        seconds: '{value}s',
        amount: '{value} {asset}',
        range: '{from} → {to}',
        ratio: '{a} / {b}',
        feePair: '{buy} + {sell} bps',
      },
    },
    components: {
      orderBook: {
        label: {market: 'Market', bestBid: 'Best bid', bestAsk: 'Best ask', mid: 'Mid', spread: 'Spread'},
      },
      passwordForm: {
        label: {current: 'Current password', new: 'New password', repeat: 'Repeat new password'},
      },
    },
    core: {
      format: {none: '–', seconds: '{s}s', minutes: '{m}m {s}s', hours: '{h}h {m}m', bytes: ['B', 'KB', 'MB', 'GB', 'TB']},
    },
    dashboard: {
      label: {every: 'every'},
    },
    events: {
      label: {unreadOnly: 'unread only'},
    },
    history: {
      range: {
        min15: '15 min',
        hour1: '1 hour',
        hour6: '6 hours',
        hour24: '24 hours',
        day3: '3 days',
        day7: '7 days',
        all: 'All data',
        custom: 'Custom',
      },
      label: {watch: 'Watchlist item', range: 'Range', autoRefresh: 'auto-refresh'},
    },
    live: {
      range: {min15: '15 min', hour1: '1 hour', hour6: '6 hours', hour24: '24 hours'},
      label: {market: 'Exchange / market', levels: 'Levels', chartRange: 'Chart range', live: 'live', mid: 'mid'},
    },
    login: {
      label: {login: 'User name or e-mail'},
    },
    opportunities: {
      label: {minGapBps: 'Min gap (bps)'},
    },
    pairs: {
      label: {
        symbol: 'Market symbol',
        baseToken: 'Base token',
        quoteToken: 'Quote token',
        type: 'Type',
        base: 'Base',
        quote: 'Quote',
        fee: 'Fee bps (blank = default)',
      },
    },
    reports: {
      period: {hour: 'Last hour', hours6: 'Last 6 hours', hours24: 'Last 24 hours', days3: 'Last 3 days', days7: 'Last 7 days'},
      sort: {hits: 'Most common', maxNet: 'Largest gap', available: 'Longest available', pair: 'Pair name'},
      label: {
        days: 'Or custom days',
        name: 'Name (optional)',
        sortBy: 'Sort by',
      },
      stat: {pairsWithArbitrage: 'Pairs with arbitrage', trianglesWithArbitrage: 'Triangles with arbitrage', samples: 'Samples'},
    },
    triangular: {
      label: {
        foundAtNet: 'Found at net ≥ (bps)',
        leg1: 'Leg 1 (its quote asset is the start)',
        leg2: 'Leg 2',
        leg3: 'Leg 3',
      },
    },
  });
}
