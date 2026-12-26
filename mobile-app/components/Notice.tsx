import { Pressable, StyleSheet, Text, View } from 'react-native';

import { fonts } from '@/constants/theme';
import { useCart } from '@/lib/cart';
import { useLanguage, useT } from '@/lib/i18n';
import { pick } from '@/lib/menu';

// Says plainly what a shop change (or a sold-out drink) did to the cart.
export default function CartNotice() {
  const { notice, dismissNotice } = useCart();
  const { lang } = useLanguage();
  const t = useT();
  if (!notice) return null;
  const names = (list: typeof notice.removed) => list.map((n) => pick(n.names, n.name, lang)).join(lang === 'zh' ? '、' : ', ');
  return (
    <View style={styles.box} accessibilityRole="alert">
      <View style={{ flex: 1, gap: 6 }}>
        {notice.removed.length > 0 && <Text style={styles.text}>{t('notice.removed', { shop: notice.shopName, names: names(notice.removed) })}</Text>}
        {notice.adjusted.length > 0 && <Text style={styles.text}>{t('notice.adjusted', { shop: notice.shopName, names: names(notice.adjusted) })}</Text>}
      </View>
      <Pressable accessibilityRole="button" onPress={dismissNotice} style={styles.ok}><Text style={styles.okText}>{t('notice.dismiss')}</Text></Pressable>
    </View>
  );
}

const styles = StyleSheet.create({
  box: { margin: 16, marginBottom: 0, padding: 14, borderRadius: 14, backgroundColor: '#fff3d6', flexDirection: 'row', alignItems: 'center', gap: 12 },
  text: { fontFamily: fonts.sans, color: '#6b4a10', lineHeight: 20 },
  ok: { minHeight: 40, justifyContent: 'center', paddingHorizontal: 14, borderRadius: 20, borderWidth: 1, borderColor: '#6b4a10' },
  okText: { fontFamily: fonts.sansBold, color: '#6b4a10' },
});
