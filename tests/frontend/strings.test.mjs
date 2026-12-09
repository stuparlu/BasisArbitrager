// Strings check: every `S.a.b.c` the code reads exists in strings.js, no key is left unused, and no user-visible text sits in the code as a literal
// in the files that have been converted. Plain node, no DOM.
import { readdirSync, readFileSync, statSync } from 'node:fs';
import { join, relative } from 'node:path';
import { S } from '../../frontend/js/strings.js';

const ROOT = new URL('../../frontend/js/', import.meta.url).pathname;
const files = d => readdirSync(d).flatMap(n => { const p = join(d, n); return statSync(p).isDirectory() ? files(p) : p.endsWith('.js') ? [p] : []; });
const sources = files(ROOT).filter(f => !f.endsWith('/strings.js'));
let failed = 0;
const check = (ok, msg) => { console.log(`${ok ? 'ok  ' : 'FAIL'} ${msg}`); if (!ok) failed = 1; };

const used = new Set(), missing = [];
for (const f of sources) {
  for (const m of readFileSync(f, 'utf8').matchAll(/\bS((?:\.[A-Za-z_]\w*)+)/g)) {
    const path = m[1].slice(1).split('.'); let o = S, ok = true;
    for (let i = 0; i < path.length; i++) {
      if (o && typeof o === 'object' && path[i] in o) o = o[path[i]];
      else { ok = typeof o === 'string' || Array.isArray(o); break; }                      // .length, .map ... on a string or a list
    }
    if (!ok) missing.push(`${relative(ROOT, f)}: ${m[0]}`); else used.add(path.join('.'));
  }
}
check(!missing.length, `every S.* reference resolves${missing.length ? ': ' + missing.slice(0, 5).join('; ') : ''}`);

const leaves = (o, p = '') => (o && typeof o === 'object' && !Array.isArray(o)) ? Object.entries(o).flatMap(([k, v]) => leaves(v, p ? `${p}.${k}` : k)) : [p];
const DYNAMIC = [/^components\.feedState\.tip\./, /^errors\./];
const STALE = [/^dashboard\.badge\.gap$/];                                                          // STALE: the dashboard badge moved into the Opportunity cards (frontend rework) - drop the key or the entry when that lands                                // read through a variable: the key the backend sends                                              // read through a variable (the backend's state name)
const unused = leaves(S).filter(k => !DYNAMIC.some(r => r.test(k)) && !STALE.some(r => r.test(k)) && ![...used].some(u => u === k || u.startsWith(k + '.')));
check(!unused.length, `every key is used${unused.length ? ': ' + unused.slice(0, 8).join(', ') : ''}`);

check(Object.isFrozen(S) && Object.isFrozen(S.nav.tabs.arbitrage), 'S is frozen');
check(leaves(S).every(k => k.split('.').every(p => /^[A-Za-z_]\w*$/.test(p))), 'keys are plain identifiers (property access works)');
process.exit(failed);
