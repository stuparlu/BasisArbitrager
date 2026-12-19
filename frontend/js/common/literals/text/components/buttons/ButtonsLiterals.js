/** Texts of the `buttons` kind, read as `ButtonsLiterals.buttons`. Key path `<kind>.<screen>.<group>.<key>`: the first segment is the
 *  kind, then the screen; the old group name is kept, so two groups with the same leaf name do not collide. */
import {TextGroup} from '../../../../text/TextGroup.js';


export class ButtonsLiterals {
  static buttons = new TextGroup('buttons', {
    admin: {
      account: {
        btn: {addAddress: 'Add address'},
      },
      accounts: {
        btn: {addAccount: 'Add account', test: 'Test', setCredentials: 'Set credentials', addKey: '+ key', removeKey: '✕'},
      },
      exchanges: {
        btn: {
          addExchange: 'Add exchange',
          editUrl: 'Edit URL',
          saveBudget: 'Save {name} budget',
          saveDexQuotes: 'Save {name} quote settings',
        },
      },
      general: {
        btn: {
          startCollecting: 'Start collecting',
          stopCollecting: 'Stop collecting',
          cleanUp: 'Clean up',
          backup: 'Backup',
          loadBackup: 'Load backup…',
        },
      },
      tokens: {
        btn: {addToken: 'Add token'},
      },
      notifiers: {
        btn: {addNotifier: 'Add notifier', config: 'Config', test: 'Test'},
      },
      users: {
        btn: {createUser: 'Create user', rename: 'Rename', email: 'E-mail', setPassword: 'Set password'},
      },
    },
    app: {
      btn: {logout: 'Log out'},
    },
    common: {
      btn: {delete: 'Delete', save: 'Save', remove: 'Remove', cancel: 'Cancel', close: 'Close'},
    },
    components: {
      button: {
        btn: {close: '✕'},
      },
      dialog: {
        btn: {ok: 'OK', confirm: 'Confirm', setPassword: 'Set password'},
      },
      passwordForm: {
        btn: {change: 'Change password'},
      },
      settingsCard: {
        btn: {save: 'Save {title}', reset: 'Reset'},
      },
    },
    dashboard: {
      btn: {startCollecting: 'Start collecting', stopCollecting: 'Stop collecting', refreshNow: 'Refresh now'},
    },
    events: {
      btn: {refresh: 'Refresh', seen: 'Mark all seen'},
    },
    history: {
      btn: {reset: 'Reset', reload: 'Reload'},
    },
    live: {
      btn: {reload: 'Reload'},
    },
    login: {
      btn: {login: 'Log in'},
    },
    opportunities: {
      btn: {watch: 'Watch'},
    },
    pairs: {
      btn: {addPair: 'Add pair', addRow: '+ market', addMarket: 'Add market', viewLive: 'View live'},
    },
    reports: {
      btn: {generate: 'Generate report', open: 'Open', hide: 'Hide', details: 'Details'},
    },
    triangular: {
      btn: {add: 'Add'},
    },
  });
}
