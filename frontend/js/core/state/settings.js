/* Admin-tweakable settings (table `settings`), loaded once at start and again after the admin saves. Views read them with
 * settings.get(VocabularyLiterals.SETTINGS.liveTicksMax) or settings.ms(...) for a value the UI uses as a period.
 * ONE instance (`settings`, at the bottom); every operation is a method of it. */
import { api } from '../../api/index.js';
import {VocabularyLiterals} from '../../common/literals/vocabulary/VocabularyLiterals.js';
import {TimeLiterals} from '../../common/literals/time/TimeLiterals.js';

export class Settings {
  /** Used until the first load succeeds (or when the server has never been reached). */
  static FALLBACK = {[VocabularyLiterals.SETTINGS.liveTicksMax]: 600, [VocabularyLiterals.SETTINGS.collectorHistoryDays]: 7};

  constructor() {
    this.values = {...this.constructor.FALLBACK};
  }

  async load() {
    try { this.values = {...this.constructor.FALLBACK, ...Object.fromEntries((await api.settings.list()).map(s => [s.key, s.value]))}; } catch { /* keep the previous values */ }
    return this.values;
  }

  get(key) { return this.values[key]; }

  /** Setting in milliseconds (keys are seconds). */
  ms(key) { return this.values[key] * TimeLiterals.AGE_TICK_MS; }
}

export const settings = new Settings();
