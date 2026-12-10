/** The glyphs the UI draws: icons, marks and separators. They are marks, not texts (a text that HAPPENS to contain one,
 *  like ' · not used', stays in its text literal). Read as `IconLiterals.ARBITRAGE`, `IconLiterals.SEPARATOR`. */
export class IconLiterals {
  // page icons (sidebar)
  static ARBITRAGE = '⇄';
  static REPORTS = '▤';
  static ADMIN = '⚙';

  // marks
  static CLOSE = '✕';
  static DOT = '●';
  static ELLIPSIS = '…';
  static CHEVRON_DOWN = '▾';
  static CHEVRON_RIGHT = '▸';
  static GREATER_EQUAL = '≥';

  // separators and arrows
  static SEPARATOR = ' · ';
  static ARROW = ' → ';
  static DASH = '—';
  static NONE = '–';
}
