// The reader for src/data/facts.yaml, plus the formulas.
//
// The sheet holds raw inputs. Everything derived from them, and everything
// counted from the repo, is computed here, so a number that depends on another
// number can never be edited out of step with it.
//
//   fact('hub.price')              -> "$3,149"
//   fact('hub.amortized_monthly')  -> "$52.48"
//   fact('docs.field_notes')       -> "265"
//
// fact() always returns display text and throws on a name it does not know.
// number() returns the raw numeric value for further arithmetic.

import fs from 'node:fs';
import path from 'node:path';
import { parse as parseYaml } from 'yaml';
import { listFieldNotes } from './field-notes.mjs';

const ROOT = process.cwd();
const DOCS_DIR = path.resolve(ROOT, 'src/content/docs');
const SHEET = path.resolve(ROOT, 'src/data/facts.yaml');

export const sheet = parseYaml(fs.readFileSync(SHEET, 'utf-8'));

const money = (amount, digits = 2) =>
	`$${Number(amount).toLocaleString('en-US', { minimumFractionDigits: digits, maximumFractionDigits: digits })}`;

function countFiles(dir, matches) {
	let total = 0;
	for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
		if (entry.isDirectory()) total += countFiles(path.join(dir, entry.name), matches);
		else if (matches(entry.name)) total += 1;
	}
	return total;
}

const { hub, floor } = sheet;

// name -> () => value. Thunks, so nothing touches the disk until it is asked for.
const formulas = {
	// The hub, as bought.
	'hub.name': () => hub.name,
	'hub.chip': () => hub.chip,
	'hub.cpu_cores': () => hub.cpu_cores,
	'hub.gpu_cores': () => hub.gpu_cores,
	'hub.memory': () => `${hub.memory_gb} GB`,
	'hub.storage': () => hub.storage,
	'hub.footprint': () => hub.footprint,
	'hub.bought': () => hub.bought,
	'hub.currency': () => hub.currency,
	'hub.price': () => money(hub.price, 0),
	'hub.amortization_years': () => hub.amortization_years,
	'hub.amortized_monthly': () => money(number('hub.amortized_monthly')),
	// Two phrases the pages reuse whole, built from the cells above.
	'hub.summary': () => `an ${hub.chip} ${hub.name} with ${hub.memory_gb} GB and ${hub.storage}`,
	'hub.receipt': () => `${money(hub.price, 0)} ${hub.currency} before tax in ${hub.bought}`,

	// The install floor.
	'floor.memory': () => `${floor.memory_gb} GB`,

	// Counted from the repo at build time.
	'docs.pages': () => countFiles(DOCS_DIR, (name) => name.endsWith('.mdx')),
	'docs.field_notes': () => listFieldNotes().length,
	'docs.illustrations': () => countFiles(DOCS_DIR, (name) => /\.(png|jpe?g|webp)$/i.test(name)),
};

// Numeric formulas, for callers that keep calculating (Mundi's report).
const numbers = {
	'hub.price': () => hub.price,
	'hub.amortized_monthly': () => hub.price / (hub.amortization_years * 12),
};

function unknown(name, table) {
	return new Error(`Unknown fact "${name}". Known facts: ${Object.keys(table).sort().join(', ')}`);
}

/** Display text for a fact. Throws if the name is not on the sheet. */
export function fact(name) {
	if (!Object.hasOwn(formulas, name)) throw unknown(name, formulas);
	return String(formulas[name]());
}

/** Raw numeric value of a fact, for arithmetic. Throws if it is not numeric. */
export function number(name) {
	if (!Object.hasOwn(numbers, name)) throw unknown(name, numbers);
	return numbers[name]();
}

/** Every fact name, sorted. */
export const factNames = () => Object.keys(formulas).sort();

export { money };
