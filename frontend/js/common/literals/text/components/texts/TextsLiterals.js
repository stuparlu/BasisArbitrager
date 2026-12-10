/** Texts of the `texts` kind, read as `TextsLiterals.texts`. Key path `<kind>.<screen>.<group>.<key>`: the first segment is the
 *  kind, then the screen; the old group name is kept, so two groups with the same leaf name do not collide. */
import {TextGroup} from '../../../../text/TextGroup.js';


export class TextsLiterals {
  static texts = new TextGroup('texts', {
    opportunities: {
      detail: {routes: 'Routes', threshold: 'Threshold: {bps} bps'},
    },
  });
}
