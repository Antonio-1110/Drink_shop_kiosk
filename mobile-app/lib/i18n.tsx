// Screen text in English and Chinese, like the kiosk (kiosk-app/src/i18n.js). The app starts in the
// phone's language when that's Chinese, and remembers the customer's own pick.
// Names of drinks, categories and choices come from the menu in the same language (see pick() in lib/menu.ts).
// What the base says about a closed shop or a refused order is shown in our own words by its code.
//
// t('key', { name: 'x' }) fills {name}; a `count` var picks 'key_one' when count is 1.
import AsyncStorage from '@react-native-async-storage/async-storage';
import { getLocales } from 'expo-localization';
import { createContext, ReactNode, useCallback, useContext, useEffect, useMemo, useState } from 'react';

export type Lang = 'en' | 'zh';
export const LANGUAGES: { code: Lang; label: string }[] = [
  { code: 'en', label: 'English' },
  { code: 'zh', label: '中文' },
];

const en = {
  'tab.menu': 'Menu',
  'tab.order': 'Order',
  'title.order': 'Your order',
  'title.shops': 'Choose a shop',
  'title.orderPage': 'Your order',

  'menu.all': 'All',
  'menu.pickUpAt': 'Collect from',
  'menu.change': 'Change',
  'menu.empty': 'Nothing here right now. Try another section.',
  'menu.loading': 'Loading the menu…',
  'menu.offline': "Can't reach the shop right now.",
  'menu.retry': 'Try again',
  'menu.language': 'Language',
  'menu.myOrders': 'Your orders',
  'menu.order': 'Order #{number} · {shop}',
  'menu.activeHint': 'Tap for your pickup code',
  'menu.soldOut': 'Sold out',

  'shops.title': 'Where will you collect?',
  'shops.subtitle': 'Pick the shop you want to order from. The menu can differ from shop to shop.',
  'shops.none': 'No shops to show right now.',
  'shops.error': "Couldn't load the shops.",
  'shops.open': 'Open',
  'shops.closed': 'Closed',
  'shops.opensAt': 'Opens {when}.',
  'shops.laterOnly': 'You can still order for later.',
  'shops.current': 'Your shop',

  'closed.closed': 'Closed right now.',
  'closed.paused': 'Not taking orders right now.',
  'closed.machine_offline': 'Closed right now.',
  'closed.maintenance': 'Closed for maintenance right now.',
  'closed.machine_not_ready': 'The machine needs a quick refill or check before it can make drinks.',
  'closed.other': 'Not taking orders right now.',
  'closed.banner': '{shop}: {reason}',
  'closed.bannerNone': 'Please try again later, or choose another shop.',
  'closed.bannerLater': 'Opens {when}. You can order now and pick a time after that.',

  'notice.removed': 'Not available at {shop} right now, so we took these out of your order: {names}.',
  'notice.adjusted': 'A choice changed at {shop}, so we reset it to the usual for: {names}. Please check your order.',
  'notice.dismiss': 'OK',

  'item.add': 'Add to order',
  'item.save': 'Save changes',
  'item.close': 'Close',
  'item.from': '{name}, from {price}',
  'item.chooseOne': 'Choose 1',
  'item.chooseUpTo': 'Choose up to {max}',
  'item.chooseBetween': 'Choose {min} to {max}',
  'item.optional': 'Optional',
  'item.soldOutOption': 'Sold out',
  'nutri.sugar': '{percent}% sugar',

  'bar.review': 'Review order',
  'bar.label': 'Review order, {drinks}, {total}',

  'cart.emptyTitle': 'Your order is empty',
  'cart.emptyText': 'Pick a drink from the menu to get started.',
  'cart.browse': 'Browse the menu',
  'cart.pickUpAt': 'Collect from {shop}',
  'cart.edit': 'Edit',
  'cart.editLabel': 'Edit {name}',
  'cart.remove': 'Remove {name}',
  'cart.less': 'One less {name}',
  'cart.more': 'One more {name}',
  'cart.drinks_one': '{count} drink',
  'cart.drinks': '{count} drinks',
  'cart.placing': 'Placing order…',
  'cart.place': 'Place order',
  'cart.placeLater': 'Order for later',
  'cart.loading': 'Checking your order…',
  'cart.busy': 'Lots of orders are coming in from your connection. Please wait a minute, then try again.',
  'cart.offline': "Can't reach the shop right now. Check your connection and try again.",
  'cart.noShop': 'Choose a shop first.',
  'cart.payNext': 'Next you pay, then collect with your PIN or QR code.',
  'cart.payLater': 'You pay when you collect.',

  'err.unavailable': 'Sorry, {message}',
  'err.bad_pickup_time': 'That pickup time is no longer possible. Please pick another time.',
  'err.closed_at_pickup': 'The shop is closed at that time. Please pick another time.',
  'err.other': 'Sorry, the shop could not take this order. {message}',

  'pickup.title': 'Pickup time',
  'pickup.asap': 'As soon as possible',
  'pickup.asapHint': 'About {minutes} minutes after you pay',
  'pickup.later': 'Choose a time',
  'pickup.laterHint': 'Today or within the next 7 days',
  'pickup.fresh': "We start your drink about {minutes} minutes before, so it is fresh when you arrive.",
  'pickup.chosen': 'Collect {when}',
  'pickup.none': 'No pickup times are open in the next 7 days.',
  'pickup.zone': 'Times are in the shop’s time zone.',
  'pickup.asapUnavailable': 'The shop is closed now. Choose a time when it is open.',

  'order.number': 'Order number',
  'order.collectAt': 'Collect from {shop}',
  'order.when': 'Pickup: {when}',
  'order.whenAsap': 'Pickup: as soon as possible',
  'order.notFound': "This order isn't saved on this phone, so we can't show it. Orders are kept for 3 days on the phone that placed them.",
  'order.loading': 'Loading your order…',
  'order.offline': "Can't reach the shop right now. We'll keep trying.",
  'order.newOrder': 'Start a new order',
  'order.items': 'Your drinks',

  'step.paid': 'Paid',
  'step.making': 'Being made',
  'step.ready': 'Ready',
  'step.collected': 'Collected',
  'say.placed': 'Waiting for your payment.',
  'say.queued': 'Paid. Your drink is in the queue.',
  'say.queuedLater': 'Paid. We will start your drink at {time}, so it is fresh when you arrive.',
  'say.making': 'Your drink is being made.',
  'say.ready': 'Ready! Collect it with the PIN or QR code below.',
  'say.collected': 'Collected. Enjoy your drink!',
  'say.failed': "Sorry, we couldn't make your drink. The shop has been told. If it can't be made, your payment goes back to you automatically.",
  'say.cancelledPaid': 'This order was cancelled. Your payment goes back to you automatically.',
  'say.cancelledFree': "This order was cancelled and you haven't been charged.",

  'pay.title': 'Pay for your order',
  'pay.method': 'How do you want to pay?',
  'pay.method.sandbox': 'Test bank',
  'pay.method.counter': 'Pay at the counter',
  'pay.method.stripe_paynow': 'PayNow',
  'pay.method.stripe_grabpay': 'GrabPay',
  'pay.testMode': 'Test mode: no real money will be charged',
  'pay.open': 'Open the bank page',
  'pay.openTest': 'Open the test bank',
  'pay.openHint': 'It opens in a new tab. Pay there, then come back to this page. It updates by itself.',
  'pay.openGrab': 'Pay with GrabPay',
  'pay.scan': 'Scan to pay',
  'pay.scanHint': 'Open your banking app, choose Scan & Pay and scan this code. On this phone, take a screenshot and pick it from your gallery.',
  'pay.ref': 'Reference: {ref}',
  'pay.payBy': 'Pay by {time} or the order is cancelled.',
  'pay.starting': 'Getting your payment ready…',
  'pay.error': "The payment didn't start.",
  'pay.expired': 'Time to pay has run out, so this order was cancelled. Nothing was charged. Please place a new order.',
  'pay.cancel': 'Cancel order',
  'pay.cancelling': 'Cancelling…',
  'pay.counterNote': 'Pay at the counter when you collect.',
  'pay.later': 'Nothing to pay now: you pay when you collect.',
  'pay.retry': 'Try again',

  'collect.title': 'Collect your drink',
  'collect.codeLater': 'Your PIN and QR code work once the payment comes through.',
  'collect.qr': 'QR code',
  'collect.pin': 'PIN',
  'collect.qrAlt': 'Pickup QR code',
  'collect.qrHint': 'Hold this up to the scanner at the shop.',
  'collect.pinLabel': 'Pickup PIN {digits}',
  'collect.pinHint': 'Key this PIN in at the shop.',
  'collect.missing': "This phone doesn't have the pickup code for this order.",
};

