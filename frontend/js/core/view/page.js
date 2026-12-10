/**
 * Base class of a top-level page (Arbitrage, Reports, Admin): `el` holds its tabs/views, the router calls show(sub) with the
 * part of the hash after the page id, and hide() when another page takes over.
 * Subclasses build their element in the constructor and set onShow (and onHide when they hold something to release).
 */
export class Page {
  constructor() {
    this.el = null;
  }

  show(sub) { this.onShow(sub); }
  hide() { this.onHide(); }

  onShow(_sub) {}
  onHide() {}
}
