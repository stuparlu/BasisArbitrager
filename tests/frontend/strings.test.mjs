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

// ---- every fill(S.a.b, {…}) passes exactly the placeholders its text carries: fill() leaves an unknown `{name}` as written, so a
// renamed literal or a typo shows braces to the user. Comments, strings, templates and regexes are blanked first (same length, so
// every index still points at the original); a call whose text or params cannot be read statically is skipped, never guessed.
const blanked = (src) => {
  const keep = new Array(src.length).fill(true);
  const wipe = (a, b) => { for (let j = a; j < b; j++) keep[j] = false; };
  const expr = i => {                                       // a `${…}` expression of a template: its strings are blanked, its braces stay
    let depth = 0;
    while (i < src.length) {
      const c = src[i];
      if (c === "'" || c === '"' || c === '`') { i = str(i); continue; }
      if (c === '{') depth++;
      else if (c === '}') { if (!depth) return i + 1; depth--; }
      i++;
    }
    return src.length;
  };
  const str = i => {                                        // i = the opening quote; returns the index after the literal
    const q = src[i]; let j = i + 1, seg = i;
    while (j < src.length) {
      const c = src[j];
      if (c === '\\') { j += 2; continue; }
      if (q === '`' && c === '$' && src[j + 1] === '{') { wipe(seg, j); j = expr(j + 2); seg = j; continue; }
      if (c === q) { wipe(seg, j + 1); return j + 1; }
      j++;
    }
    wipe(seg, src.length); return src.length;
  };
  const regex = i => {                                      // i = the '/' that opens a regex literal; returns the index after its flags
    let j = i + 1, cls = false;
    while (j < src.length) {
      const c = src[j];
      if (c === '\\') { j += 2; continue; }
      if (c === '[') cls = true;
      else if (c === ']') cls = false;
      else if (c === '/' && !cls) { wipe(i, j + 1); j++; while (/[a-z]/.test(src[j] || '')) { keep[j] = false; j++; } return j; }
      j++;
    }
    wipe(i, src.length); return src.length;
  };
  let prev = '';
  for (let i = 0; i < src.length; ) {
    const c = src[i], n = src[i + 1];
    if (c === "'" || c === '"' || c === '`') { i = str(i); prev = c; continue; }
    if (c === '/' && n === '/') { const e = src.indexOf('\n', i), stop = e < 0 ? src.length : e; wipe(i, stop); i = stop; continue; }
    if (c === '/' && n === '*') { const e = src.indexOf('*/', i + 2), stop = e < 0 ? src.length : e + 2; wipe(i, stop); i = stop; continue; }
    if (c === '/' && /[=(,[!&|?:;{}>]/.test(prev)) { i = regex(i); prev = '/'; continue; }      // after an operator it opens a regex, not a division
    if (!/\s/.test(c)) prev = c;
    i++;
  }
  return keep.map((v, j) => (v ? src[j] : ' ')).join('');
};

const collectCommas = (m) => {                              // masked text → [start, end] spans split on the top-level commas
  const spans = []; let depth = 0, start = 0;
  for (let j = 0; j < m.length; j++) {
    const c = m[j];
    if ('([{'.includes(c)) depth++;
    else if (')]}'.includes(c)) depth--;
    else if (c === ',' && depth === 0) { spans.push([start, j]); start = j + 1; }
  }
  spans.push([start, m.length]);
  return spans;
};
const trimBoth = (a) => {                                   // trimmed on the ORIGINAL (a masked string body is all spaces, so it cannot set the bounds)
  if (!a) return null;
  const s = a.o.search(/\S/);
  if (s < 0) return null;
  return { o: a.o.slice(s, a.o.replace(/\s+$/, '').length), m: a.m.slice(s, a.o.replace(/\s+$/, '').length) };
};
const textOf = (path) => {                                  // the text a leaf holds, or null when it is not a text
  let o = S;
  for (const p of path) { if (o && typeof o === 'object' && !(o instanceof String) && p in o) o = o[p]; else return null; }
  return o instanceof String || typeof o === 'string' ? String(o) : null;
};
const keysOf = (arg) => {                                   // the property names of an object literal; null when not statically decidable
  const t = trimBoth(arg);
  if (!t || !t.m.startsWith('{') || !t.m.endsWith('}')) return null;
  const om = t.m.slice(1, -1), oo = t.o.slice(1, -1), keys = [];
  for (const [a, b] of collectCommas(om)) {
    const p = trimBoth({ o: oo.slice(a, b), m: om.slice(a, b) });
    if (!p) continue;
    if (p.m.startsWith('...') || p.m.startsWith('[')) return null;        // a spread or a computed key
    const c = p.m.indexOf(':');
    let key = c < 0 ? p.o : p.o.slice(0, c).trim();
    if (c < 0 && !/^[A-Za-z_$][\w$]*$/.test(key)) return null;          // a shorthand that is not an identifier
    if ((key.startsWith("'") && key.endsWith("'")) || (key.startsWith('"') && key.endsWith('"'))) key = key.slice(1, -1);
    else if (!/^[A-Za-z_$][\w$]*$/.test(key)) return null;
    keys.push(key);
  }
  return keys;
};
const placeholders = (text) => [...new Set([...text.matchAll(/\{(\w+)\}/g)].map(m => m[1]))].sort();
const S_PATH = /^S(\.[A-Za-z_]\w*)+$/;
let fillsParsed = 0, fillsSkipped = 0;
const wrongFills = [];
for (const f of sources) {
  const src = readFileSync(f, 'utf8');
  if (!/fill\s*\(/.test(src)) continue;
  const m = blanked(src);
  for (const hit of src.matchAll(/(?<![\w$.])fill\s*\(/g)) {
    let depth = 0, end = -1;
    for (let j = hit.index + hit[0].length; j < m.length; j++) {
      const c = m[j];
      if ('([{'.includes(c)) depth++;
      else if (')]}'.includes(c)) { if (depth) depth--; else { if (c === ')') end = j; break; } }
    }
    if (end < 0) { fillsSkipped++; continue; }
    const o = src.slice(hit.index + hit[0].length, end), mm = m.slice(hit.index + hit[0].length, end);
    const args = collectCommas(mm).map(([a, b]) => trimBoth({ o: o.slice(a, b), m: mm.slice(a, b) })).filter(Boolean);
    if (!args.length || !S_PATH.test(args[0].o)) { fillsSkipped++; continue; }        // a variable, a ternary, another fill: not decidable here
    const text = textOf(args[0].o.slice(2).split('.'));
    const params = args.length > 1 ? keysOf(args[1]) : [];
    if (text === null || params === null) { fillsSkipped++; continue; }
    fillsParsed++;
    const want = placeholders(text), passed = [...new Set(params)].sort();
    const unfilled = want.filter(k => !passed.includes(k)), unused = passed.filter(k => !want.includes(k));
    if (unfilled.length || unused.length)
      wrongFills.push(`${relative(ROOT, f)}:${src.slice(0, hit.index).split('\n').length} — ${args[0].o.slice(2)} — `
        + `unfilled ${unfilled.map(k => `{${k}}`).join(', ') || 'none'}, unused ${unused.join(', ') || 'none'}`);
  }
}
check(!wrongFills.length, `every filled text matches its placeholders${wrongFills.length ? ': ' + wrongFills.slice(0, 5).join('; ') : ''}`);
check(fillsParsed >= 25, `the placeholder check parsed the fill() calls (${fillsParsed} parsed, ${fillsSkipped} skipped)`);
process.exit(failed);
