/** Fractions and factors: y-axis padding, wheel zoom steps, reconnect jitter, a full turn in radians.
 *  Read as `RatioLiterals.CHART_Y_PADDING`. */
export class RatioLiterals {
  static CHART_Y_PADDING = 0.08;
  static CHART_WHEEL_ZOOM_STEP = 0.03;
  static CHART_WHEEL_ZOOM_STEP_FINE = 0.0015;

  static SOCKET_BACKOFF_JITTER_LOW = 0.7;
  static SOCKET_BACKOFF_JITTER_SPREAD = 0.6;

  static FULL_TURN = Math.PI * 2;
}
