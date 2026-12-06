/* Admin-tweakable settings (table `settings`), loaded once at start and again after the admin saves. Views read them with setting('ui.live_ticks_max'). */
import { api } from '../api/index.js';

const FALLBACK = {'ui.live_ticks_max': 600, 'collector.history_days': 7, 'collector.max_quote_age_s': 30};      // used until the first load succeeds
let values = {...FALLBACK};

export async function loadSettings() {
  try { values = {...FALLBACK, ...Object.fromEntries((await api.settings.list()).map(s => [s.key, s.value]))}; } catch { /* keep the previous values */ }
  return values;
}

/** Setting in milliseconds (keys are seconds). */
export const ms = key => values[key] * 1000;
export const setting = key => values[key];
