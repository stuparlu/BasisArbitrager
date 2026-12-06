import { Badge } from './badge.js';

const TONE = {live: 'ok', stale: 'bad', error: 'bad'};          // off, unsupported, idle, connecting stay neutral
const TITLE = {off: 'REST polling', unsupported: 'this exchange has no websocket feed', idle: 'switched on, but no watched market to stream', connecting: 'connecting', live: 'streaming', stale: 'connected, but no fresh message: REST is used', error: 'connection failed, retrying'};

/** Pill with the websocket feed state of an exchange (off | unsupported | idle | connecting | live | stale | error). `reason` = why a switched-on exchange is still
 *  off (master switch, collector, exchange disabled): shown in the pill and as its tooltip. `data-feed` = exchange name, so pushes can refresh it in place. */
export function FeedState(name, state, reason = '') {
  const why = state === 'off' ? reason : '';
  const b = Badge(why ? `off: ${why}` : state, TONE[state] ?? 'neutral'); b.dataset.feed = name; b.dataset.state = state + '|' + why; b.title = why || TITLE[state] || state; return b;
}

/** Replace every FeedState under `root` with the state in `exchanges` ({name: {state, reason}}), keeping the rest of the page (inputs, focus) untouched. */
export function updateFeedStates(root, exchanges) {
  for (const old of root.querySelectorAll('[data-feed]')) {
    const x = exchanges?.[old.dataset.feed]; if (!x?.state) continue;
    const next = FeedState(old.dataset.feed, x.state, x.reason ?? '');
    if (old.dataset.state !== next.dataset.state) old.replaceWith(next);
  }
}
