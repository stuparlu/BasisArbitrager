/* Querying the tree: the two wrappers every page uses instead of writing `document.querySelector` itself. */

export const $ = (s, r = document) => r.querySelector(s);
export const $$ = (s, r = document) => [...r.querySelectorAll(s)];
