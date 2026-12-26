import * as ExpoLinking from 'expo-linking';
import { router, useLocalSearchParams } from 'expo-router';
import { useCallback, useEffect, useRef, useState } from 'react';
import { ActivityIndicator, Linking, Platform, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';

import CollectCode from '@/components/CollectCode';
import ErrorBanner from '@/components/ErrorBanner';
import QrCode from '@/components/QrCode';
import { colors, fonts } from '@/constants/theme';
import { ApiError, baseUrl, cancelOrder, fetchOrder, startPayment } from '@/lib/api';
import { useCart } from '@/lib/cart';
import { useLanguage, useT } from '@/lib/i18n';
import { formatMoney, OrderStatus, PaymentStart, pick, ServerOrder } from '@/lib/menu';
import { formatSoon, formatTime, formatWhen } from '@/lib/shopTime';

const POLL_MS = 3000;

// the bank page opens in a new tab on the web, so this page stays and shows the payment arriving
function openLink(url: string) {
  if (Platform.OS === 'web') window.open(url, '_blank', 'noopener');
  else Linking.openURL(url);
}
const STEPS: { key: string; label: 'step.paid' | 'step.making' | 'step.ready' | 'step.collected'; at: OrderStatus[] }[] = [
  { key: 'paid', label: 'step.paid', at: ['queued', 'making', 'ready', 'collected'] },
  { key: 'making', label: 'step.making', at: ['making', 'ready', 'collected'] },
  { key: 'ready', label: 'step.ready', at: ['ready', 'collected'] },
  { key: 'collected', label: 'step.collected', at: ['collected'] },
];

export default function OrderScreen() {
  const { orderId } = useLocalSearchParams<{ orderId: string }>();
  const { ready, orders, finishOrder } = useCart();
  const t = useT();
  const { lang } = useLanguage();
  const saved = orders.find((o) => o.id === orderId);
  const [order, setOrder] = useState<ServerOrder | null>(null);
  const [offline, setOffline] = useState(false);
  const [now, setNow] = useState(() => Date.now());
  const [gone, setGone] = useState(false);
  const [pay, setPay] = useState<PaymentStart | null>(null);
  const [method, setMethod] = useState<string | null>(null);
  const [payError, setPayError] = useState<string | null>(null);
  const [expired, setExpired] = useState(false);
  const [payTry, setPayTry] = useState(0);
  const [cancelling, setCancelling] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const token = saved?.token;
  const status = order?.status;
  const terminal = status === 'collected' || status === 'cancelled';

  // poll the order with its token until it is collected or cancelled
  useEffect(() => {
    if (!token || terminal) return;
    let stopped = false;
    const check = () => fetchOrder(orderId, token)
      .then((res) => { if (!stopped) { setOrder(res); setNow(Date.now()); setOffline(false); } })
      .catch((e: ApiError) => { if (!stopped) { if (e.status === 404) setGone(true); else setOffline(true); } });
    check();
    const timer = setInterval(check, POLL_MS);
    return () => { stopped = true; clearInterval(timer); };
  }, [orderId, token, terminal]);

  // the menu stops showing an order once it's collected or cancelled
  useEffect(() => { if (terminal && saved) finishOrder(saved.id); }, [terminal]); // eslint-disable-line react-hooks/exhaustive-deps

  const methods = saved?.shop.payment_methods ?? [];
  const chosen = method ?? (methods.length === 1 ? methods[0] : null);
  const needsPayment = status === 'placed' && saved?.shop.pay_when === 'first';

  // Start paying once the method is known. The base hands back the open payment when asked again,
  // so a reload or a retry never makes a second one.
  const returnUrl = Platform.OS === 'web' && typeof window !== 'undefined' ? `${window.location.origin}/order/${orderId}` : ExpoLinking.createURL(`/order/${orderId}`);
  const started = useRef('');
  const begin = useCallback(() => {
    if (!token || !chosen) return;
    setPayError(null);
    startPayment(orderId, token, chosen, returnUrl)
      .then((res) => setPay(res))
      .catch((e: ApiError) => {
        if (e.code === 'order_expired' || e.code === 'order_not_payable') setExpired(true);
        else setPayError(e.offline ? t('order.offline') : t('pay.error'));
      });
  }, [orderId, token, chosen, returnUrl, t]);
  useEffect(() => {
    if (!needsPayment || !chosen || started.current === `${chosen}:${payTry}`) return;
    started.current = `${chosen}:${payTry}`;
    begin();
  }, [needsPayment, chosen, payTry, begin]);

  const cancel = async () => {
    if (!token) return;
    setCancelling(true);
    try {
      setOrder(await cancelOrder(orderId, token));
    } catch (err) {
      const e = err as ApiError;
      setError(e.offline ? t('cart.offline') : e.message);
    } finally {
      setCancelling(false);
    }
  };

  if (!ready) return <View style={styles.center}><ActivityIndicator color={colors.primary} /></View>;
  if (!saved || gone) {
    return (
      <View style={styles.center}>
        <Text style={styles.muted}>{t('order.notFound')}</Text>
        <Pressable accessibilityRole="button" onPress={() => router.replace('/')} style={styles.newOrder}><Text style={styles.newOrderText}>{t('order.newOrder')}</Text></Pressable>
      </View>
    );
  }

  const shop = saved.shop;
  const money = (n: number) => formatMoney(n, saved.currency, lang);
  const paidSteps = status && STEPS.some((s) => s.at.includes(status));
  const wasPaid = order?.history.some((h) => h.status === 'queued') ?? false;
  const failed = status === 'failed';
  const cancelled = status === 'cancelled';
  const pickupAt = order?.pickup_at ?? saved.pickupAt;

  const say = !status ? '' : status === 'placed' ? t('say.placed')
    : status === 'queued' ? (order?.make_after && Date.parse(order.make_after) > now
      ? t('say.queuedLater', { time: formatSoon(order.make_after, shop, lang) }) : t('say.queued'))
    : status === 'making' ? t('say.making') : status === 'ready' ? t('say.ready') : status === 'collected' ? t('say.collected')
    : failed ? t('say.failed') : cancelled ? t(wasPaid ? 'say.cancelledPaid' : 'say.cancelledFree') : '';
  const bad = failed || cancelled;
  const showCodes = !!status && ['queued', 'making', 'ready', 'failed'].includes(status);
  const payAt = pay?.expires_at ?? order?.pay_by;

  return (
    <ScrollView contentContainerStyle={styles.container}>
      <View style={styles.page}>
        <Text style={styles.orderLabel}>{t('order.number')}</Text>
        <Text style={styles.orderNumber}>#{saved.number}</Text>
        <Text style={styles.muted}>{t('order.collectAt', { shop: shop.name })}</Text>
        <Text style={styles.muted}>{pickupAt ? t('order.when', { when: formatWhen(pickupAt, shop, lang) }) : t('order.whenAsap')}</Text>
        {offline && <Text style={styles.offline}>{t('order.offline')}</Text>}
        {!order && !offline && <ActivityIndicator style={{ marginTop: 20 }} color={colors.primary} accessibilityLabel={t('order.loading')} />}

        {order && (
          <>
            {say !== '' && <Text style={[styles.say, bad && styles.sayBad]} accessibilityLiveRegion="polite">{say}</Text>}

            {paidSteps && (
              <View style={styles.steps} accessibilityLabel={say}>
                {STEPS.map((s) => {
                  const done = s.at.includes(status!);
                  return (
                    <View key={s.key} style={styles.step}>
                      <View style={[styles.stepDot, done && styles.stepDotDone]}><Text style={[styles.stepTick, done && { color: colors.surface }]}>{done ? '✓' : ''}</Text></View>
                      <Text style={[styles.stepText, done && styles.stepTextDone]}>{t(s.label)}</Text>
                    </View>
                  );
                })}
              </View>
            )}

            {needsPayment && (
              <View style={styles.card}>
                <Text style={styles.cardTitle}>{t('pay.title')}</Text>
                <Text style={styles.amount}>{money(order.total)}</Text>
                {expired ? <Text style={styles.sayBad}>{t('pay.expired')}</Text> : (
                  <>
                    {methods.length > 1 && !chosen && (
                      <View style={{ alignSelf: 'stretch', gap: 8 }}>
                        <Text style={styles.muted}>{t('pay.method')}</Text>
                        {methods.map((m) => (
                          <Pressable key={m} accessibilityRole="button" onPress={() => setMethod(m)} style={styles.methodButton}>
                            <Text style={styles.methodText}>{t(`pay.method.${m}`) === `pay.method.${m}` ? m : t(`pay.method.${m}`)}</Text>
                          </Pressable>
                        ))}
                      </View>
                    )}
                    {chosen && !pay && !payError && <ActivityIndicator color={colors.primary} accessibilityLabel={t('pay.starting')} />}
                    <ErrorBanner message={payError} onRetry={() => setPayTry((n) => n + 1)} />
                    {pay?.test_mode && <Text style={styles.testMode}>{t('pay.testMode')}</Text>}
                    {pay?.pay_path && (
                      <>
                        <Pressable accessibilityRole="button" onPress={() => openLink(baseUrl(pay.pay_path!))} style={styles.primary}>
                          <Text style={styles.primaryText}>{pay.test_mode ? t('pay.openTest') : t('pay.open')}</Text>
                        </Pressable>
                        <Text style={styles.hint}>{t('pay.openHint')}</Text>
                      </>
                    )}
                    {pay?.pay_url && (
                      <Pressable accessibilityRole="button" onPress={() => openLink(pay.pay_url!)} style={styles.primary}>
                        <Text style={styles.primaryText}>{t('pay.openGrab')}</Text>
                      </Pressable>
                    )}
                    {pay?.test_pay_url && (
                      <Pressable accessibilityRole="button" onPress={() => openLink(pay.test_pay_url!)} style={styles.secondary}>
                        <Text style={styles.secondaryText}>{t('pay.openTest')}</Text>
                      </Pressable>
                    )}
                    {pay?.qr_text && (
                      <>
                        <Text style={styles.cardSub}>{t('pay.scan')}</Text>
                        <QrCode value={pay.qr_text} size={220} />
                        <Text style={styles.hint}>{t('pay.scanHint')}</Text>
                      </>
                    )}
                    {pay?.instructions && <Text style={styles.hint}>{t('pay.counterNote')}</Text>}
                    {pay?.reference && !pay.test_mode && <Text style={styles.hint}>{t('pay.ref', { ref: pay.reference })}</Text>}
                    {payAt && <Text style={styles.deadline}>{t('pay.payBy', { time: formatTime(payAt, shop, lang) })}</Text>}
                  </>
                )}
              </View>
            )}

            {status === 'placed' && shop.pay_when === 'later' && <Text style={styles.hint}>{t('pay.later')}</Text>}

            {!bad && status !== 'collected' && (
              <View style={styles.card}>
                <Text style={styles.cardTitle}>{t('collect.title')}</Text>
                {showCodes ? <CollectCode pin={saved.pin} qr={saved.qr} /> : <Text style={styles.hint}>{t('collect.codeLater')}</Text>}
              </View>
            )}

            <View style={styles.card}>
              <Text style={styles.cardTitle}>{t('order.items')}</Text>
              {order.lines.map((l) => (
                <View key={l.id} style={styles.lineRow}>
                  <Text style={styles.lineName}>{l.qty} × {pick(l.names, l.name, lang)}</Text>
                  <Text style={styles.lineOpts}>{l.options.map((o) => pick(o.names, o.name, lang)).join(' · ')}</Text>
                </View>
              ))}
              <Text style={styles.lineTotal}>{money(order.total)}</Text>
            </View>

            <ErrorBanner message={error} />
            {status === 'placed' && (
              <Pressable accessibilityRole="button" onPress={cancel} disabled={cancelling} style={styles.cancelButton}>
                <Text style={styles.cancelText}>{cancelling ? t('pay.cancelling') : t('pay.cancel')}</Text>
              </Pressable>
            )}
          </>
        )}

        <Pressable accessibilityRole="button" onPress={() => router.dismissTo('/')} style={styles.newOrder}>
          <Text style={styles.newOrderText}>{t('order.newOrder')}</Text>
        </Pressable>
      </View>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  container: { padding: 16, paddingBottom: 40 },
  page: { width: '100%', maxWidth: 560, alignSelf: 'center', alignItems: 'center', gap: 6 },
  center: { flex: 1, alignItems: 'center', justifyContent: 'center', padding: 24, gap: 16 },
  orderLabel: { fontFamily: fonts.sansBold, fontSize: 11, letterSpacing: 1.2, textTransform: 'uppercase', color: colors.muted, marginTop: 6 },
  orderNumber: { fontFamily: fonts.serif, fontSize: 52, color: colors.primary },
  muted: { fontFamily: fonts.sans, color: colors.muted, textAlign: 'center' },
  offline: { fontFamily: fonts.sans, color: colors.errorText, textAlign: 'center' },
  say: { alignSelf: 'stretch', textAlign: 'center', fontFamily: fonts.sansMedium, color: colors.primary, backgroundColor: colors.primarySoft, borderRadius: 16, padding: 14, marginTop: 12, overflow: 'hidden', lineHeight: 21 },
  sayBad: { color: colors.errorText, backgroundColor: colors.errorBg, fontFamily: fonts.sansMedium },
  steps: { alignSelf: 'stretch', flexDirection: 'row', justifyContent: 'space-between', marginTop: 10, paddingHorizontal: 4 },
  step: { flex: 1, alignItems: 'center', gap: 4 },
  stepDot: { width: 26, height: 26, borderRadius: 13, borderWidth: 2, borderColor: colors.border, alignItems: 'center', justifyContent: 'center', backgroundColor: colors.surface },
  stepDotDone: { backgroundColor: colors.primary, borderColor: colors.primary },
  stepTick: { fontSize: 13, color: colors.muted, fontFamily: fonts.sansBold },
  stepText: { fontFamily: fonts.sans, fontSize: 12, color: colors.muted, textAlign: 'center' },
  stepTextDone: { fontFamily: fonts.sansBold, color: colors.text },
  card: { alignSelf: 'stretch', alignItems: 'center', backgroundColor: colors.surface, borderRadius: 20, borderWidth: 1, borderColor: colors.border, padding: 20, marginTop: 14, gap: 8 },
  cardTitle: { alignSelf: 'flex-start', fontFamily: fonts.serif, fontSize: 20, color: colors.text },
  cardSub: { fontFamily: fonts.sansBold, color: colors.text, marginTop: 8 },
  amount: { fontFamily: fonts.serif, fontSize: 30, color: colors.text },
  hint: { fontFamily: fonts.sans, textAlign: 'center', color: colors.muted, lineHeight: 20 },
  deadline: { fontFamily: fonts.sansMedium, color: colors.text, textAlign: 'center', backgroundColor: colors.header, borderRadius: 14, paddingVertical: 4, paddingHorizontal: 12, overflow: 'hidden' },
  testMode: { fontFamily: fonts.sansBold, color: colors.accent, borderWidth: 1, borderStyle: 'dashed', borderColor: colors.accent, borderRadius: 14, paddingVertical: 4, paddingHorizontal: 12, overflow: 'hidden', textAlign: 'center' },
  primary: { alignSelf: 'stretch', backgroundColor: colors.primary, borderRadius: 26, minHeight: 52, alignItems: 'center', justifyContent: 'center', paddingHorizontal: 20 },
  primaryText: { fontFamily: fonts.sansBold, color: colors.surface, fontSize: 16 },
  secondary: { alignSelf: 'stretch', borderWidth: 1, borderColor: colors.primary, borderRadius: 26, minHeight: 48, alignItems: 'center', justifyContent: 'center' },
  secondaryText: { fontFamily: fonts.sansBold, color: colors.primary },
  methodButton: { minHeight: 52, borderRadius: 26, borderWidth: 1, borderColor: colors.primary, alignItems: 'center', justifyContent: 'center' },
  methodText: { fontFamily: fonts.sansBold, color: colors.primary, fontSize: 16 },
  lineRow: { alignSelf: 'stretch', gap: 2 },
  lineName: { fontFamily: fonts.sansMedium, color: colors.text },
  lineOpts: { fontFamily: fonts.sans, fontSize: 13, color: colors.muted },
  lineTotal: { alignSelf: 'flex-end', fontFamily: fonts.sansBold, fontSize: 16, color: colors.text, marginTop: 4 },
  cancelButton: { marginTop: 10, paddingVertical: 12, paddingHorizontal: 18, minHeight: 44 },
  cancelText: { fontFamily: fonts.sansMedium, color: colors.muted, textDecorationLine: 'underline' },
  newOrder: { borderWidth: 1, borderColor: colors.border, borderRadius: 26, minHeight: 52, justifyContent: 'center', paddingHorizontal: 28, marginTop: 20 },
  newOrderText: { fontFamily: fonts.sansBold, color: colors.text },
});
