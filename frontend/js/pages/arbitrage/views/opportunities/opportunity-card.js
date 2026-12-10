import { Card } from '../../../../components/primitives/card.js';
import { h, render } from '../../../../core/dom/build.js';

/**
 * Base class of one opportunity card: a persistent card element (`el`), its header (`head`) and a body (`body`).
 * The dashboard keeps one instance per opportunity and calls update(data, context) on every push; subclasses change
 * text and table rows IN PLACE, so the tables' scroll position and any open fold survive.
 * `collapsible` is passed to Card (null = no fold); callers keep the open state because a push redraws the body.
 */
export class OpportunityCard {
  constructor({id, collapsible = null} = {}) {
    this.id = id;
    this.body = h('div', {class: 'stack'});
    this.label = h('span');
    this.summary = h('p', {class: 'mut', hidden: true});
    this.el = Card({title: this.label, collapsible}, this.summary, this.body);
    this.head = this.el.querySelector('h2');
  }

  /** Replace the header line (pair name, badges, threshold). */
  setHeader(...content) { render(this.label, ...content); }

  /** Optional summary line under the header (hidden when there is nothing to say). */
  setSummary(...content) {
    this.summary.hidden = !content.some(x => x != null && x !== false && x !== '');
    render(this.summary, ...content);
  }

  /** Grey the whole card (paused opportunity) without rebuilding it. */
  setEnabled(enabled) { this.el.classList.toggle('stale', !enabled); }

  /** New pushed data. Subclasses override. */
  update(_data, _ctx) {}

  /** Local clock redraw (the Age column); subclasses override when they show ages. */
  tick(_now) {}
}
