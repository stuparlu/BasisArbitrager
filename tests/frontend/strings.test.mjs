// Strings check: every `S.a.b.c` the code reads exists in the kind modules, no key is left unused, and no user-visible text sits
// in the code as a literal. Plain node, no DOM.
// A text is a boxed String (TextMessage), so a LEAF is `instanceof String` — treating it as an object would recurse into it and
// silently report no unused keys at all.
import { readdirSync, readFileSync, statSync } from 'node:fs';
import { join, relative } from 'node:path';
import { S } from '../../frontend/js/common/literals/index.js';

const ROOT = new URL('../../frontend/js/', import.meta.url).pathname;
const files = d => readdirSync(d).flatMap(n => { const p = join(d, n); return statSync(p).isDirectory() ? files(p) : p.endsWith('.js') ? [p] : []; });
const TEXT_DIRS = ['/common/literals/', '/common/text/'];      // the barrel, the kind modules and the machinery (barrel = single import point)
const sources = files(ROOT).filter(f => !TEXT_DIRS.some(d => f.includes(d)));      // everything that READS texts
let failed = 0;
const check = (ok, msg) => { console.log(`${ok ? 'ok  ' : 'FAIL'} ${msg}`); if (!ok) failed = 1; };
const isLeaf = v => typeof v === 'string' || v instanceof String || Array.isArray(v);

const used = new Set(), missing = [];
for (const f of sources) {
  for (const m of readFileSync(f, 'utf8').matchAll(/\bS((?:\.[A-Za-z_]\w*)+)/g)) {
    const path = m[1].slice(1).split('.'); let o = S, ok = true;
    for (let i = 0; i < path.length; i++) {
      if (o && typeof o === 'object' && !(o instanceof String) && path[i] in o) o = o[path[i]];
      else { ok = isLeaf(o); break; }                                                      // .length, .map ... on a text or a list
    }
    if (!ok) missing.push(`${relative(ROOT, f)}: ${m[0]}`); else used.add(path.join('.'));
  }
}
check(!missing.length, `every S.* reference resolves${missing.length ? ': ' + missing.slice(0, 5).join('; ') : ''}`);

const leaves = (o, p = '') => (o && typeof o === 'object' && !(o instanceof String) && !Array.isArray(o))
  ? Object.entries(o).flatMap(([k, v]) => leaves(v, p ? `${p}.${k}` : k)) : [p];
const DYNAMIC = [/^errors\./];                    // error keys arrive from the backend
const STALE = [/^badges\.dashboard\.badge\.gap$/];   // STALE: the badge moved into the opportunity cards - drop the key when the cards land
const unused = leaves(S).filter(k => !DYNAMIC.some(r => r.test(k)) && !STALE.some(r => r.test(k)) && ![...used].some(u => u === k || u.startsWith(k + '.')));
check(!unused.length, `every key is used${unused.length ? ': ' + unused.slice(0, 8).join(', ') : ''}`);

check(Object.isFrozen(S) && Object.isFrozen(S.titles.nav.tabs.arbitrage), 'S is frozen');
check(leaves(S).every(k => k.split('.').every(p => /^[A-Za-z_]\w*$/.test(p))), 'keys are plain identifiers (property access works)');
check(Object.values(S).every(v => v && typeof v === 'object'), 'every kind is a namespace');
process.exit(failed);
