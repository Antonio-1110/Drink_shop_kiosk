import { router } from 'expo-router';
import { useEffect, useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { colors, fonts } from '@/constants/theme';
import { fetchOrder } from '@/lib/api';
import { SavedOrder, useCart } from '@/lib/cart';
import { useT } from '@/lib/i18n';
import type { OrderStatus } from '@/lib/menu';

const POLL_MS = 15000;
const DONE: OrderStatus[] = ['collected', 'cancelled'];

// Every open order of this phone, at the top of the menu, so the pickup code is one tap away
// even after the tab was closed.
export default function ActiveOrders() {
  const { orders } = useCart();
  const open = orders.filter((o) => !o.finished);
  return <>{open.map((o) => <Banner key={o.id} order={o} />)}</>;
}

function Banner({ order }: { order: SavedOrder }) {
  const { finishOrder } = useCart();
  const t = useT();
  const [status, setStatus] = useState<OrderStatus | null>(null);

  useEffect(() => {
    let stopped = false;
    const check = () => fetchOrder(order.id, order.token)
      .then((res) => {
        if (stopped) return;
        if (DONE.includes(res.status)) finishOrder(order.id);
        else setStatus(res.status);
      })
      .catch((e) => { if (!stopped && e.status === 404) finishOrder(order.id); });
    check();
    const timer = setInterval(check, POLL_MS);
    return () => { stopped = true; clearInterval(timer); };
  }, [order.id]); // eslint-disable-line react-hooks/exhaustive-deps

  const ready = status === 'ready';
  const label = status === 'placed' ? t('say.placed') : status === 'ready' ? t('step.ready') : status === 'making' ? t('step.making')
    : status === 'queued' ? t('step.paid') : '';
  return (
    <Pressable accessibilityRole="button"
      onPress={() => router.push({ pathname: '/order/[orderId]', params: { orderId: order.id } })}
      style={({ pressed }) => [styles.banner, ready && styles.ready, pressed && { opacity: 0.85 }]}>
      <View style={[styles.dot, ready && styles.dotReady]} />
      <View style={{ flex: 1 }}>
        <Text style={styles.title}>{t('menu.order', { number: order.number, shop: order.shop.name })}</Text>
        <Text style={styles.hint}>{label ? `${label} · ` : ''}{t('menu.activeHint')}</Text>
      </View>
      <Text style={styles.arrow}>›</Text>
    </Pressable>
  );
}

const styles = StyleSheet.create({
  banner: { flexDirection: 'row', alignItems: 'center', gap: 12, marginHorizontal: 16, marginTop: 12, paddingVertical: 12, paddingHorizontal: 16, borderRadius: 16, backgroundColor: colors.surface, borderWidth: 1, borderColor: colors.border },
  ready: { borderColor: colors.primary, backgroundColor: colors.primarySoft },
  dot: { width: 10, height: 10, borderRadius: 5, backgroundColor: colors.accent },
  dotReady: { backgroundColor: colors.primary },
  title: { fontFamily: fonts.sansBold, fontSize: 15, color: colors.text },
  hint: { fontFamily: fonts.sans, fontSize: 13, color: colors.muted, marginTop: 1 },
  arrow: { fontSize: 26, color: colors.muted },
});
