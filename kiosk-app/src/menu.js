// What the shop's menu looks like to the screens, and the arithmetic on a cart.
// Money in the base is a whole number x 100 (380 = $3.80); only formatting turns it into dollars.

// the most drinks one order may have; the base's own limit is checked when the order is placed
export const MAX_ORDER_DRINKS = 20;

// the name in the corner of the kiosk until the shop has a logo
export const BRAND_NAME = import.meta.env.VITE_BRAND_NAME ?? 'Tea House';

export const money = (cents) => `$${(cents / 100).toFixed(2)}`;

// The screen's language ('en', 'zh') to the base's keys in `names`.
const NAME_KEYS = { zh: ['zh-Hans', 'zh-Hant'] };

// a name, description or label in the customer's language; the plain `name` when there is none
export function localName(thing, lang, plural = 'names', plain = 'name') {
    const by = thing?.[plural] ?? {};
    for (const key of NAME_KEYS[lang] ?? [lang]) if (by[key]) return by[key];
    return thing?.[plain] ?? '';
}
export const localDescription = (thing, lang) => localName(thing, lang, 'descriptions', 'description');

// the menu as the base sends it, in the shape the screens use: categories (each with a route
// path) and, on every item, the name of its category for the drawn cup and its Nutri-Grade
export function readMenu(menu) {
    const categories = (menu?.categories ?? []).map((category) => ({
        id: category.id,
        path: `c${category.id}`,
        name: category.name,
        names: category.names ?? {},
        items: category.items.map((item) => ({ ...item, category: category.name, nutri: nutriOf(item.info) })),
    })).filter((category) => category.items.length > 0);
    return { categories, items: categories.flatMap((category) => category.items) };
}

// Nutri-Grade comes from the item's info. HPB makes the mark compulsory next to C and D drinks;
// A and B stay off to keep the menu calm.
function nutriOf(info) {
    const grade = info?.nutri_grade;
    if (!grade) return null;
    return { grade, sugar_percent: info.sugar_percent ?? null, label_required: grade === 'C' || grade === 'D' };
}

// ---- choices: { groupCode: [optionCode, ...] }, drawn from whatever groups the item has

const available = (option) => !option.sold_out;

// what a group starts with: its default options, topped up to its minimum with the first ones left
export function defaultPicks(group) {
    const picks = group.options.filter((o) => o.default && available(o)).map((o) => o.code);
    for (const option of group.options) {
        if (picks.length >= group.min) break;
        if (available(option) && !picks.includes(option.code)) picks.push(option.code);
    }
    return picks.slice(0, group.max || picks.length);
}

export const defaultChoices = (item) => Object.fromEntries(item.groups.map((g) => [g.code, defaultPicks(g)]));

// tapping an option: a single-choice group swaps it, a multi-choice group adds or removes it
export function togglePick(group, picks, code) {
    if (picks.includes(code)) return picks.length > group.min ? picks.filter((c) => c !== code) : picks;
    if (group.max === 1) return [code];
    return picks.length < group.max ? [...picks, code] : picks;
}

// the choices as the base takes them, with every group the item has (the base fills in a group left
// out with its defaults, but an explicit answer keeps what the customer saw)
export const optionsFor = (item, choices) => Object.fromEntries(
    item.groups.map((g) => [g.code, choices[g.code] ?? defaultPicks(g)]));

const picked = (item, choices) => item.groups.flatMap((g) => g.options.filter((o) => (choices[g.code] ?? []).includes(o.code)));

// the price of one cup: the item's price plus what its chosen options add
export const unitPrice = (item, choices) => item.price + picked(item, choices).reduce((sum, o) => sum + o.price, 0);

// the chosen options in words, for the cart: "Large · 50% · 100%"
export const choiceLabels = (item, choices, lang) => picked(item, choices).map((o) => localName(o, lang));

// ---- the cart: a line is one item with its choices and a quantity (`qty`, 1 when missing)

export const lineQty = (line) => line.qty ?? 1;
export const linePrice = (line) => unitPrice(line.drink, line.choices);
export const lineTotal = (line) => linePrice(line) * lineQty(line);
export const cartCount = (lines) => lines.reduce((sum, line) => sum + lineQty(line), 0);
export const cartTotal = (lines) => lines.reduce((sum, line) => sum + lineTotal(line), 0);

const choiceKey = (choices) => JSON.stringify(Object.keys(choices).sort().map((k) => [k, [...choices[k]].sort()]));

// two lines that would make the same cup, so adding one again just raises the quantity
export const sameDrink = (a, b) => a.drink.id === b.drink.id && choiceKey(a.choices) === choiceKey(b.choices);

// one entry per cart line, the way the base takes them
export const orderLines = (lines) => lines.map((line) => ({
    item: line.drink.id, qty: lineQty(line), options: optionsFor(line.drink, line.choices),
}));

// a short description of the cart, to tell whether the same order is being sent again
export const cartSignature = (lines) => JSON.stringify(orderLines(lines));

// the cart after a new menu has loaded: drop what the menu no longer has, refresh prices and groups,
// and fall back to defaults for a group whose chosen option has gone
export function refreshCart(lines, items) {
    const byId = new Map(items.map((item) => [item.id, item]));
    return lines.flatMap((line) => {
        const drink = byId.get(line.drink.id);
        if (!drink) return [];
        const choices = Object.fromEntries(drink.groups.map((g) => {
            const had = (line.choices[g.code] ?? []).filter((c) => g.options.some((o) => o.code === c));
            return [g.code, had.length >= g.min ? had : defaultPicks(g)];
        }));
        return [{ ...line, drink, choices }];
    });
}
