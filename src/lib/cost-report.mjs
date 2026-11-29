// Mundi's sample monthly report, added up instead of typed.
//
// The rows come from the facts sheet; the hub's hardware line is its purchase
// price spread over the amortization schedule; every subtotal, the total and
// the per-day figures are sums. Change the price of the Mac, or a single cloud
// line, and the bottom of the report moves with it.

import { sheet, number, money } from './facts.mjs';

const WIDTH = 31; // label + right-aligned amount, the report's fixed gutter
const RULE = '─'.repeat(WIDTH - 2);

const isAmount = (value) => typeof value === 'number';

function line(label, amount, note, indent = '  ') {
	const shown = isAmount(amount) ? money(amount) : String(amount);
	const left = `${indent}${label}`;
	const gap = Math.max(1, WIDTH - left.length - shown.length);
	return `${left}${' '.repeat(gap)}${shown}${note ? `  (${note})` : ''}`;
}

const sum = (rows) => rows.reduce((total, [, amount]) => total + (isAmount(amount) ? amount : 0), 0);
// Round each printed figure the way a report would, then add the rounded
// figures, so the column always foots to the cent.
const cents = (value) => Math.round(value * 100) / 100;

function section(title, rows) {
	const printed = rows.map(([label, amount, note]) => [label, isAmount(amount) ? cents(amount) : amount, note]);
	const subtotal = cents(sum(printed));
	return {
		subtotal,
		text: [title, ...printed.map((row) => line(...row)), `  ${RULE}`, line('Subtotal', subtotal)].join('\n'),
	};
}

export function mundiCostReport() {
	const spec = sheet.mundi_report;
	const hubLine = [`${sheet.hub.name} ${sheet.hub.chip}`, number('hub.amortized_monthly')];

	const sections = [
		section('Cloud AI Spend', spec.cloud),
		section('Compute (estimated)', spec.compute),
		section('Subscriptions', spec.subscriptions),
		section(`Hardware (amortized, ${sheet.hub.amortization_years}yr)`, [hubLine, ...spec.hardware_other]),
	];

	const total = cents(sections.reduce((running, part) => running + part.subtotal, 0));
	const perDay = total / spec.days;

	return [
		`── Sanctum Infrastructure Cost Report: ${spec.month} ──`,
		'',
		sections.map((part) => part.text).join('\n\n'),
		'',
		'═'.repeat(WIDTH),
		line('Total Monthly Cost', total, null, ''),
		line('Cost per day', perDay, null, ''),
		line('Cost per agent per day', perDay / spec.agents, null, ''),
		'',
		'Note: Intangible quality-of-life benefits are',
		'excluded from this calculation.',
	].join('\n');
}
