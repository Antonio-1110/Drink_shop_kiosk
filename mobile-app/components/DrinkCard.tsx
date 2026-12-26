import { Pressable, StyleSheet, Text, View } from 'react-native';

import DrinkArt from '@/components/DrinkArt';
import NutriGradeMark from '@/components/NutriGradeMark';
import { colors, fonts } from '@/constants/theme';
import { useLanguage, useT } from '@/lib/i18n';
import { formatMoney, fromPrice, Item, pick } from '@/lib/menu';

// One drink on the menu: a full-width row. Tapping it opens its choices (see ItemSheet).
export default function DrinkCard({ item, category, currency, onSelect }: {
  item: Item; category: string; currency: string; onSelect: (item: Item) => void;
}) {
  const t = useT();
  const { lang } = useLanguage();
  const name = pick(item.names, item.name, lang);
  const description = pick(item.descriptions, item.description, lang);
  const price = formatMoney(fromPrice(item), currency, lang);
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityState={{ disabled: item.sold_out }}
      accessibilityLabel={t('item.from', { name, price })}
      disabled={item.sold_out}
      onPress={() => onSelect(item)}
      style={({ pressed }) => [styles.row, item.sold_out && { opacity: 0.5 }, pressed && { backgroundColor: colors.cream }]}>
      <DrinkArt drink={{ name: item.name, category, image_url: item.image_url }} size={88} />
      <View style={styles.info}>
        <Text style={styles.name} numberOfLines={2}>{name}</Text>
        {description ? <Text style={styles.description} numberOfLines={2}>{description}</Text> : null}
        <NutriGradeMark info={item.info} />
        <View style={styles.foot}>
          <Text style={styles.price}>{item.sold_out ? t('menu.soldOut') : price}</Text>
          {!item.sold_out && <View style={styles.add}><Text style={styles.addText}>+</Text></View>}
        </View>
      </View>
    </Pressable>
  );
}

const styles = StyleSheet.create({
  row: { flexDirection: 'row', gap: 14, paddingVertical: 14, paddingHorizontal: 16 },
  info: { flex: 1, gap: 4 },
  name: { fontFamily: fonts.serif, fontSize: 18, color: colors.text },
  description: { fontFamily: fonts.sans, fontSize: 13, lineHeight: 18, color: colors.muted },
  foot: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', marginTop: 'auto', paddingTop: 4 },
  price: { fontFamily: fonts.sansBold, fontSize: 15, color: colors.text },
  add: { width: 32, height: 32, borderRadius: 16, backgroundColor: colors.primary, alignItems: 'center', justifyContent: 'center' },
  addText: { color: colors.surface, fontSize: 20, lineHeight: 22, fontFamily: fonts.sans },
});
