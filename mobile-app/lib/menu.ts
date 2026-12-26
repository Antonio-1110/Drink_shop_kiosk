// Types of what the base sends, and the menu and cart rules the phone applies to it.
// Money is a whole number x 100 (380 = 3.80), in the menu's currency.

export type Money = number;
export type Names = Record<string, string>;

export type ShopInfo = {
  id: string;
  slug: string;
  name: string;
  address: string;
  timezone: string;
  // {mon: [["09:00","18:00"]], ...}; empty means always open
  hours: Record<string, [string, string][]>;
  pay_when: 'first' | 'later';
  payment_methods: string[];
  make_minutes: number;
  open: boolean;
  closed_code: string;
  closed_message: string;
  next_open: string | null;
};

export type Option = { code: string; name: string; names: Names; default: boolean; price: Money; sold_out: boolean };
export type Group = { code: string; name: string; names: Names; min: number; max: number; options: Option[] };
export type Item = {
  id: string;
  code: string;
  name: string;
  names: Names;
  description: string;
  descriptions: Names;
  image_url: string;
  price: Money;
  sold_out: boolean;
  info: { nutri_grade?: string; sugar_percent?: number };
  groups: Group[];
};
export type Category = { id: number | null; name: string; names: Names; items: Item[] };
export type Menu = { shop: string; currency: string; categories: Category[] };

// what the phone keeps for each drink in the cart: the chosen option codes of every group
export type Choices = Record<string, string[]>;
export type CartLine = { itemId: string; name: string; names: Names; qty: number; options: Choices };

export const MAX_QTY = 50;
export const MAX_LINES = 50;

export type OrderStatus = 'placed' | 'queued' | 'making' | 'ready' | 'collected' | 'failed' | 'cancelled';

export type ServerOrder = {
  id: string;
  shop: string;
  number: number;
  status: OrderStatus;
  currency: string;
  total: Money;
  pickup_at: string | null;
  make_after: string | null;
  pay_by: string | null;
  created_at: string;
  lines: { id: number; item: string; name: string; names: Names; qty: number; unit_price: Money; options: { group: string; option: string; name: string; names: Names; price: Money }[] }[];
  history: { status: OrderStatus; at: string; reason: string }[];
};

// what starting a payment returns; which of these appear depends on the way of paying
export type PaymentStart = {
  payment: string;
  method: string;
  amount: Money;
  currency: string;
  expires_at: string;
  test_mode?: boolean;
  reference?: string;
  pay_path?: string;
  pay_url?: string;
  test_pay_url?: string;
  qr_text?: string;
  instructions?: string;
};

// ---------------------------------------------------------------- names

export type LangCode = 'en' | 'zh';

// the name in the customer's language: Chinese uses the menu's zh-Hans, then zh-Hant; else the plain name
export function pick(names: Names | undefined, name: string, lang: LangCode) {
  if (lang === 'zh') return names?.['zh-Hans'] || names?.['zh-Hant'] || name;
  return names?.en || name;
}

// ---------------------------------------------------------------- money

export function formatMoney(amount: Money, currency: string, lang: LangCode = 'en') {
  const value = amount / 100;
  try {
    return new Intl.NumberFormat(lang === 'zh' ? 'zh-CN' : 'en-SG', {
      style: 'currency', currency, currencyDisplay: 'narrowSymbol',
    }).format(value);
  } catch {
    return `${currency} ${value.toFixed(2)}`;
  }
}

// ---------------------------------------------------------------- choices and prices

export function defaultChoices(item: Item): Choices {
  const out: Choices = {};
  for (const g of item.groups) out[g.code] = g.options.filter((o) => o.default && !o.sold_out).map((o) => o.code);
  return out;
}

export const groupOk = (g: Group, picked: string[]) => picked.length >= g.min && picked.length <= g.max;

export function choicesOk(item: Item, choices: Choices) {
  return item.groups.every((g) => groupOk(g, choices[g.code] ?? []));
}

export function unitPrice(item: Item, choices: Choices): Money {
  let price = item.price;
  for (const g of item.groups) {
    for (const code of choices[g.code] ?? []) price += g.options.find((o) => o.code === code)?.price ?? 0;
  }
  return price;
}

