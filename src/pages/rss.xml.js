// /rss.xml — the field notes as a feed, so the open build can be followed
// without visiting. Built by hand rather than with a feed library: it is
// thirty lines of XML, and one less dependency to keep patched.

import { listFieldNotes } from '../lib/field-notes.mjs';

const MAX_ITEMS = 50;

const escapeXml = (value) =>
	String(value)
		.replace(/&/g, '&amp;')
		.replace(/</g, '&lt;')
		.replace(/>/g, '&gt;')
		.replace(/"/g, '&quot;')
		.replace(/'/g, '&apos;');

export function GET(context) {
	const site = String(context.site ?? 'https://www.sanctum.run').replace(/\/$/, '');
	const notes = listFieldNotes().slice(0, MAX_ITEMS);

	const items = notes
		.map((note) =>
			[
				'    <item>',
				`      <title>${escapeXml(note.title)}</title>`,
				`      <link>${site}${note.url}</link>`,
				`      <guid isPermaLink="true">${site}${note.url}</guid>`,
				`      <pubDate>${note.date.toUTCString()}</pubDate>`,
				`      <description>${escapeXml(note.description)}</description>`,
				'    </item>',
			].join('\n'),
		)
		.join('\n');

	const xml = [
		'<?xml version="1.0" encoding="UTF-8"?>',
		'<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">',
		'  <channel>',
		'    <title>Le Sanctum — Field Notes</title>',
		`    <link>${site}/</link>`,
		`    <atom:link href="${site}/rss.xml" rel="self" type="application/rss+xml" />`,
		'    <description>Dated field notes from a haus built in the open: what broke, what held, and what we changed.</description>',
		'    <language>en</language>',
		// The newest note's day, not the build time, so an unchanged corpus
		// produces an unchanged feed.
		notes.length ? `    <lastBuildDate>${notes[0].date.toUTCString()}</lastBuildDate>` : '',
		items,
		'  </channel>',
		'</rss>',
		'',
	]
		.filter((line) => line !== '')
		.join('\n');

	return new Response(`${xml}\n`, {
		headers: { 'Content-Type': 'application/rss+xml; charset=utf-8' },
	});
}
