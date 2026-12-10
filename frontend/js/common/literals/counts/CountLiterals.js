/** Counts and caps: how many ticks a chart draws, when it switches from line to points, how far the socket backoff doubles.
 *  Read as `CountLiterals.CHART_TICKS`. */
export class CountLiterals {
  static CHART_TICKS = 4;
  static CHART_POINT_LIMIT = 60;
  static SOCKET_BACKOFF_MAX_DOUBLING = 6;
}
