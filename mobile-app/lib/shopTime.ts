// A shop's days and hours are in the shop's own time zone, wherever the customer's phone is.
// The slot rules mirror the base: pickup_at is later than now, at most 7 days ahead, while the shop is open.
import type { LangCode, ShopInfo } from './menu';

const STEP_MS = 15 * 60 * 1000;
const DAY_MS = 24 * 60 * 60 * 1000;
export const MAX_DAYS_AHEAD = 7;
const DAYS = ['sun', 'mon', 'tue', 'wed', 'thu', 'fri', 'sat'];

const locale = (lang: LangCode) => (lang === 'zh' ? 'zh-CN' : 'en-SG');

function parts(ts: number, timeZone: string) {
  const f = new Intl.DateTimeFormat('en-US', {
    timeZone, hourCycle: 'h23', weekday: 'short', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit',
  });
  const p: Record<string, string> = {};
  for (const x of f.formatToParts(new Date(ts))) p[x.type] = x.value;
  return {
    day: `${p.year}-${p.month}-${p.day}`,
    dow: DAYS.indexOf(p.weekday.toLowerCase().slice(0, 3)),
    minutes: Number(p.hour) * 60 + Number(p.minute),
  };
}

const toMinutes = (hhmm: string) => {
  const [h, m] = hhmm.split(':').map(Number);
  return h * 60 + m;
};

// true when the shop's hours cover this moment (no hours listed means always open), as the base judges it
export function inHours(shop: ShopInfo, ts: number) {
  if (!shop.hours || Object.keys(shop.hours).length === 0) return true;
  const here = parts(ts, shop.timezone);
  const yesterday = parts(ts - DAY_MS, shop.timezone);
  for (const [start, end] of shop.hours[DAYS[here.dow]] ?? []) {
    const s = toMinutes(start);
    const e = toMinutes(end);
    if (s < e ? here.minutes >= s && here.minutes < e : here.minutes >= s) return true;
  }
  for (const [start, end] of shop.hours[DAYS[yesterday.dow]] ?? []) {
    if (toMinutes(end) <= toMinutes(start) && here.minutes < toMinutes(end)) return true;
  }
  return false;
}

// Whether orders can be taken at all, and whether only for later: a shop closed for its hours
// still takes orders for when it opens; paused or offline ones take none.
export function orderingMode(shop: ShopInfo): 'now' | 'later' | 'none' {
  if (shop.open) return 'now';
  return shop.closed_code === 'closed' ? 'later' : 'none';
}

export type Slot = { ts: number; iso: string; day: string };

// Every pickup time the customer may choose, 15 minutes apart: not before make_minutes from now,
// not after 7 days, and only while the shop is open.
export function pickupSlots(shop: ShopInfo, now = Date.now()): Slot[] {
  if (orderingMode(shop) === 'none') return [];
  const first = Math.ceil((now + shop.make_minutes * 60000 + 1000) / STEP_MS) * STEP_MS;
  const last = now + MAX_DAYS_AHEAD * DAY_MS - 60000;
  const out: Slot[] = [];
  for (let ts = first; ts <= last; ts += STEP_MS) {
    if (!inHours(shop, ts)) continue;
    out.push({ ts, iso: new Date(ts).toISOString(), day: parts(ts, shop.timezone).day });
  }
  return out;
}

export function groupByDay(slots: Slot[]) {
  const days: { day: string; slots: Slot[] }[] = [];
  for (const s of slots) {
    const last = days[days.length - 1];
    if (last && last.day === s.day) last.slots.push(s);
    else days.push({ day: s.day, slots: [s] });
  }
  return days;
}

const deviceZone = () => Intl.DateTimeFormat().resolvedOptions().timeZone;

// "5:30 pm" in the shop's zone; the zone's name is added only when the phone is somewhere else
export function formatTime(ts: number | string, shop: Pick<ShopInfo, 'timezone'>, lang: LangCode, withZone = true) {
  return new Intl.DateTimeFormat(locale(lang), {
    timeZone: shop.timezone, hour: 'numeric', minute: '2-digit',
    ...(withZone && deviceZone() !== shop.timezone ? { timeZoneName: 'short' } : {}),
  }).format(new Date(ts));
}

// "Today", "Tomorrow", or "Tue 29 Dec", judged by the shop's calendar
export function formatDay(ts: number | string, shop: Pick<ShopInfo, 'timezone'>, lang: LangCode, now = Date.now()) {
  const text = dayText(ts, shop, lang, now);
  return text.charAt(0).toUpperCase() + text.slice(1);
}

function dayText(ts: number | string, shop: Pick<ShopInfo, 'timezone'>, lang: LangCode, now: number) {
  const at = typeof ts === 'string' ? Date.parse(ts) : ts;
  const day = parts(at, shop.timezone).day;
  const rel = new Intl.RelativeTimeFormat(locale(lang), { numeric: 'auto' });
  if (day === parts(now, shop.timezone).day) return rel.format(0, 'day');
  if (day === parts(now + DAY_MS, shop.timezone).day) return rel.format(1, 'day');
  return new Intl.DateTimeFormat(locale(lang), { timeZone: shop.timezone, weekday: 'short', day: 'numeric', month: 'short' }).format(new Date(at));
}

// "5:30 pm", with the day added when it isn't today: "5:30 pm Tue 29 Dec"
export function formatSoon(ts: number | string, shop: Pick<ShopInfo, 'timezone'>, lang: LangCode, now = Date.now()) {
  const at = typeof ts === 'string' ? Date.parse(ts) : ts;
  const time = formatTime(at, shop, lang);
  return parts(at, shop.timezone).day === parts(now, shop.timezone).day ? time : `${time} ${formatDay(at, shop, lang, now)}`;
}

// "Today 5:30 pm"
export function formatWhen(ts: number | string, shop: Pick<ShopInfo, 'timezone'>, lang: LangCode) {
  const at = typeof ts === 'string' ? Date.parse(ts) : ts;
  return `${formatDay(at, shop, lang)} ${formatTime(at, shop, lang)}`;
}
