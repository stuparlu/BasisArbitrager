import {TextMessage} from './TextMessage.js';

/** A read-only namespace built from a nested dict of texts: a dict becomes a TextGroup, a string a TextMessage that knows
 *  its key path (`titles.dashboard.col.market`), a list a frozen list of them. Frozen at every level, so a text cannot be
 *  changed at runtime. A key that does not exist is `undefined`, not an exception: the typo guard is
 *  tests/frontend/strings.test.mjs, which resolves every `S.…` reference against these trees and reports unused keys. */
export class TextGroup {
  constructor(path, tree) {
    for (const [name, value] of Object.entries(tree)) {
      const key = `${path}.${name}`;
      let built;
      if (Array.isArray(value)) built = Object.freeze(value.map((text, i) => new TextMessage(text, `${key}.${i}`)));
      else if (value !== null && typeof value === 'object') built = new TextGroup(key, value);
      else built = new TextMessage(value, key);
      Object.defineProperty(this, name, {value: built, enumerable: true});
    }
    Object.freeze(this);
  }
}
