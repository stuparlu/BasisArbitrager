import { Badge } from './badge.js';

const TONE = {live: 'ok', stale: 'bad', error: 'bad'};          // off, unsupported, idle, connecting stay neutral
const TITLE = {off: 'REST polling', unsupported: 'this exchange has no websocket feed', idle: 'switched on, but no watched market to stream', connecting: 'connecting', live: 'streaming', stale: 'connected, but no fresh message: REST is used', error: 'connection failed, retrying'};

/** Pill with the websocket feed state of an exchange (off | unsupported | idle | connecting | live | stale | error). `data-feed` = exchange name, so pushes can refresh it in place. */
export function FeedState(name, state) {
  const b = Badge(state, TONE[state] ?? 'neutral'); b.dataset.feed = name; b.title = TITLE[state] ?? state; return b;
}

/** Replace every FeedState under `root` with the state in `exchanges` ({name: {state}}), keeping the rest of the page (inputs, focus) untouched. */
export function updateFeedStates(root, exchanges) {
  for (const old of root.querySelectorAll('[data-feed]')) {
    const st = exchanges?.[old.dataset.feed]?.state;
    if (st && old.textContent !== st) old.replaceWith(FeedState(old.dataset.feed, st));
  }
}