type Key = keyof typeof en;

const zh: Partial<Record<Key, string>> = {
  'tab.menu': '菜单',
  'tab.order': '订单',
  'title.order': '我的订单',
  'title.shops': '选择门店',
  'title.orderPage': '我的订单',

  'menu.all': '全部',
  'menu.pickUpAt': '取餐门店',
  'menu.change': '更换',
  'menu.empty': '这里暂时没有饮品，看看其他分类吧。',
  'menu.loading': '正在加载菜单…',
  'menu.offline': '暂时无法连接到店铺。',
  'menu.retry': '重试',
  'menu.language': '语言',
  'menu.myOrders': '我的订单',
  'menu.order': '订单 #{number} · {shop}',
  'menu.activeHint': '点这里查看取餐码',
  'menu.soldOut': '已售罄',

  'shops.title': '您要在哪家店取餐？',
  'shops.subtitle': '选择要下单的门店。不同门店的菜单可能不一样。',
  'shops.none': '暂时没有门店可显示。',
  'shops.error': '门店列表没有加载出来。',
  'shops.open': '营业中',
  'shops.closed': '已打烊',
  'shops.opensAt': '{when} 开门。',
  'shops.laterOnly': '您仍可预订稍后取餐。',
  'shops.current': '当前门店',

  'closed.closed': '目前已打烊。',
  'closed.paused': '暂时不接受订单。',
  'closed.machine_offline': '目前暂停营业。',
  'closed.maintenance': '正在维护，暂停营业。',
  'closed.machine_not_ready': '机器需要补充原料或检查后才能制作饮品。',
  'closed.other': '暂时不接受订单。',
  'closed.banner': '{shop}：{reason}',
  'closed.bannerNone': '请稍后再试，或选择其他门店。',
  'closed.bannerLater': '{when} 开门。您现在可以下单，并选择之后的取餐时间。',

  'notice.removed': '{shop} 目前没有以下饮品，已从订单中删除：{names}。',
  'notice.adjusted': '{shop} 的部分选项有变化，已恢复为常规选项：{names}。请检查订单。',
  'notice.dismiss': '知道了',

  'item.add': '加入订单',
  'item.save': '保存修改',
  'item.close': '关闭',
  'item.from': '{name}，{price} 起',
  'item.chooseOne': '请选 1 项',
  'item.chooseUpTo': '最多选 {max} 项',
  'item.chooseBetween': '请选 {min} 到 {max} 项',
  'item.optional': '可不选',
  'item.soldOutOption': '售罄',
  'nutri.sugar': '含糖 {percent}%',

  'bar.review': '查看订单',
  'bar.label': '查看订单，{drinks}，{total}',

  'cart.emptyTitle': '您的订单是空的',
  'cart.emptyText': '从菜单里选一杯饮品开始吧。',
  'cart.browse': '浏览菜单',
  'cart.pickUpAt': '取餐门店：{shop}',
  'cart.edit': '修改',
  'cart.editLabel': '修改 {name}',
  'cart.remove': '删除 {name}',
  'cart.less': '{name} 减一杯',
  'cart.more': '{name} 加一杯',
  'cart.drinks': '{count} 杯饮品',
  'cart.placing': '正在下单…',
  'cart.place': '下单',
  'cart.placeLater': '预订稍后取餐',
  'cart.loading': '正在检查您的订单…',
  'cart.busy': '您的网络目前下单较多，请稍等一分钟再试。',
  'cart.offline': '暂时无法连接到店铺。请检查网络后重试。',
  'cart.noShop': '请先选择门店。',
  'cart.payNext': '下单后先付款，再用取餐码或二维码取餐。',
  'cart.payLater': '取餐时付款。',

  'err.unavailable': '抱歉，{message}',
  'err.bad_pickup_time': '这个取餐时间已不可选，请换一个时间。',
  'err.closed_at_pickup': '那个时间门店不营业，请换一个时间。',
  'err.other': '抱歉，门店无法接受这张订单。{message}',

  'pickup.title': '取餐时间',
  'pickup.asap': '尽快',
  'pickup.asapHint': '付款后约 {minutes} 分钟',
  'pickup.later': '选择时间',
  'pickup.laterHint': '今天或未来 7 天内',
  'pickup.fresh': '我们会在约 {minutes} 分钟前开始制作，让您到店时饮品刚刚做好。',
  'pickup.chosen': '取餐时间：{when}',
  'pickup.none': '未来 7 天内没有可选的取餐时间。',
  'pickup.zone': '时间为门店所在地时间。',
  'pickup.asapUnavailable': '门店现在不营业，请选择营业时间内的时间。',

  'order.number': '订单号',
  'order.collectAt': '取餐门店：{shop}',
  'order.when': '取餐时间：{when}',
  'order.whenAsap': '取餐时间：尽快',
  'order.notFound': '这部手机上没有保存这张订单，无法显示。订单只在下单的手机上保存 3 天。',
  'order.loading': '正在加载订单…',
  'order.offline': '暂时无法连接到店铺，我们会继续尝试。',
  'order.newOrder': '开始新订单',
  'order.items': '您的饮品',

  'step.paid': '已付款',
  'step.making': '制作中',
  'step.ready': '可取餐',
  'step.collected': '已取餐',
  'say.placed': '等待付款。',
  'say.queued': '已付款，您的饮品正在排队。',
  'say.queuedLater': '已付款。我们会在 {time} 开始制作，让您到店时饮品刚刚做好。',
  'say.making': '正在为您制作饮品。',
  'say.ready': '做好了！请用下方的取餐码或二维码取餐。',
  'say.collected': '已取餐，请慢用！',
  'say.failed': '抱歉，我们无法制作您的饮品，已通知门店。如果最终无法制作，款项会自动退回给您。',
  'say.cancelledPaid': '此订单已取消，款项会自动退回给您。',
  'say.cancelledFree': '此订单已取消，没有扣任何费用。',

  'pay.title': '为订单付款',
  'pay.method': '选择付款方式',
  'pay.method.sandbox': '测试银行',
  'pay.method.counter': '到店付款',
  'pay.method.stripe_paynow': 'PayNow',
  'pay.method.stripe_grabpay': 'GrabPay',
  'pay.testMode': '测试模式：不会真实扣款',
  'pay.open': '打开银行页面',
  'pay.openTest': '打开测试银行',
  'pay.openHint': '会在新标签页打开。付款后回到这里，页面会自动更新。',
  'pay.openGrab': '用 GrabPay 付款',
  'pay.scan': '扫码付款',
  'pay.scanHint': '打开银行 App，选择“扫码付款”并扫描这个二维码。用这部手机的话，先截图，再从相册选这张截图。',
  'pay.ref': '参考号：{ref}',
  'pay.payBy': '请在 {time} 前付款，否则订单会被取消。',
  'pay.starting': '正在准备付款…',
  'pay.error': '付款没有开始。',
  'pay.expired': '付款时间已过，订单已取消，没有扣款。请重新下单。',
  'pay.cancel': '取消订单',
  'pay.cancelling': '正在取消…',
  'pay.counterNote': '取餐时到柜台付款。',
  'pay.later': '现在不用付款：取餐时再付。',
  'pay.retry': '重试',

  'collect.title': '取餐',
  'collect.codeLater': '付款成功后，取餐码和二维码才能使用。',
  'collect.qr': '二维码',
  'collect.pin': '取餐码',
  'collect.qrAlt': '取餐二维码',
  'collect.qrHint': '把二维码对准门店的扫码器。',
  'collect.pinLabel': '取餐码 {digits}',
  'collect.pinHint': '在门店输入这个取餐码。',
  'collect.missing': '这部手机上没有这张订单的取餐码。',
};

