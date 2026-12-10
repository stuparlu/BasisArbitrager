/** The prop protocol of `h(tag, props, …)`: the names a props object may use besides a real element property or an attribute.
 *  A call site still writes `{class: 'x', text: 'y'}` — these are the names the helper COMPARES against, so the protocol is
 *  named in one place. Read as `DomLiterals.PROP_CLASS`. */
export class DomLiterals {
  static PROP_CLASS = 'class';
  static PROP_TEXT = 'text';
  static PROP_STYLE = 'style';
  static PROP_HANDLER_PREFIX = 'on';          // onClick, onChange, … -> addEventListener('click', …)
}
