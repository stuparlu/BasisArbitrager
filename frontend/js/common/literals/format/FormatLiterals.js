/** Numbers that decide how a value is rendered: decimals per magnitude, unit bases and conversion factors, the symbol
 *  shortening rule. The unit words themselves are texts (`S.labels.core.format.bytes`).
 *  Read as `FormatLiterals.DECIMALS_MONEY`, `FormatLiterals.BYTES_BASE`. */
export class FormatLiterals {
  // decimals
  static DECIMALS_MONEY = 2;
  static ZERO_TEXT = '0';
  static DECIMALS_PRICE_HIGH = 2;          // prices from 100 up
  static DECIMALS_PRICE_MID = 4;           // prices from 1 up
  static DECIMALS_PRICE_MAX = 12;          // prices below 1
  static DECIMALS_QTY_HIGH = 2;
  static DECIMALS_QTY_MID = 4;
  static DECIMALS_QTY_LOW = 6;
  static PRICE_SMALLEST = 1e-12;           // below this a price is shown in exponent form
  static PRICE_SIGNIFICANT_EXTRA = 4;
  static MAGNITUDE_HIGH = 100;             // "big" value: fewer decimals
  static MAGNITUDE_MID = 1;

  // units
  static BYTES_BASE = 1024;
  static BYTES_DECIMAL_BELOW = 10;         // one decimal below 10 of a unit
  static DECIMALS_ONE = 1;
  static DECIMALS_WHOLE = 0;
  static PAD_WIDTH = 2;
  static PAD_CHAR = '0';
  static SPACE = ' ';

  // conversions
  static SECONDS_PER_MINUTE = 60;
  static MINUTES_PER_HOUR = 60;
  static MS_PER_HOUR = 3_600_000;
  static HOURS_BEFORE_DATE_LABEL = 30;     // the x axis switches to a date + time label past this span

  // shortening long symbols (token addresses)
  static SYMBOL_SHORTEN_ABOVE = 16;
  static SYMBOL_HEAD = 6;
  static SYMBOL_TAIL = 4;

  // Intl: the formatting vocabulary the app picks (the option KEYS are Intl's contract, the VALUES are our choice)
  static INTL_TWO_DIGIT = '2-digit';
  static INTL_NUMERIC = 'numeric';
  static INTL_SHORT = 'short';
  static INTL_HOUR_MINUTE = Object.freeze({hour: '2-digit', minute: '2-digit'});
  static INTL_MONTH_DAY = Object.freeze({month: 'short', day: 'numeric'});
  static INTL_DATE_TIME = Object.freeze({month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit', second: '2-digit'});

  /** Options object for a fixed number of decimals: digits(2) -> {minimumFractionDigits: 2, maximumFractionDigits: 2}. */
  static digits(d) { return {minimumFractionDigits: d, maximumFractionDigits: d}; }

  /** Options object for a maximum number of decimals. */
  static maxDigits(d) { return {maximumFractionDigits: d}; }
}
