import { describe, expect, it } from 'vitest';
import { translate } from './i18n';
import {
    cartCount, cartTotal, choiceLabels, defaultChoices, localDescription, localName, orderLines, readMenu, refreshCart, sameDrink, togglePick,
} from './menu';

describe('screen text', () => {
    it('fills in values and picks the singular in English', () => {
        expect(translate('en', 'cart.drinks', { count: 1 })).toBe('1 drink');
        expect(translate('en', 'cart.drinks', { count: 3 })).toBe('3 drinks');
        expect(translate('zh', 'cart.drinks', { count: 1 })).toBe('1 杯饮品');
    });

    it('falls back to English, then to the key', () => {
        expect(translate('fr', 'cart.total')).toBe('Total');
        expect(translate('zh', 'no.such.key')).toBe('no.such.key');
    });
});

describe('names by language', () => {
    const tea = { name: 'Milk Tea', names: { 'zh-Hans': '奶茶' }, description: 'Black tea.', descriptions: {} };

    it('uses the Chinese name when there is one, else the plain name', () => {
        expect(localName(tea, 'zh')).toBe('奶茶');
        expect(localName(tea, 'en')).toBe('Milk Tea');
        expect(localName({ name: 'Oolong', names: {} }, 'zh')).toBe('Oolong');
        expect(localDescription(tea, 'zh')).toBe('Black tea.');
    });
});

describe('order quantities', () => {
    const group = (code, min, max, options) => ({ code, name: code, names: {}, min, max, options });
    const opt = (code, price = 0, extra = {}) => ({ code, name: code, names: {}, price, default: false, sold_out: false, ...extra });
    const tea = {
        id: 'a', name: 'Oolong', price: 300,
        groups: [
            group('size', 1, 1, [opt('small', 0, { default: true }), opt('large', 100)]),
            group('toppings', 0, 2, [opt('pearls', 50), opt('jelly', 60), opt('aloe', 70, { sold_out: true })]),
        ],
    };
    const line = { drink: tea, choices: { size: ['small'], toppings: ['pearls'] }, qty: 3 };

    it('counts, prices and sends one entry per cart line', () => {
        const items = [line, { drink: tea, choices: { size: ['large'], toppings: [] } }];
        expect(cartCount(items)).toBe(4);
        expect(cartTotal(items)).toBe(3 * 350 + 400);
        expect(orderLines(items)).toEqual([
            { item: 'a', qty: 3, options: { size: ['small'], toppings: ['pearls'] } },
            { item: 'a', qty: 1, options: { size: ['large'], toppings: [] } },
        ]);
    });

    it('treats the same drink with other options as a different cup', () => {
        expect(sameDrink(line, { ...line, qty: 1 })).toBe(true);
        expect(sameDrink(line, { ...line, choices: { size: ['large'], toppings: ['pearls'] } })).toBe(false);
        expect(sameDrink(line, { ...line, drink: { ...tea, id: 'b' } })).toBe(false);
    });

    it('starts from the defaults and follows each group\'s limits', () => {
        const [size, toppings] = tea.groups;
        expect(defaultChoices(tea)).toEqual({ size: ['small'], toppings: [] });
        expect(togglePick(size, ['small'], 'large')).toEqual(['large']);
        expect(togglePick(size, ['small'], 'small')).toEqual(['small']); // one is required
        expect(togglePick(toppings, [], 'pearls')).toEqual(['pearls']);
        expect(togglePick(toppings, ['pearls', 'jelly'], 'aloe')).toEqual(['pearls', 'jelly']); // at most 2
        expect(togglePick(toppings, ['pearls'], 'pearls')).toEqual([]);
    });

    it('writes the chosen options in words and drops what the menu no longer has', () => {
        expect(choiceLabels(tea, line.choices, 'en')).toEqual(['small', 'pearls']);
        const moved = refreshCart([line], [{ ...tea, groups: [tea.groups[0]] }]);
        expect(moved[0].choices).toEqual({ size: ['small'] });
        expect(refreshCart([line], [])).toEqual([]);
    });

    it('reads the Nutri-Grade from the item', () => {
        const { items } = readMenu({ categories: [{ id: 1, name: 'Tea', names: {}, items: [
            { id: 'x', name: 'X', price: 1, groups: [], info: { nutri_grade: 'C', sugar_percent: 7 } },
            { id: 'y', name: 'Y', price: 1, groups: [], info: { nutri_grade: 'A' } },
            { id: 'z', name: 'Z', price: 1, groups: [], info: {} },
        ] }] });
        expect(items[0].nutri).toEqual({ grade: 'C', sugar_percent: 7, label_required: true });
        expect(items[1].nutri.label_required).toBe(false);
        expect(items[2].nutri).toBeNull();
    });
});
