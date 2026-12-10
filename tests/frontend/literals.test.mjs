// Literal scan: a literal must live in its owning module under common/literals/ (or css/literals.css), never at a call site.
// Guards the rule the frontend rework established, so a new px width, colour, route or API path fails here instead of drifting back
// into the views. Plain node, no DOM, no stack.
import { readdirSync, readFileSync, statSync } from 'node:fs';
import { join, relative } from 'node:path';

const JS = new URL('../../frontend/js/', import.meta.url).pathname;
const HTML = new URL('../../frontend/index.html', import.meta.url).pathname;
const files = d => readdirSync(d).flatMap(n => { const p = join(d, n); return statSync(p).isDirectory() ? files(p) : p.endsWith('.js') ? [p] : []; });
const owns = f => f.includes('/common/literals/') || f.includes('/common/text/');
const sources = files(JS).filter(f => !owns(f));

let failed = 0;
const check = (ok, msg) => { console.log(`${ok ? 'ok  ' : 'FAIL'} ${msg}`); if (!ok) failed = 1; };
const code = f => readFileSync(f, 'utf8').split('\n')
  .filter(line => !/^\s*(\*|\/\*|\/\/)/.test(line))                       // prose in doc comments is not code
  .join('\n');

const hits = (pattern, where = sources) => where.filter(f => pattern.test(code(f))).map(f => relative(JS, f));

check(hits(/(width|minWidth):\s*'\d+px'/).length === 0, `no px column width outside DimensionLiterals${hits(/(width|minWidth):\s*'\d+px'/).length ? ': ' + hits(/(width|minWidth):\s*'\d+px'/).slice(0, 5).join(', ') : ''}`);
check(hits(/#[0-9a-fA-F]{6}\b/).length === 0, `no hex colour outside ColourLiterals${hits(/#[0-9a-fA-F]{6}\b/).length ? ': ' + hits(/#[0-9a-fA-F]{6}\b/).slice(0, 5).join(', ') : ''}`);
check(hits(/href:\s*'#/).length === 0, `no href built by hand outside RouteLiterals${hits(/href:\s*'#/).length ? ': ' + hits(/href:\s*'#/).slice(0, 5).join(', ') : ''}`);
check(hits(/location\.hash\s*=\s*'#/).length === 0, 'no hash navigation built by hand outside RouteLiterals');

const apiFiles = files(join(JS, 'api'));                       // one module per resource: they only hand the transport a path from ApiRouteLiterals
const apiBad = apiFiles.filter(f => /transport\.(get|post|patch|put|delete|upload)\(\s*['"`]/.test(code(f)) || /`[a-z]+\/\$\{/.test(code(f)));
check(apiBad.length === 0, `api/ builds every path from ApiRouteLiterals${apiBad.length ? ': ' + apiBad.map(f => relative(JS, f)).slice(0, 5).join(', ') : ''}`);
const fetchUsers = sources.filter(f => /\bfetch\(/.test(code(f))).map(f => relative(JS, f));      // ONE class sends, everything else describes
check(fetchUsers.length === 1 && fetchUsers[0] === 'api/transport/index.js', `only api/transport/index.js calls fetch${fetchUsers.length ? ': ' + fetchUsers.join(', ') : ''}`);

// our own vocabulary, not the browser's: the h() prop protocol and the Intl option values live in literals too
const domFile = join(JS, 'core/dom/build.js'), formatFile = join(JS, 'common/format/index.js');
check(!/'(class|text|style|on)'/.test(code(domFile)), 'h() compares the prop protocol from DomLiterals');
check(!/toLocale\w*String\([^;]*\{[^}]*'/.test(code(formatFile)), 'format.js passes Intl options from FormatLiterals');

// index.html owns exactly the bootstrap literals: doctype, lang, charset, viewport, the title fallback and the two asset paths.
const html = readFileSync(HTML, 'utf8');
const BOOTSTRAP = [/^<!doctype html>$/i, /^<html lang="en">$/, /^<meta charset="utf-8">$/,
  /^<meta name="viewport" content="width=device-width, initial-scale=1">$/, /^<title>BasisArbitrager<\/title>$/,
  /^<link rel="stylesheet" href="\/static\/css\/main\.css">$/, /^<script type="module" src="\/static\/js\/main\.js"><\/script>$/, /^<\/?[a-z]+>$/, /^<\/?head>$/, /^<\/?body>$/, /^<\/html>$/];
const stray = html.split('\n').map(l => l.trim()).filter(Boolean).filter(l => !l.startsWith('<!--') && !BOOTSTRAP.some(r => r.test(l)));
check(!stray.length, `index.html holds only the bootstrap literals${stray.length ? ': ' + stray.slice(0, 3).join(' | ') : ''}`);
process.exit(failed);
