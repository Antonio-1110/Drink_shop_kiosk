import { cartSignature, orderLines } from './menu';

// Calls the shared base. In dev, Vite proxies /api to it (see vite.config.js); paths are /api/v1/...
const API_BASE = import.meta.env.VITE_API_BASE ?? '/api';
const V1 = `${API_BASE}/v1`;
export const BUSINESS = import.meta.env.VITE_BUSINESS ?? 'demo-kiosk';
export const SHOP_SLUG = import.meta.env.VITE_SHOP ?? 'tampines';
// where a customer's phone reaches the base, for the test bank's page; the dev proxy is only
// reachable from this computer
const PUBLIC_BACKEND = import.meta.env.VITE_PUBLIC_BACKEND;

async function request(path, options = {}) {
    let res;
    try {
        res = await fetch(`${V1}/${path}`, options);
    } catch {
        // no network, or the base is down: no answer at all
        const error = new Error('offline');
        error.offline = true;
        error.data = {};
        throw error;
    }
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
        const error = new Error(data.message ?? data.detail ?? 'Request failed');
        error.data = data;
        error.code = data.error;
        error.status = res.status;
        throw error;
    }
    return data;
}

const json = (body, headers) => ({
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...headers },
    body: JSON.stringify(body ?? {}),
});

// ---- the shop: found once by its slug, then its id is kept

let shopId = null;

// the shop with whether it is open now; asked again whenever the screen wants fresh news
export async function fetchShop() {
    const shops = await request(`shops?business=${encodeURIComponent(BUSINESS)}`);
    const shop = shops.find((s) => s.slug === SHOP_SLUG);
    if (!shop) {
        const error = new Error(`No shop "${SHOP_SLUG}" at ${BUSINESS}`);
        error.data = {};
        throw error;
    }
    shopId = shop.id;
    return shop;
}

// the id is looked up when first needed; a failed lookup is simply tried again next time
export const getShopId = async () => shopId ?? (await fetchShop()).id;

export async function fetchMenu() {
    const shop = await fetchShop();
    return { shop, menu: await request(`shops/${shop.id}/menu`) };
}

// ---- orders

const withToken = (orderToken) => ({ headers: { 'X-Order-Token': orderToken } });

// One random key per cart, kept while the same cart is sent again (a retry after a bad connection
// gives the same order, never a second one). A changed cart gets a new key; a placed order drops it.
let sent = null;
const randomKey = () => `kiosk-${crypto.randomUUID()}`;

export async function placeOrder(cartLines) {
    const signature = cartSignature(cartLines);
    if (sent?.signature !== signature) sent = { signature, key: randomKey() };
    const id = await getShopId();
    const order = await request(`shops/${id}/orders`, json({
        lines: orderLines(cartLines), channel: 'kiosk', idempotency_key: sent.key,
    }));
    sent = null;
    return order;
}

export const fetchOrder = (orderId, orderToken) => request(`orders/${orderId}`, withToken(orderToken));

export const cancelOrder = (orderId, orderToken) => request(`orders/${orderId}/cancel`, json({}, withToken(orderToken).headers));

// starts (or reuses) the payment with one of the shop's methods; the answer says what to show
export const startPayment = (orderId, orderToken, method) =>
    request(`orders/${orderId}/payments`, json({ method }, withToken(orderToken).headers));

// the full address of the test bank's page, which a phone must be able to open
export const payUrl = (payPath) => {
    if (PUBLIC_BACKEND) return `${PUBLIC_BACKEND.replace(/\/$/, '')}${payPath}`;
    return `${window.location.origin}${API_BASE}${payPath}`;
};

// ---- pickup

// code is the 6-digit pickup PIN the customer typed, or the text their pickup QR code holds
export async function collectOrder(code) {
    const id = await getShopId();
    return request(`shops/${id}/pickup`, json({ code }));
}

// whether the locker door the pickup code asked for has opened yet: pending, opened or failed
export const fetchUnlock = (unlockId) => request(`pickup/unlocks/${unlockId}`);
