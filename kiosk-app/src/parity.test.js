// The kiosk adds up an order's price on its own to show it before it is placed. This checks that sum
// against what the base's quote answered for the same lines (src/baseQuotes.json, taken from a
// practice copy of the base). If it fails after a change in the base's pricing, make the kiosk
// match and refresh the file; if it fails after a kiosk change, the sum on screen is now wrong.
import { describe, expect, it } from 'vitest';
import quotes from './baseQuotes.json';
import { cartTotal, defaultChoices, lineTotal, optionsFor, orderLines, readMenu, unitPrice } from './menu';

const { items } = readMenu(quotes.menu);
const byId = new Map(items.map((item) => [item.id, item]));
const lineFor = (c) => {
    const drink = byId.get(c.item);
    return { drink, qty: c.qty, choices: { ...defaultChoices(drink), ...c.options } };
};

describe('kiosk prices match the base', () => {
    it.each(quotes.cases.map((c) => [byId.get(c.item).name, c]))('%s', (_, c) => {
        const line = lineFor(c);
        expect(unitPrice(line.drink, line.choices)).toBe(c.unit_price);
        expect(lineTotal(line)).toBe(c.total);
    });

    it('sums a whole cart like a quote of all its lines', () => {
        const lines = quotes.cases.map(lineFor);
        expect(cartTotal(lines)).toBe(quotes.cases.reduce((sum, c) => sum + c.total, 0));
    });

    it('sends the choices of every group, the way the base takes them', () => {
        const c = quotes.cases[0];
        const sent = orderLines([lineFor(c)])[0];
        expect(sent).toEqual({ item: c.item, qty: c.qty, options: optionsFor(byId.get(c.item), lineFor(c).choices) });
        expect(Object.keys(sent.options)).toEqual(['size', 'sugar', 'ice']);
    });
});
