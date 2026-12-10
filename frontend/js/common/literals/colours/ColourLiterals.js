/** Colours the JS draws with (canvas). Colours CSS already owns are NOT copied here: the chart reads their tokens
 *  through `token(...)`, so `base.css` stays the single source. Read as `ColourLiterals.SERIES[0]`, `ColourLiterals.TOKEN_MUTED`. */
export class ColourLiterals {
  /** Series palette for chart lines and legend swatches, in order. */
  static SERIES = Object.freeze(['#58a6ff', '#f0883e', '#3fb950', '#d2a8ff', '#ff7b72', '#e3b341', '#79c0ff', '#a5d6ff']);

  /** CSS custom properties the canvas reads instead of copying the value. */
  static TOKEN_MUTED = '--mut';
  static TOKEN_BORDER = '--bd';
  static TOKEN_POSITIVE = '--pos';
  static TOKEN_NEGATIVE = '--neg';

  /** Read a CSS custom property from :root (the stylesheet is already applied when the chart draws). */
  static token(name) { return getComputedStyle(document.documentElement).getPropertyValue(name).trim(); }
}
