import AsyncStorage from '@react-native-async-storage/async-storage';
import { createContext, ReactNode, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react';

import { fetchMenu, fetchShops, Placed } from './api';
import { CartLine, checkCart, Choices, Item, MAX_LINES, MAX_QTY, Menu, newKey, sameLine, ShopInfo, toPlaceLines } from './menu';

// An order placed from this phone. The token, PIN and QR text come back only once, when the order is placed,
// so they are kept here: closing the tab must not lose them.
export type SavedOrder = {
  id: string;
  token: string;
  pin: string;
  qr: string;
  number: number;
  shop: ShopInfo;
  currency: string;
  total: number;
  pickupAt: string | null;
  placedAt: number;
  count: number;
  // set once the order screen saw it collected or cancelled, so it stops showing on the menu
  finished?: boolean;
};

// What changed when the cart was checked against a menu.
export type CartNotice = { shopName: string; removed: { name: string; names: Record<string, string> }[]; adjusted: { name: string; names: Record<string, string> }[] };

type CartState = {
  // false until what was saved on the phone has been read back, and the shops have loaded
  ready: boolean;
  shops: ShopInfo[] | null;
  shopsError: boolean;
  reloadShops: () => void;
  // the shop the customer will collect from; null until they pick one (never null once there is one shop)
  shop: ShopInfo | null;
  chooseShop: (id: string) => void;
  menu: Menu | null;
  menuError: boolean;
  reloadMenu: () => void;
  lines: CartLine[];
  addLine: (item: Item, choices: Choices) => void;
  setQty: (index: number, qty: number) => void;
  setChoices: (index: number, choices: Choices) => void;
  clearCart: () => void;
  notice: CartNotice | null;
  dismissNotice: () => void;
  // an ISO time, or null for as soon as possible
  pickup: string | null;
  setPickup: (iso: string | null) => void;
  // the idempotency key for the cart as it is now; the same one comes back until the cart changes
  keyForCart: () => string;
  orders: SavedOrder[];
  saveOrder: (placed: Placed, shop: ShopInfo, count: number) => void;
  finishOrder: (id: string) => void;
};

const STORAGE_KEY = 'drink-shop/state-v2';
const KEEP_ORDERS = 10;
const KEEP_MS = 3 * 24 * 60 * 60 * 1000;
const REFRESH_MS = 60000;

const CartContext = createContext<CartState | null>(null);

export function CartProvider({ children }: { children: ReactNode }) {
  const [loaded, setLoaded] = useState(false);
  const [shops, setShops] = useState<ShopInfo[] | null>(null);
  const [shopsError, setShopsError] = useState(false);
  const [shopId, setShopId] = useState<string | null>(null);
  const [menu, setMenu] = useState<Menu | null>(null);
  const [menuError, setMenuError] = useState(false);
  const [lines, setLines] = useState<CartLine[]>([]);
  const [notice, setNotice] = useState<CartNotice | null>(null);
  const [pickup, setPickupState] = useState<string | null>(null);
  const [draft, setDraft] = useState<{ key: string; sig: string } | null>(null);
  const [orders, setOrders] = useState<SavedOrder[]>([]);
  const [shopTry, setShopTry] = useState(0);
  const [menuTry, setMenuTry] = useState(0);
  const draftRef = useRef(draft);
  draftRef.current = draft;

  // read back the shop, the unfinished cart and recent orders
  useEffect(() => {
    AsyncStorage.getItem(STORAGE_KEY)
      .then((raw) => {
        if (!raw) return;
        const saved = JSON.parse(raw);
        if (typeof saved.shopId === 'string') setShopId(saved.shopId);
        if (Array.isArray(saved.lines)) setLines(saved.lines);
        if (typeof saved.pickup === 'string') setPickupState(saved.pickup);
        if (saved.draft?.key) setDraft(saved.draft);
        if (Array.isArray(saved.orders)) setOrders(saved.orders.filter((o: SavedOrder) => Date.now() - o.placedAt < KEEP_MS));
      })
      .catch(() => {}) // nothing saved, or storage unavailable: start fresh
      .finally(() => setLoaded(true));
  }, []);

  useEffect(() => {
    if (!loaded) return;
    AsyncStorage.setItem(STORAGE_KEY, JSON.stringify({ shopId, lines, pickup, draft, orders })).catch(() => {});
  }, [loaded, shopId, lines, pickup, draft, orders]);

  // the shops, kept fresh so open and closed stay true
  useEffect(() => {
    let stopped = false;
    const load = () => fetchShops()
      .then((list) => { if (!stopped) { setShops(list); setShopsError(false); } })
      .catch(() => { if (!stopped) setShopsError(true); });
    load();
    const timer = setInterval(load, REFRESH_MS);
    return () => { stopped = true; clearInterval(timer); };
  }, [shopTry]);

  // with one shop there is nothing to choose
  const shop = useMemo(() => {
    if (!shops) return null;
    if (shops.length === 1) return shops[0];
    return shops.find((s) => s.id === shopId) ?? null;
  }, [shops, shopId]);
  const currentShopId = shop?.id ?? null;

  // the menu of the chosen shop; the cart is checked against it each time it arrives
  useEffect(() => {
    setMenuError(false);
    if (!currentShopId) { setMenu(null); return; }
    let stopped = false;
    const load = () => fetchMenu(currentShopId)
      .then((m) => { if (!stopped) { setMenu(m); setMenuError(false); } })
      .catch(() => { if (!stopped) setMenuError(true); });
    load();
    const timer = setInterval(load, REFRESH_MS);
    return () => { stopped = true; clearInterval(timer); };
  }, [currentShopId, menuTry]);

  const shopName = shop?.name ?? '';
  const linesRef = useRef(lines);
  linesRef.current = lines;
  useEffect(() => {
    const current = linesRef.current;
    if (!menu || !loaded || menu.shop !== currentShopId || current.length === 0) return;
    const { lines: next, removed, adjusted } = checkCart(menu, current);
    if (!removed.length && !adjusted.length) return;
    const pick = (l: CartLine) => ({ name: l.name, names: l.names });
    setLines(next);
    setNotice({ shopName, removed: removed.map(pick), adjusted: adjusted.map(pick) });
  }, [menu, loaded, currentShopId, shopName]);

  const reloadShops = useCallback(() => setShopTry((n) => n + 1), []);
  const reloadMenu = useCallback(() => setMenuTry((n) => n + 1), []);

  const value: CartState = {
    ready: loaded && (shops !== null || shopsError),
    shops,
    shopsError,
    reloadShops,
    shop,
    chooseShop: (id) => { setNotice(null); setShopId(id); },
    menu: menu && menu.shop === currentShopId ? menu : null,
    menuError,
    reloadMenu,
    lines,
    addLine: (item, choices) => {
      const line: CartLine = { itemId: item.id, name: item.name, names: item.names, qty: 1, options: choices };
      setLines((current) => {
        const at = current.findIndex((l) => sameLine(l, line));
        if (at === -1) return current.length >= MAX_LINES ? current : [...current, line];
        return current.map((l, i) => (i === at ? { ...l, qty: Math.min(MAX_QTY, l.qty + 1) } : l));
      });
    },
    setQty: (index, qty) => setLines((current) => (qty < 1
      ? current.filter((_, i) => i !== index)
      : current.map((l, i) => (i === index ? { ...l, qty: Math.min(MAX_QTY, qty) } : l)))),
    setChoices: (index, choices) => setLines((current) => {
      const edited = { ...current[index], options: choices };
      const twin = current.findIndex((l, i) => i !== index && sameLine(l, edited));
      if (twin === -1) return current.map((l, i) => (i === index ? edited : l));
      // now the same cup as another line: one line with both quantities
      return current.flatMap((l, i) => (i === twin ? [{ ...l, qty: Math.min(MAX_QTY, l.qty + edited.qty) }] : i === index ? [] : [l]));
    }),
    clearCart: () => { setLines([]); setPickupState(null); setDraft(null); },
    notice,
    dismissNotice: () => setNotice(null),
    pickup,
    setPickup: setPickupState,
    keyForCart: () => {
      const sig = JSON.stringify({ shop: currentShopId, lines: toPlaceLines(lines), pickup });
      if (draftRef.current?.sig === sig) return draftRef.current.key;
      const next = { key: newKey(), sig };
      draftRef.current = next;
      setDraft(next);
      return next.key;
    },
    orders,
    saveOrder: (placed, forShop, count) => setOrders((list) => [
      {
        id: placed.id, token: placed.token, pin: placed.pickup_pin, qr: placed.pickup_qr, number: placed.number, shop: forShop,
        currency: placed.currency, total: placed.total, pickupAt: placed.pickup_at, placedAt: Date.now(), count,
      },
      ...list.filter((o) => o.id !== placed.id),
    ].slice(0, KEEP_ORDERS)),
    finishOrder: (id) => setOrders((list) => (list.some((o) => o.id === id && !o.finished)
      ? list.map((o) => (o.id === id ? { ...o, finished: true } : o))
      : list)),
  };

  return <CartContext.Provider value={value}>{children}</CartContext.Provider>;
}

export function useCart() {
  const cart = useContext(CartContext);
  if (!cart) throw new Error('useCart must be used inside CartProvider');
  return cart;
}
