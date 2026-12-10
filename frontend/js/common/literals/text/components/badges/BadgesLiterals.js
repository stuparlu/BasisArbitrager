/** Texts of the `badges` kind, read as `BadgesLiterals.badges`. Key path `<kind>.<screen>.<group>.<key>`: the first segment is the
 *  kind, then the screen; the old group name is kept, so two groups with the same leaf name do not collide. */
import {TextGroup} from '../../../../text/TextGroup.js';


export class BadgesLiterals {
  static badges = new TextGroup('badges', {
    admin: {
      accounts: {
        badge: {demo: 'demo', live: 'live', none: 'none'},
      },
      exchanges: {
        badge: {ready: 'ready', missing: 'missing'},
      },
      general: {
        badge: {ready: 'ready', missing: 'missing'},
      },
      users: {
        badge: {you: 'you', none: 'none', mustChange: 'must change', set: 'set'},
      },
    },
    dashboard: {
      badge: {paused: 'paused', gap: 'gap'},
    },
    events: {
      status: {active: 'active', ended: 'ended', seen: 'seen', unread: 'unread'},
      type: {cross: 'cross', triangular: 'triangular'},
    },
    triangular: {
      status: {paused: 'paused'},
    },
  });
}
