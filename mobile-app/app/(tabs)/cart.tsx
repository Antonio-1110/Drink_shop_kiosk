import { router } from 'expo-router';
import { useEffect, useState } from 'react';
import { ActivityIndicator, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';

import ClosedBanner from '@/components/ClosedBanner';
import DrinkArt from '@/components/DrinkArt';
import ErrorBanner from '@/components/ErrorBanner';
import ItemSheet from '@/components/ItemSheet';
import CartNotice from '@/components/Notice';
import PickupPicker from '@/components/PickupPicker';
import { colors, fonts } from '@/constants/theme';
import { ApiError, placeOrder } from '@/lib/api';
import { useCart } from '@/lib/cart';
import { Translate, useLanguage, useT } from '@/lib/i18n';
import {
  CartLine, cartTotal, describeChoices, findItem, formatMoney, lineCount, lineTotal, pick, toPlaceLines,
} from '@/lib/menu';
import { formatWhen, orderingMode, pickupSlots } from '@/lib/shopTime';

const CLOSED = ['closed', 'paused', 'machine_offline', 'maintenance', 'machine_not_ready'];

// what the customer should see when the base turns the order down
function orderErrorMessage(err: ApiError, t: Translate) {
  if (err.offline) return t('cart.offline');
  if (err.status === 429) return t('cart.busy');
  if (err.code === 'bad_pickup_time') return t('err.bad_pickup_time');
  if (err.status === 503 && CLOSED.includes(err.code)) {
    return err.message.includes('that time') ? t('err.closed_at_pickup') : t(`closed.${err.code}`);
  }
  if (err.code === 'unavailable') return t('err.unavailable', { message: err.message });
  return t('err.other', { message: err.message });
}

// − 2 + : one less (a cross at 1, which removes the line) or one more of the same cup
function Quantity({ name, qty, onChange }: { name: string; qty: number; onChange: (qty: number) => void }) {
  const t = useT();
  return (
    <View style={styles.qty}>
      <Pressable accessibilityRole="button" accessibilityLabel={t(qty === 1 ? 'cart.remove' : 'cart.less', { name })}
        onPress={() => onChange(qty - 1)} style={styles.qtyButton} hitSlop={4}>
        <Text style={styles.qtySign}>{qty === 1 ? '×' : '−'}</Text>
      </Pressable>
      <Text style={styles.qtyValue} accessibilityLiveRegion="polite">{qty}</Text>
      <Pressable accessibilityRole="button" accessibilityLabel={t('cart.more', { name })}
        onPress={() => onChange(qty + 1)} style={styles.qtyButton} hitSlop={4}>
        <Text style={styles.qtySign}>+</Text>
      </Pressable>
    </View>
  );
}

export default function CartScreen() {
  const { shop, menu, lines, setQty, setChoices, saveOrder, clearCart, pickup, setPickup, keyForCart, reloadMenu } = useCart();
  const t = useT();
  const { lang } = useLanguage();
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [editing, setEditing] = useState<number | null>(null);

  // a chosen time that has slipped into the past, or that the shop no longer offers, goes back to "as soon as possible"
  useEffect(() => {
    if (!pickup || !shop) return;
    const mode = orderingMode(shop);
    if (mode === 'none' || !pickupSlots(shop).some((s) => s.iso === pickup)) setPickup(null);
  }, [pickup, shop]); // eslint-disable-line react-hooks/exhaustive-deps

  if (lines.length === 0 || !shop) {
    return (
      <View style={[styles.screen, styles.emptyScreen]}>
        <Text style={styles.emptyTitle}>{t('cart.emptyTitle')}</Text>
        <Text style={styles.muted}>{shop ? t('cart.emptyText') : t('cart.noShop')}</Text>
        <Pressable accessibilityRole="button" onPress={() => router.navigate('/')} style={styles.payButton}>
          <Text style={styles.payText}>{t('cart.browse')}</Text>
        </Pressable>
      </View>
    );
  }
  if (!menu) {
    return <View style={styles.screen}><ActivityIndicator style={{ marginTop: 60 }} color={colors.primary} accessibilityLabel={t('cart.loading')} /></View>;
  }

  const mode = orderingMode(shop);
  const total = cartTotal(menu, lines);
  const count = lineCount(lines);
  // a shop closed for its hours takes orders only for a time when it is open
  const needsTime = mode === 'later' && !pickup;
  const blocked = submitting || mode === 'none' || needsTime;
  const money = (n: number) => formatMoney(n, menu.currency, lang);

  const checkout = async () => {
    setSubmitting(true);
    setError(null);
    try {
      const key = keyForCart();
      const placed = await placeOrder(shop.id, toPlaceLines(lines), pickup, key);
      saveOrder(placed, shop, count);
      clearCart();
      router.push({ pathname: '/order/[orderId]', params: { orderId: placed.id } });
    } catch (err) {
      const e = err as ApiError;
      setError(orderErrorMessage(e, t));
      // the menu may have moved on (something sold out), or the shop's state changed
      if (e.status === 409 || e.status === 503) reloadMenu();
    } finally {
      setSubmitting(false);
    }
  };

  const edit = editing === null ? null : lines[editing];
  const editItem = edit ? findItem(menu, edit.itemId) ?? null : null;
  const lineName = (l: CartLine) => pick(l.names, l.name, lang);

  return (
    <View style={styles.screen}>
      <ScrollView contentContainerStyle={styles.list}>
        <View style={styles.page}>
          <ClosedBanner shop={shop} />
          <CartNotice />
          <Text style={styles.pickup}>{t('cart.pickUpAt', { shop: shop.name })}</Text>
          {lines.map((line, index) => {
            const item = findItem(menu, line.itemId);
            const name = lineName(line);
            return (
              <View key={`${line.itemId}-${index}`} style={styles.item}>
                <DrinkArt drink={{ name: line.name, category: menu.categories.find((c) => c.items.some((i) => i.id === line.itemId))?.name, image_url: item?.image_url }} size={64} rounded={12} />
                <View style={styles.itemMain}>
                  <View style={styles.itemHeader}>
                    <Text style={styles.itemName} numberOfLines={2}>{name}</Text>
                    <Text style={styles.itemPrice}>{money(lineTotal(menu, line))}</Text>
                  </View>
                  <Text style={styles.itemDetail}>{describeChoices(item, line.options, lang)}</Text>
                  <View style={styles.itemActions}>
                    <Pressable accessibilityRole="button" accessibilityLabel={t('cart.editLabel', { name })}
                      onPress={() => setEditing(index)} style={styles.editButton}>
                      <Text style={styles.link}>{t('cart.edit')}</Text>
                    </Pressable>
                    <Quantity name={name} qty={line.qty} onChange={(qty) => { setError(null); setQty(index, qty); }} />
                  </View>
                </View>
              </View>
            );
          })}
          {mode !== 'none' && <PickupPicker shop={shop} value={pickup} onChange={setPickup} />}
          {pickup && <Text style={styles.chosen}>{t('pickup.chosen', { when: formatWhen(pickup, shop, lang) })}</Text>}
          <Text style={styles.next}>{shop.pay_when === 'later' ? t('cart.payLater') : t('cart.payNext')}</Text>
        </View>
      </ScrollView>

      <ErrorBanner message={error} />

      <View style={styles.footer}>
        <View style={styles.footerInner}>
          <View>
            <Text style={styles.footerLabel}>{t('cart.drinks', { count })}</Text>
            <Text style={styles.total}>{money(total)}</Text>
          </View>
          <Pressable accessibilityRole="button" onPress={checkout} disabled={blocked} style={[styles.payButton, blocked && { opacity: 0.5 }]}>
            <Text style={styles.payText}>{submitting ? t('cart.placing') : t(mode === 'later' ? 'cart.placeLater' : 'cart.place')}</Text>
          </Pressable>
        </View>
      </View>

      <ItemSheet
        item={editItem}
        category=""
        currency={menu.currency}
        initial={edit?.options}
        confirmLabel={t('item.save')}
        onConfirm={(choices) => { if (editing !== null) setChoices(editing, choices); setEditing(null); }}
        onClose={() => setEditing(null)}
      />
    </View>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.background },
  page: { width: '100%', maxWidth: 560, alignSelf: 'center' },
  emptyScreen: { alignItems: 'center', justifyContent: 'center', gap: 10, padding: 24 },
  emptyTitle: { fontFamily: fonts.serif, fontSize: 26, color: colors.text },
  list: { paddingVertical: 8, paddingBottom: 24 },
  pickup: { fontFamily: fonts.sans, color: colors.muted, paddingHorizontal: 16, paddingVertical: 12 },
  item: { flexDirection: 'row', gap: 14, paddingVertical: 14, paddingHorizontal: 16, borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: colors.border },
  itemMain: { flex: 1, gap: 3 },
  itemHeader: { flexDirection: 'row', justifyContent: 'space-between', gap: 8 },
  itemName: { fontFamily: fonts.serif, fontSize: 17, color: colors.text, flexShrink: 1 },
  itemPrice: { fontFamily: fonts.sansBold, fontSize: 15, color: colors.text },
  itemDetail: { fontFamily: fonts.sans, fontSize: 13, color: colors.muted, lineHeight: 18 },
  itemActions: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', marginTop: 8 },
  editButton: { minHeight: 44, minWidth: 64, justifyContent: 'center', paddingHorizontal: 16, borderRadius: 22, borderWidth: 1, borderColor: colors.border },
  qty: { flexDirection: 'row', alignItems: 'center', borderWidth: 1, borderColor: colors.border, borderRadius: 22 },
  qtyButton: { width: 44, height: 44, alignItems: 'center', justifyContent: 'center' },
  qtySign: { fontSize: 22, lineHeight: 26, color: colors.primary, fontFamily: fonts.sans },
  qtyValue: { minWidth: 22, textAlign: 'center', fontFamily: fonts.sansBold, fontSize: 16, color: colors.text },
  link: { fontFamily: fonts.sansMedium, fontSize: 14, color: colors.primary },
  chosen: { fontFamily: fonts.sansBold, color: colors.primary, paddingHorizontal: 16, textAlign: 'center' },
  next: { fontFamily: fonts.sans, color: colors.muted, textAlign: 'center', padding: 16 },
  footer: { borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: colors.border, backgroundColor: colors.surface },
  footerInner: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingHorizontal: 16, paddingVertical: 12, width: '100%', maxWidth: 560, alignSelf: 'center' },
  muted: { fontFamily: fonts.sans, color: colors.muted, textAlign: 'center' },
  footerLabel: { fontFamily: fonts.sans, color: colors.muted },
  total: { fontFamily: fonts.serif, fontSize: 26, color: colors.text },
  payButton: { backgroundColor: colors.primary, borderRadius: 26, minHeight: 52, justifyContent: 'center', paddingHorizontal: 28 },
  payText: { fontFamily: fonts.sansBold, color: colors.surface, fontSize: 16 },
});
