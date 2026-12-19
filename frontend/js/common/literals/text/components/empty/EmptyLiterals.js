/** Texts of the `empty` kind, read as `EmptyLiterals.empty`. Key path `<kind>.<screen>.<group>.<key>`: the first segment is the
 *  kind, then the screen; the old group name is kept, so two groups with the same leaf name do not collide. */
import {TextGroup} from '../../../../text/TextGroup.js';


export class EmptyLiterals {
  static empty = new TextGroup('empty', {
    admin: {
      account: {
        empty: {entries: 'no addresses yet — add one below', notifiers: 'No enabled notifiers yet: an administrator adds them on Admin > Notifiers.'},
      },
      accounts: {
        empty: {accounts: 'no accounts for this selection'},
      },
      exchanges: {
        empty: {exchanges: 'no exchanges'},
      },
      general: {
        empty: {noRequests: 'no requests yet', noExchanges: 'no exchanges'},
      },
      tokens: {
        empty: {tokens: 'no tokens yet'},
      },
      notifiers: {
        empty: {notifiers: 'no notifiers yet'},
      },
      users: {
        empty: {users: 'no users'},
      },
    },
    components: {
      select: {empty: 'nothing to choose from'},
    },
    dashboard: {
      empty: {markets: 'no enabled markets on the watched exchanges', routes: 'waiting for quotes'},
    },
    events: {
      empty: {none: 'no events yet'},
    },
    opportunities: {
      empty: {
        cards: 'No cross-exchange opportunities yet. Add a pair below.',
        pairNoMarkets: 'this pair has no markets yet',
        nothing: 'no opportunities yet',
      },
    },
    pairs: {
      empty: {pairs: 'no pairs yet', markets: 'no markets'},
    },
    reports: {
      empty: {reports: 'no reports yet', detail: "No arbitrage above the opportunities' levels in this period.", triangles: "No triangular arbitrage above the opportunity's level in this period."},
    },
    triangular: {
      empty: {
        watches: 'no triangular watches yet',
        hits: 'nothing at or above the level',
        history: 'no triangles',
        windows: 'no windows at or above the level',
      },
    },
  });
}
