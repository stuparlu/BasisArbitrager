import { h } from '../../core/dom/build.js';
import { S } from '../../common/literals/index.js';

const VARIANTS = {primary: 'btn--primary', secondary: 'btn--secondary', danger: 'btn--danger', link: 'btn--link'};
const SIZES = {md: '', sm: 'btn--sm'};
const BUTTON_VARIANTS = Object.keys(VARIANTS);

/** variant: primary (main action) | secondary (neutral) | danger (destructive) | link (inline text). size: md | sm.
 *  submit: true makes it the submit button of its Form instead of using onClick. */
export function Button({label, variant = 'primary', size = 'md', onClick, submit = false, disabled = false, title} = {}) {
  if (!VARIANTS[variant]) throw new Error(`unknown button variant '${variant}' (use ${BUTTON_VARIANTS.join(', ')})`);
  if (!(size in SIZES)) throw new Error(`unknown button size '${size}'`);
  return h('button', {type: submit ? 'submit' : 'button', class: ['btn', VARIANTS[variant], SIZES[size]], title, disabled, onClick}, label);
}

export function setVariant(btn, variant) {
  if (!VARIANTS[variant]) throw new Error(`unknown button variant '${variant}'`);
  for (const c of Object.values(VARIANTS)) btn.classList.remove(c);
  btn.classList.add(VARIANTS[variant]);
}

export const setLabel = (btn, label) => { btn.textContent = label; };

/** Disable a button while `fn` runs so a slow action cannot be fired twice. */
export async function whileBusy(btn, fn, busyLabel) {
  const label = btn.textContent; btn.disabled = true; if (busyLabel) btn.textContent = busyLabel;
  try { return await fn(); } finally { btn.disabled = false; btn.textContent = label; }
}

/** Small ✕ button, e.g. to remove a row. */
export const CloseButton = onClick => Button({label: S.buttons.components.button.btn.close, variant: 'secondary', size: 'sm', onClick, title: S.messages.components.button.tip.remove});
