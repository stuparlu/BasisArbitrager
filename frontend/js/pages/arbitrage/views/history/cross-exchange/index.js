import { api } from '../../../../../api/index.js';
import { S, fill } from '../../../../../common/literals/index.js';
import { toast } from '../../../../../components/feedback/toast.js';
import { title } from '../../../../../common/format/index.js';
import { View } from '../../../../../core/view/view.js';
import { session } from '../../../../../core/state/session.js';
import {RouteLiterals} from '../../../../../common/literals/routes/RouteLiterals.js';
import { HistoryPanel } from '../panel.js';

/** The Cross-Exchange subtab of History: the shared price and net-gap charts of one watchlist row (window, presets, zoom/pan and the
 *  live follow all live in `HistoryPanel`; the Triangular subtab renders the same panel over its own endpoint). */
export class CrossExchangeHistoryView extends View {
  constructor() {
    super({id: RouteLiterals.SUBTABS.crossExchange, label: S.titles.opportunities.subtab.crossExchange});
    const life = this.life;
    let exchanges = [];

    const panel = new HistoryPanel({source: range => api.history(panel.value, range)});
    const exName = id => title(exchanges.find(e => e.id === id)?.name) ?? `#${id}`;

    this.el = panel.el;
    this.onShow = async () => {
      panel.attach(life);
      try {
        const [watches, all] = await Promise.all([api.watchlist.list(session.activeId), api.exchanges.list()]);
        exchanges = all;
        panel.setOptions(watches.length
          ? watches.map(w => ({value: w.id, label: fill(S.messages.history.msg.watchOption, {pair: w.pair, exchanges: w.exchange_ids.map(exName).join(', ')})}))
          : [{value: '', label: S.placeholders.history.placeholder.watchlistEmpty}]);
        await panel.load();
      } catch (e) { toast(e.message, 'bad'); }
    };
    this.onHide = () => panel.hide();
  }
}