const STRINGS: Record<Lang, Partial<Record<string, string>>> = { en, zh };

export type Translate = (key: Key | `closed.${string}` | `err.${string}` | `pay.method.${string}`, vars?: Record<string, string | number>) => string;

export function translate(lang: Lang, key: string, vars: Record<string, string | number> = {}) {
  // Chinese has no singular form, so only a table that has the key itself is asked for 'key_one'
  const own = STRINGS[lang][key] !== undefined ? STRINGS[lang] : STRINGS.en;
  const text = (vars.count === 1 ? own[`${key}_one`] : undefined) ?? own[key] ?? key;
  return text.replace(/\{(\w+)\}/g, (whole, name) => (name in vars ? String(vars[name]) : whole));
}

const STORAGE_KEY = 'drink-shop/lang';

function phoneLanguage(): Lang {
  try {
    return getLocales()[0]?.languageCode === 'zh' ? 'zh' : 'en';
  } catch {
    return 'en';
  }
}

const LanguageContext = createContext<{ lang: Lang; setLang: (lang: Lang) => void }>({ lang: 'en', setLang: () => {} });

export function LanguageProvider({ children }: { children: ReactNode }) {
  const [lang, setLangState] = useState<Lang>(phoneLanguage);

  useEffect(() => {
    AsyncStorage.getItem(STORAGE_KEY)
      .then((saved) => { if (saved === 'en' || saved === 'zh') setLangState(saved); })
      .catch(() => {});
  }, []);

  const value = useMemo(() => ({
    lang,
    setLang: (next: Lang) => {
      setLangState(next);
      AsyncStorage.setItem(STORAGE_KEY, next).catch(() => {});
    },
  }), [lang]);

  return <LanguageContext.Provider value={value}>{children}</LanguageContext.Provider>;
}

export const useLanguage = () => useContext(LanguageContext);

export function useT(): Translate {
  const { lang } = useContext(LanguageContext);
  return useCallback<Translate>((key, vars) => translate(lang, key, vars), [lang]);
}
