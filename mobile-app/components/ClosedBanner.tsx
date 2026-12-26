import { StyleSheet, Text, View } from 'react-native';

import { useClosedReason } from '@/components/ShopList';
import { colors, fonts } from '@/constants/theme';
import { useLanguage, useT } from '@/lib/i18n';
import type { ShopInfo } from '@/lib/menu';
import { formatWhen, orderingMode } from '@/lib/shopTime';

// Shown while the chosen shop is closed: why, and when it opens.
export default function ClosedBanner({ shop }: { shop: ShopInfo }) {
  const t = useT();
  const { lang } = useLanguage();
  const reason = useClosedReason();
  if (shop.open) return null;
  const mode = orderingMode(shop);
  const extra = mode === 'later' && shop.next_open
    ? t('closed.bannerLater', { when: formatWhen(shop.next_open, shop, lang) })
    : mode === 'later' ? '' : t('closed.bannerNone');
  return (
    <View style={styles.box} accessibilityRole="alert">
      <Text style={styles.text}>{t('closed.banner', { shop: shop.name, reason: reason(shop) })} {extra}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  box: { margin: 16, marginBottom: 0, padding: 14, borderRadius: 14, backgroundColor: colors.errorBg },
  text: { fontFamily: fonts.sans, color: colors.errorText, lineHeight: 20 },
});
