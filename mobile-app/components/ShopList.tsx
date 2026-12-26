import { ActivityIndicator, FlatList, Pressable, StyleSheet, Text, View } from 'react-native';

import ErrorBanner from '@/components/ErrorBanner';
import { colors, fonts } from '@/constants/theme';
import { useCart } from '@/lib/cart';
import { useLanguage, useT } from '@/lib/i18n';
import type { ShopInfo } from '@/lib/menu';
import { formatWhen, orderingMode } from '@/lib/shopTime';

const KNOWN = ['closed', 'paused', 'machine_offline', 'maintenance', 'machine_not_ready'];

// Why a shop is closed, in our words and language.
export function useClosedReason() {
  const t = useT();
  return (shop: ShopInfo) => t(`closed.${KNOWN.includes(shop.closed_code) ? shop.closed_code : 'other'}`);
}

// Lets the customer pick which shop they'll collect from; the menu depends on it.
export default function ShopList({ onChosen }: { onChosen?: (shop: ShopInfo) => void }) {
  const { shops, shopsError, reloadShops, shop: current, chooseShop } = useCart();
  const { lang } = useLanguage();
  const t = useT();
  const reason = useClosedReason();

  if (shopsError && !shops) return <ErrorBanner message={t('shops.error')} onRetry={reloadShops} />;
  if (!shops) return <ActivityIndicator style={{ marginTop: 40 }} color={colors.primary} />;

  return (
    <FlatList
      data={shops}
      keyExtractor={(s) => s.id}
      contentContainerStyle={styles.list}
      ListHeaderComponent={<View style={{ gap: 6, marginBottom: 6 }}>
        <Text style={styles.heading}>{t('shops.title')}</Text>
        <Text style={styles.muted}>{t('shops.subtitle')}</Text>
      </View>}
      ListEmptyComponent={<Text style={styles.muted}>{t('shops.none')}</Text>}
      renderItem={({ item }) => {
        const mode = orderingMode(item);
        return (
          <Pressable
            accessibilityRole="button"
            accessibilityState={{ selected: item.id === current?.id }}
            onPress={() => { chooseShop(item.id); onChosen?.(item); }}
            style={({ pressed }) => [styles.shop, item.id === current?.id && styles.current, pressed && { opacity: 0.7 }]}>
            <View style={styles.top}>
              <Text style={styles.name}>{item.name}</Text>
              <View style={[styles.pill, item.open ? styles.pillOpen : styles.pillClosed]}>
                <Text style={[styles.pillText, item.open ? styles.pillTextOpen : styles.pillTextClosed]}>
                  {item.open ? t('shops.open') : t('shops.closed')}
                </Text>
              </View>
            </View>
            {item.address ? <Text style={styles.muted}>{item.address}</Text> : null}
            {!item.open && <Text style={styles.reason}>{reason(item)}</Text>}
            {!item.open && item.next_open && (
              <Text style={styles.muted}>{t('shops.opensAt', { when: formatWhen(item.next_open, item, lang) })}
                {mode === 'later' ? ` ${t('shops.laterOnly')}` : ''}</Text>
            )}
            {item.id === current?.id && <Text style={styles.currentTag}>{t('shops.current')}</Text>}
          </Pressable>
        );
      }}
    />
  );
}

const styles = StyleSheet.create({
  list: { padding: 16, gap: 12, width: '100%', maxWidth: 560, alignSelf: 'center' },
  heading: { fontFamily: fonts.serif, fontSize: 28, color: colors.text, marginTop: 8 },
  shop: { backgroundColor: colors.surface, borderRadius: 16, padding: 16, gap: 4, borderWidth: 1, borderColor: colors.border },
  current: { borderColor: colors.primary, boxShadow: `inset 0 0 0 1px ${colors.primary}` },
  top: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 10 },
  name: { fontFamily: fonts.serif, fontSize: 19, color: colors.text, flexShrink: 1 },
  muted: { fontFamily: fonts.sans, color: colors.muted, lineHeight: 20 },
  reason: { fontFamily: fonts.sansMedium, color: colors.errorText },
  pill: { borderRadius: 12, paddingHorizontal: 10, paddingVertical: 3 },
  pillOpen: { backgroundColor: colors.primarySoft },
  pillClosed: { backgroundColor: colors.errorBg },
  pillText: { fontFamily: fonts.sansBold, fontSize: 12 },
  pillTextOpen: { color: colors.primary },
  pillTextClosed: { color: colors.errorText },
  currentTag: { fontFamily: fonts.sansBold, fontSize: 11, letterSpacing: 1, textTransform: 'uppercase', color: colors.primary, marginTop: 4 },
});
