/** A text that knows its key path (`errors.auth.notLoggedIn`). The texts themselves live in js/common/literals/, one module
 *  per KIND (errors, titles, buttons, messages, labels, notes, empty, placeholders, badges, texts), and are read by property
 *  (`S.titles.dashboard.col.market`), never typed at the call site.
 *  A text with a variable part carries `{name}` placeholders: `fill(text, params)` or `text.fill(params)` substitutes them.
 *  A placeholder with no value stays visible as written, so a missing value is easier to see than an empty sentence. */

/** 'Removed {n} rows' + {n: 3} -> 'Removed 3 rows'. */
export const fill = (text, params = {}) => String(text).replace(/\{(\w+)\}/g, (match, name) => (name in params ? String(params[name]) : match));

export class TextMessage extends String {
  constructor(text, key) {
    super(text);
    Object.defineProperty(this, 'key', {value: key, enumerable: false});
    Object.freeze(this);
  }

  fill(params = {}) { return fill(this, params); }
}
