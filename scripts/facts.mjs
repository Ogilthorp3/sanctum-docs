#!/usr/bin/env node
// pnpm facts — print every name on the facts sheet with its current value.
// Run it from the repo root, before quoting a fact or after changing one.

import { fact, factNames } from '../src/lib/facts.mjs';

const names = factNames();
const width = Math.max(...names.map((name) => name.length));

for (const name of names) {
	console.log(`${name.padEnd(width)}  ${fact(name)}`);
}
