import { Lifecycle } from './lifecycle.js';

/**
 * Base class of one tab view: `id` and `label` for the tab, `el` for the page, and the live subscriptions/timers the view owns.
 * show() starts from a clean lifecycle and calls onShow(); hide() stops everything the view started and calls onHide().
 * Subclasses build their element in the constructor and set onShow (and onHide when they hold something else to release).
 */
export class View {
  constructor({id, label}) {
    this.id = id;
    this.label = label;
    this.el = null;
    this.life = new Lifecycle();
  }

  show() { this.life.stop(); this.onShow(); }
  hide() { this.life.stop(); this.onHide(); }

  onShow() {}
  onHide() {}
}
