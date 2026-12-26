import { afterEach, describe, expect, it, vi } from 'vitest';
import { collectOrder, fetchShop, getShopId, placeOrder } from './api';

const reply = (body, status = 200) => Promise.resolve({ ok: status < 400, status, json: () => Promise.resolve(body) });
const shops = [{ id: 'shop-1', slug: 'tampines', payment_methods: ['sandbox'] }];
const drink = { id: 'tea', price: 300, groups: [{ code: 'size', min: 1, max: 1, options: [{ code: 'small', default: true, price: 0 }] }] };
const cart = (qty = 1) => [{ drink, choices: { size: ['small'] }, qty }];

afterEach(() => vi.unstubAllGlobals());

describe('talking to the base', () => {
    it('looks the shop up by slug and tries again after a failed lookup', async () => {
        const fetch = vi.fn()
            .mockRejectedValueOnce(new TypeError('down'))
            .mockImplementation(() => reply(shops));
        vi.stubGlobal('fetch', fetch);
        await expect(fetchShop()).rejects.toMatchObject({ offline: true });
        expect(await getShopId()).toBe('shop-1');
        expect(fetch.mock.calls.at(-1)[0]).toBe('/api/v1/shops?business=demo-kiosk');
        await getShopId();
        expect(fetch).toHaveBeenCalledTimes(2); // the id is kept
    });

    it('sends one entry per cart line with a key kept for retries of the same cart', async () => {
        const fetch = vi.fn((url, options) => (url.includes('/orders') ? reply({ id: 'o1' }, 201) : reply(shops, 200, options)));
        vi.stubGlobal('fetch', fetch);
        await fetchShop();
        const sent = () => JSON.parse(fetch.mock.calls.filter(([u]) => u.endsWith('/shops/shop-1/orders')).at(-1)[1].body);
        fetch.mockImplementationOnce(() => Promise.reject(new TypeError('down')));
        await expect(placeOrder(cart(2))).rejects.toMatchObject({ offline: true });
        const first = sent();
        expect(first.lines).toEqual([{ item: 'tea', qty: 2, options: { size: ['small'] } }]);
        expect(first.channel).toBe('kiosk');
        expect(first.idempotency_key.length).toBeGreaterThanOrEqual(16);
        await placeOrder(cart(2));
        expect(sent().idempotency_key).toBe(first.idempotency_key); // a retry of the same cart
        await placeOrder(cart(2));
        expect(sent().idempotency_key).not.toBe(first.idempotency_key); // a new order after one was placed
    });

    it('reads the base\'s error codes', async () => {
        vi.stubGlobal('fetch', vi.fn(() => reply({ error: 'not_ready', message: 'Not ready.' }, 409)));
        await expect(collectOrder('123456')).rejects.toMatchObject({ code: 'not_ready', status: 409, message: 'Not ready.' });
    });
});
