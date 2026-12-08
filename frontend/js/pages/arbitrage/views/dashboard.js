import { api } from '../../../api/index.js';
import { Button, setLabel, setVariant, whileBusy } from '../../../components/button.js';
import { NumberField } from '../../../components/fields/index.js';
import { act } from '../../../components/toast.js';
import { h, render } from '../../../core/dom.js';
import { View } from '../../../core/view.js';
import { S, fill } from '../../../strings.js';
import { session } from '../../../core/session.js';

/** Collector state and its controls. The opportunities themselves live on the Opportunities tab. */
export class DashboardView extends View {
  constructor() {
    super({id: 'dashboard', label: S.nav.tabs.arbitrage.dashboard});
    const life = this.life;
  const collectBtn = Button({label: S.dashboard.btn.startCollecting, onClick: toggleCollect});
  const interval = new NumberField({label: S.dashboard.label.every, suffix: 's', inline: true, min: 5, max: 3600, value: 10}).onChange(saveInterval);
  const refreshBtn = Button({label: S.dashboard.btn.refreshNow, variant: 'secondary', onClick: () => whileBusy(refreshBtn, async () => { await act(() => api.refresh()); })});
  for (const x of [collectBtn, interval.el, refreshBtn]) x.classList.add('admin-only');          // the collector is run by an administrator
  const info = h('span', {class: 'mut'});
  const el = h('section', {}, h('h1', {text: S.nav.tabs.arbitrage.dashboard}), h('div', {class: 'toolbar'}, collectBtn, interval.el, refreshBtn, info));

  /** One pushed dashboard message: the collector state (the opportunity cards are on the Opportunities tab). */
  function onPush(d) {
    const s = d.state;
    setLabel(collectBtn, s.collecting ? S.dashboard.btn.stopCollecting : S.dashboard.btn.startCollecting); setVariant(collectBtn, s.collecting ? 'danger' : 'primary');
    if (document.activeElement !== interval.input) interval.value = s.interval_s;
    const errs = Object.values(s.errors || {});
    const q = s.scheduler;
    render(info, fill(S.dashboard.msg.runs, {n: s.runs}) + (s.took_s != null ? fill(S.dashboard.msg.lastTook, {s: s.took_s}) : ''), q?.oldest_age_s != null ? fill(S.dashboard.msg.oldestQuote, {s: q.oldest_age_s}) : null, q?.deferred ? fill(S.dashboard.msg.waiting, {n: q.deferred}) : null, s.overruns ? fill(S.dashboard.msg.overruns, {n: s.overruns}) : null, errs.length ? [' · ', h('span', {class: 'neg', text: fill(S.dashboard.msg.marketErrors, {n: errs.length, first: errs[0]})})] : null);
  }
  async function toggleCollect() {
    const on = collectBtn.textContent === S.dashboard.btn.startCollecting;
    await act(() => (async () => { if (interval.number != null) await api.settings.patch({'collector.interval_s': interval.number}); return api.collector.set(on); })(), on ? S.dashboard.msg.collecting : S.dashboard.msg.stopped);
  }
  function saveInterval() { return act(() => api.settings.patch({'collector.interval_s': interval.number}), S.dashboard.msg.intervalSaved); }

    this.el = el;
    this.onShow = () => { if (session.activeId != null) life.live('dashboard', {user_id: session.activeId}, onPush); };
  }
}
