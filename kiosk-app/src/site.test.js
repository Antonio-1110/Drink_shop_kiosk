// The kiosk's own pieces of the shared takeout site (site/demo-kiosk/site.js) are a plain script, not a module, so
// this runs it with stand-ins for the site's own helpers. base-test/ checks it on the real site.
import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';
import { drinkLook } from './drinkLook';
import { GRADE_COLORS } from './nutrigrade';

const read = (name) => readFileSync(new URL(`../../site/demo-kiosk/${name}`, import.meta.url), 'utf8');
const source = read('site.js');
let site;
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
new Function('I18N', 'UI', 'QR', 'ORD', source)(
    { t: (key, v = {}) => site.words.en[key].replace(/\{(\w+)\}/g, (_, k) => v[k]) },
    { esc }, { dataUrl: (text) => `data:${text}` }, { addon: (parts) => { site = parts; } });
const order = (status) => ({ order: { status }, pin: '123456', qr: 'QR-TEXT' });

describe('the kiosk pieces of the takeout site', () => {
    it.each([['Mango Smoothie', 'Smoothie'], ['Passion Fruit Green Tea', 'Fruit Tea'], ['Lemon Black Tea', 'Fruit Tea'],
        ['Brown Sugar Pearl Milk', 'Milk Tea'], ['Matcha', 'Others'], ['Iced Latte', 'Coffee'], ['Classic Milk Tea', 'Milk Tea'],
        ['Oolong Tea', 'Others'], ['Jasmine', 'Others'], ['House Special', 'Milk Tea'], ['House Special', 'Fruit Tea'],
        ['House Special', 'Smoothie'], ['House Special', 'Coffee'], ['House Special', 'Others']])('draws %s (%s) like the kiosk screen', (name, category) => {
        const look = drinkLook({ name, category }), svg = site.picture({ id: 'x', name }, category);
        for (const colour of [look.liquid, look.top, look.backdrop, look.base ?? look.liquid]) expect(svg).toContain(colour);
        expect(svg.includes('#3a2418')).toBe(!!look.pearls);
        expect(svg.includes('#4b2e14')).toBe(!!look.seeds);
        expect(svg.includes('#f6e48b')).toBe(!!look.slice);
    });

    it('marks C and D drinks, in the official colours, and nothing else', () => {
        for (const grade of ['C', 'D']) {
            expect(site.badge({ info: { nutri_grade: grade, sugar_percent: 11 } })).toMatch(new RegExp(`nutri-${grade}.*11% sugar`));
            expect(read('site.css')).toContain(`.nutri-${grade}{background:${GRADE_COLORS[grade]}}`);
        }
        for (const info of [{ nutri_grade: 'A' }, { nutri_grade: 'B' }, {}, undefined]) expect(site.badge({ info })).toBe('');
    });

    it('shows the pickup code from payment until the drink is collected', () => {
        for (const s of ['queued', 'making', 'ready']) expect(site.collect(order(s))).toMatch(/QR-TEXT[^]*123456/);
        for (const s of ['placed', 'failed', 'cancelled', 'collected']) expect(site.collect(order(s))).not.toMatch(/QR-TEXT|123456/);
    });

    it('has every word in every language, and sends nobody to staff', () => {
        const keys = Object.keys(site.words.en).sort();
        for (const lang of ['zh-Hant', 'zh-Hans']) expect(Object.keys(site.words[lang]).sort()).toEqual(keys);
        expect(JSON.stringify(site.words)).not.toMatch(/staff|店員|店员/);
    });

    it('fits the page policy: no inline styles or handlers, nothing from other sites', () => {
        expect(source).not.toMatch(/\sstyle\s*=|\son\w+\s*=\s*["']|https?:\/\/|eval\(/);
    });
});
