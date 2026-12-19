/** Texts of the `placeholders` kind, read as `PlaceholdersLiterals.placeholders`. Key path `<kind>.<screen>.<group>.<key>`: the first segment is the
 *  kind, then the screen; the old group name is kept, so two groups with the same leaf name do not collide. */
import {TextGroup} from '../../../../text/TextGroup.js';


export class PlaceholdersLiterals {
  static placeholders = new TextGroup('placeholders', {
    admin: {
      account: {
        placeholder: {address: 'you@example.com'},
      },
      accounts: {
        placeholder: {apiKey: 'api_key', label: 'demo'},
      },
      exchanges: {
        placeholder: {name: 'okx', chain: 'solana', apiBase: 'https://www.okx.com'},
      },
      tokens: {
        placeholder: {address: 'mint / contract address'},
      },
      notifiers: {
        placeholder: {secret: 'leave empty to keep the stored value'},
      },
      users: {
        placeholder: {username: 'username', email: 'name@example.com'},
      },
    },
    common: {choose: '— choose —'},
    history: {
      placeholder: {watchlistEmpty: '(watchlist is empty)'},
    },
    live: {
      placeholder: {noPairs: '(no pairs)', noMarkets: '(no markets)'},
    },
    opportunities: {
      placeholder: {noPairsLeft: '(no pairs left to watch)'},
    },
    reports: {
      placeholder: {days: 'e.g. 14', name: 'Report date and time', daysMax: 'up to {n}'},
    },
  });
}
