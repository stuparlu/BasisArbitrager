/** Every time value the UI owns, in milliseconds: socket cadence and backoff, banner delay, toast lifetimes, reload and
 *  refetch waits, the dashboard tick and the chart's minimum span. Read as `TimeLiterals.SOCKET_PING_MS`. */
export class TimeLiterals {
  static SOCKET_PING_MS = 20_000;
  static SOCKET_SILENT_MS = 50_000;
  static SOCKET_MAX_BACKOFF_MS = 15_000;
  static SOCKET_BACKOFF_BASE_MS = 500;
  static SOCKET_BACKOFF_MAX_DOUBLING = 6;

  static BANNER_DELAY_MS = 1500;
  static TOAST_SHORT_MS = 3500;
  static TOAST_BAD_MS = 8000;
  static RELOAD_AFTER_ACTION_MS = 1200;
  static RELOAD_IMMEDIATE_MS = 0;

  static HISTORY_REFETCH_MS = 250;
  static AGE_TICK_MS = 1000;
  static CHART_MIN_SPAN_MS = 30_000;
}