// the price with every group at its default choice
export function fromPrice(item: Item): Money {
  return item.price + item.groups.reduce((sum, g) => sum + g.options.filter((o) => o.default).reduce((s, o) => s + o.price, 0), 0);
}

export const lineCount = (lines: CartLine[]) => lines.reduce((n, l) => n + l.qty, 0);

export function findItem(menu: Menu | null, id: string): Item | undefined {
  for (const c of menu?.categories ?? []) {
    const found = c.items.find((i) => i.id === id);
    if (found) return found;
  }
  return undefined;
}

export const lineTotal = (menu: Menu | null, line: CartLine) => {
  const item = findItem(menu, line.itemId);
  return item ? unitPrice(item, line.options) * line.qty : 0;
};

export const cartTotal = (menu: Menu | null, lines: CartLine[]) => lines.reduce((s, l) => s + lineTotal(menu, l), 0);

const same = (a: Choices, b: Choices) => {
  const keys = new Set([...Object.keys(a), ...Object.keys(b)]);
  return [...keys].every((k) => [...(a[k] ?? [])].sort().join('|') === [...(b[k] ?? [])].sort().join('|'));
};

// two lines that make the same cup, so adding one again just raises the quantity
export const sameLine = (a: CartLine, b: CartLine) => a.itemId === b.itemId && same(a.options, b.options);

export type Check = { lines: CartLine[]; removed: CartLine[]; adjusted: CartLine[] };

// Checks the cart against a menu (a different shop's, or a fresh one): what isn't sold is taken out,
// and a choice that is gone or sold out goes back to the item's default if that still works.
export function checkCart(menu: Menu, lines: CartLine[]): Check {
  const out: CartLine[] = [];
  const removed: CartLine[] = [];
  const adjusted: CartLine[] = [];
  for (const line of lines) {
    const item = findItem(menu, line.itemId);
    if (!item || item.sold_out) { removed.push(line); continue; }
    const options: Choices = {};
    let gone = false;
    let changed = false;
    for (const g of item.groups) {
      const usable = new Set(g.options.filter((o) => !o.sold_out).map((o) => o.code));
      let picked = (line.options[g.code] ?? []).filter((c) => usable.has(c));
      if (picked.length !== (line.options[g.code] ?? []).length || !groupOk(g, picked)) {
        picked = g.options.filter((o) => o.default && !o.sold_out).map((o) => o.code);
        changed = true;
      }
      if (!groupOk(g, picked)) gone = true;
      options[g.code] = picked;
    }
    if (Object.keys(line.options).some((k) => !item.groups.some((g) => g.code === k))) changed = true;
    if (gone) { removed.push(line); continue; }
    const next = { ...line, name: item.name, names: item.names, options };
    if (changed) adjusted.push(next);
    out.push(next);
  }
  // lines that now make the same cup become one
  const merged: CartLine[] = [];
  for (const l of out) {
    const at = merged.findIndex((m) => sameLine(m, l));
    if (at === -1) merged.push(l);
    else merged[at] = { ...merged[at], qty: Math.min(MAX_QTY, merged[at].qty + l.qty) };
  }
  return { lines: merged, removed, adjusted };
}

// text for one line: "Size: Regular · Sugar: 50%"
export function describeChoices(item: Item | undefined, choices: Choices, lang: LangCode) {
  if (!item) return '';
  return item.groups
    .map((g) => {
      const names = (choices[g.code] ?? [])
        .map((c) => g.options.find((o) => o.code === c))
        .filter((o): o is Option => Boolean(o))
        .map((o) => pick(o.names, o.name, lang));
      return names.length ? `${pick(g.names, g.name, lang)}: ${names.join(', ')}` : '';
    })
    .filter(Boolean)
    .join(' · ');
}

// what the base takes for POST orders
export const toPlaceLines = (lines: CartLine[]) => lines.map((l) => ({ item: l.itemId, qty: l.qty, options: l.options }));

// random, 16+ characters; the same key is kept while the cart is unchanged, so a retry can't order twice
export function newKey() {
  const bytes = new Uint8Array(18);
  if (typeof crypto !== 'undefined' && crypto.getRandomValues) crypto.getRandomValues(bytes);
  else for (let i = 0; i < bytes.length; i++) bytes[i] = Math.floor(Math.random() * 256);
  return `k${Array.from(bytes, (b) => b.toString(16).padStart(2, '0')).join('')}`;
}
