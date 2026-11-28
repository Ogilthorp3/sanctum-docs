// Build-time index of the dated field notes under operations/.
//
// One reader for every surface that lists them (the landing page logbook and
// the RSS feed), so the two can never disagree about what the newest note is.
// Plain filesystem + frontmatter: the note's date is its filename prefix, which
// is the one thing every dated note has had since the first one.

import fs from 'node:fs';
import path from 'node:path';
import { parse as parseYaml } from 'yaml';

const NOTES_DIR = path.resolve(process.cwd(), 'src/content/docs/operations');
const DATED = /^(\d{4})-(\d{2})-(\d{2})-.+\.mdx$/;
// Titles carry their own date ("2026-11-27: Six Flags…", "2026-07-16 — The reply…").
const DATE_PREFIX = /^\d{4}-\d{2}-\d{2}\s*[:—–-]\s*/;

function readFrontmatter(file) {
	const text = fs.readFileSync(file, 'utf-8');
	if (!text.startsWith('---')) return {};
	const end = text.indexOf('\n---', 3);
	if (end === -1) return {};
	try {
		return parseYaml(text.slice(3, end)) ?? {};
	} catch {
		return {};
	}
}

/**
 * Every dated field note, newest first.
 * @returns {{ slug: string, url: string, title: string, description: string, date: Date, isoDate: string }[]}
 */
export function listFieldNotes() {
	return fs
		.readdirSync(NOTES_DIR)
		.filter((name) => DATED.test(name))
		.map((name) => {
			const [, y, m, d] = name.match(DATED);
			const slug = name.replace(/\.mdx$/, '');
			const data = readFrontmatter(path.join(NOTES_DIR, name));
			if (data.draft === true) return null;
			const title = String(data.title ?? slug).replace(DATE_PREFIX, '').trim();
			return {
				slug,
				url: `/operations/${slug}/`,
				title,
				description: String(data.description ?? '').trim(),
				// Noon UTC: a note has a day, not an hour, and noon never slips a
				// calendar day in any reader's time zone.
				date: new Date(Date.UTC(Number(y), Number(m) - 1, Number(d), 12)),
				isoDate: `${y}-${m}-${d}`,
			};
		})
		.filter(Boolean)
		.sort((a, b) => (a.isoDate === b.isoDate ? b.slug.localeCompare(a.slug) : b.isoDate.localeCompare(a.isoDate)));
}
