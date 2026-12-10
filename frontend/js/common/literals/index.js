/** Every text the frontend shows, assembled from the KIND modules beside this file: `errors/` holds the coded API error
 *  texts (key path shared with the backend), every other text lives under `text/` — `messages/` and `components/<kind>/`.
 *  This barrel is the single import point (`S` + `fill`) because there is no build step and nothing else can join the kinds.
 *  Key path `<kind>.<screen>.<group>.<key>` — e.g. `S.titles.dashboard.col.market`, `S.messages.admin.users.msg.renamed`,
 *  `S.errors.auth.notLoggedIn`. Read by property, never typed as a literal at the call site.
 *  A text with a variable part carries `{name}` placeholders and is filled with `fill(S.x.y, {name: value})`
 *  (or `S.x.y.fill({name: value})`); a new text is a new key in the kind module first.
 *  This module is the single import point: pages and components import `S` and `fill` from here.
 *  Spec: docs/frontend/plan.md, step 20; machinery: common/text/; tests: tests/frontend/strings.test.mjs. */
import {ErrorsLiterals} from './errors/ErrorsLiterals.js';
import {TitlesLiterals} from './text/components/titles/TitlesLiterals.js';
import {ButtonsLiterals} from './text/components/buttons/ButtonsLiterals.js';
import {MessagesLiterals} from './text/messages/MessagesLiterals.js';
import {LabelsLiterals} from './text/components/labels/LabelsLiterals.js';
import {NotesLiterals} from './text/components/notes/NotesLiterals.js';
import {EmptyLiterals} from './text/components/empty/EmptyLiterals.js';
import {PlaceholdersLiterals} from './text/components/placeholders/PlaceholdersLiterals.js';
import {BadgesLiterals} from './text/components/badges/BadgesLiterals.js';
import {TextsLiterals} from './text/components/texts/TextsLiterals.js';

export {fill} from '../text/TextMessage.js';

export const S = Object.freeze({
  errors: ErrorsLiterals.errors,
  titles: TitlesLiterals.titles,
  buttons: ButtonsLiterals.buttons,
  messages: MessagesLiterals.messages,
  labels: LabelsLiterals.labels,
  notes: NotesLiterals.notes,
  empty: EmptyLiterals.empty,
  placeholders: PlaceholdersLiterals.placeholders,
  badges: BadgesLiterals.badges,
  texts: TextsLiterals.texts,
});
