/** Every pixel value the JS owns: canvas geometry, and the column widths / min widths passed to `DataTable`.
 *  Values a stylesheet lays out stay in CSS (`css/literals.css`).
 *  Read as `DimensionLiterals.CHART_PLOT_LEFT`, `DimensionLiterals.TABLE.events.minWidth`. */
export class DimensionLiterals {
  // ---- canvas geometry (components/chart.js)
  static CHART_PLOT_LEFT = 66;
  static CHART_PLOT_RIGHT = 12;
  static CHART_PLOT_TOP = 8;
  static CHART_PLOT_BOTTOM = 24;
  static CHART_LABEL_GAP = 6;              // y label distance from the axis
  static CHART_LABEL_BOTTOM = 8;           // x label distance from the bottom edge
  static CHART_LABEL_CLAMP_LEFT = 36;      // keep the first x label off the y axis
  static CHART_LABEL_CLAMP_RIGHT = 44;     // keep the last x label inside the plot
  static CHART_CLIP_EXTRA = 4;             // clip a little below the plot so points do not spill
  static CHART_FONT = '11px system-ui';
  static CHART_LINE_WIDTH = 1.6;
  static CHART_AXIS_WIDTH = 1;
  static CHART_POINT_RADIUS = 2.2;
  static CHART_TOOLTIP_GAP = 10;
  static CHART_SWATCH_SIZE = 8;
  static CHART_SWATCH_RADIUS = 2;
  static CHART_SWATCH_MARGIN = 5;
  static CHART_TOOLTIP_TOP = 10;
  static CHART_REF_DASH = Object.freeze([5, 4]);      // dash pattern of a reference line (px)

  // ---- table sizes: one object per table — `minWidth` plus one entry per fixed column
  static TABLE = Object.freeze({
    events: Object.freeze({minWidth: '900px', started: '170px', netStart: '100px', netMax: '100px', size: '150px', status: '110px', seen: '80px'}),
    historyTriangles: Object.freeze({minWidth: '1060px', hits: '70px', bestNetBps: '110px', avgNetBps: '110px', available: '100px', longest: '90px', windows: '90px'}),
    historyWindows: Object.freeze({minWidth: '760px', from: '190px', to: '190px', lasted: '90px', bestNetBps: '120px'}),
    crossMarkets: Object.freeze({minWidth: '790px', minWidthDex: '1110px', bid: '100px', ask: '100px', bidSize: '90px', askSize: '90px',
      feeBps: '70px', route: '190px', impactBps: '90px', gasBps: '70px', age: '150px'}),
    crossRoutes: Object.freeze({minWidth: '600px', grossBps: '100px', netBps: '100px', coins: '100px'}),
    triangularHits: Object.freeze({minWidth: '980px', netBps: '90px', grossBps: '90px', size: '140px', profit: '140px', lasted: '70px'}),
  });
}
