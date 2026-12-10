import { api } from '../../../../api/index.js';
import { Button, setLabel, setVariant, whileBusy } from '../../../../components/primitives/button.js';
import { NumberField } from '../../../../components/inputs/fields/index.js';
import { act } from '../../../../components/feedback/toast.js';
import { h, render } from '../../../../core/dom/build.js';
import { View } from '../../../../core/view/view.js';
import { S, fill } from '../../../../common/literals/index.js';
import { session } from '../../../../core/state/session.js';
import {RouteLiterals} from '../../../../common/literals/routes/RouteLiterals.js';
import {IconLiterals} from '../../../../common/literals/icons/IconLiterals.js';
import {TimeLiterals} from '../../../../common/literals/time/TimeLiterals.js';
import {VocabularyLiterals} from '../../../../common/literals/vocabulary/VocabularyLiterals.js';

/** Collector state and its controls. The opportunities themselves live on the Opportunities tab. */
export class DashboardView extends View {
  constructor() {
    super({id: RouteLiterals.VIEWS.arbitrage.dashboard, label: S.titles.nav.tabs.arbitrage.dashboard});
    const life = this.life;
  const collectBtn = Button({label: S.buttons.dashboard.btn.startCollecting, onClick: toggleCollect});
  const interval = new NumberField({label: S.labels.dashboard.label.every, suffix: 's', inline: true, min: 5, max: 3600, value: 10}).onChange(saveInterval);
  const refreshBtn = Button({label: S.buttons.dashboard.btn.refreshNow, variant: 'secondary', onClick: () => whileBusy(refreshBtn, async () => { await act(() => api.refresh()); })});
  for (const x of [collectBtn, interval.el, refreshBtn]) x.classList.add('admin-only');          // the collector is run by an administrator
  const info = h('span', {class: 'mut'});
  const el = h('section', {}, h('h1', {text: S.titles.nav.tabs.arbitrage.dashboard}), h('div', {class: 'toolbar'}, collectBtn, interval.el, refreshBtn, info));

  /** One pushed dashboard message: the collector state (the opportunity cards are on the Opportunities tab). */
  function onPush(d) {
    const s = d.state;
    setLabel(collectBtn, s.collecting ? S.buttons.dashboard.btn.stopCollecting : S.buttons.dashboard.btn.startCollecting); setVariant(collectBtn, s.collecting ? 'danger' : 'primary');
    if (document.activeElement !== interval.input) interval.value = s.interval_s;
    const errs = Object.values(s.errors || {});
    const q = s.scheduler;
    render(info, fill(S.messages.dashboard.msg.runs, {n: s.runs}) + (s.took_s != null ? fill(S.messages.dashboard.msg.lastTook, {s: s.took_s}) : ''), q?.oldest_age_s != null ? fill(S.messages.dashboard.msg.oldestQuote, {s: q.oldest_age_s}) : null, q?.deferred ? fill(S.messages.dashboard.msg.waiting, {n: q.deferred}) : null, s.overruns ? fill(S.messages.dashboard.msg.overruns, {n: s.overruns}) : null, errs.length ? [IconLiterals.SEPARATOR, h('span', {class: 'neg', text: fill(S.messages.dashboard.msg.marketErrors, {n: errs.length, first: errs[0]})})] : null);
  }
  async function toggleCollect() {
    const on = collectBtn.textContent === String(S.buttons.dashboard.btn.startCollecting);
    await act(() => (async () => { if (interval.number != null) await api.settings.patch({'collector.interval_s': interval.number}); return api.collector.set(on); })(), on ? S.messages.dashboard.msg.collecting : S.messages.dashboard.msg.stopped);
  }
  function saveInterval() { return act(() => api.settings.patch({'collector.interval_s': interval.number}), S.messages.dashboard.msg.intervalSaved); }

    this.el = el;
    this.onShow = () => { if (session.activeId != null) life.live(VocabularyLiterals.TOPICS.dashboard, {user_id: session.activeId}, onPush); };
  }
}
