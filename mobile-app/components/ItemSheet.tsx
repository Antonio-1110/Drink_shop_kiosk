import { useState } from 'react';
import { Modal, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import DrinkArt from '@/components/DrinkArt';
import NutriGradeMark from '@/components/NutriGradeMark';
import { colors, fonts } from '@/constants/theme';
import { useLanguage, useT } from '@/lib/i18n';
import { Choices, choicesOk, defaultChoices, formatMoney, Group, Item, pick, unitPrice } from '@/lib/menu';

// Choose what the item's groups offer (size, sugar, toppings, whatever the menu has), in a sheet that
// slides up from the bottom. `initial` is the cart line's choices when editing.
export default function ItemSheet({ item, category, currency, initial, confirmLabel, onConfirm, onClose }: {
  item: Item | null; category: string; currency: string; initial?: Choices; confirmLabel: string;
  onConfirm: (choices: Choices) => void; onClose: () => void;
}) {
  return (
    <Modal visible={item !== null} transparent animationType="slide" onRequestClose={onClose}>
      {item && <Body key={item.id} item={item} category={category} currency={currency} initial={initial}
        confirmLabel={confirmLabel} onConfirm={onConfirm} onClose={onClose} />}
    </Modal>
  );
}

function Body({ item, category, currency, initial, confirmLabel, onConfirm, onClose }: {
  item: Item; category: string; currency: string; initial?: Choices; confirmLabel: string;
  onConfirm: (choices: Choices) => void; onClose: () => void;
}) {
  const insets = useSafeAreaInsets();
  const t = useT();
  const { lang } = useLanguage();
  const [choices, setChoices] = useState<Choices>(() => ({ ...defaultChoices(item), ...(initial ?? {}) }));
  const ok = choicesOk(item, choices);
  const price = formatMoney(unitPrice(item, choices), currency, lang);

  const toggle = (g: Group, code: string) => {
    const now = choices[g.code] ?? [];
    let next: string[];
    if (now.includes(code)) next = g.max === 1 && g.min >= 1 ? now : now.filter((c) => c !== code);
    else if (g.max === 1) next = [code];
    else next = now.length >= g.max ? now : [...now, code];
    setChoices({ ...choices, [g.code]: next });
  };

  const hint = (g: Group) => (g.min === 0 && g.max >= 1 ? t(g.max === 1 ? 'item.optional' : 'item.chooseUpTo', { max: g.max })
    : g.min === g.max ? (g.max === 1 ? t('item.chooseOne') : t('item.chooseBetween', { min: g.min, max: g.max }))
    : t('item.chooseBetween', { min: g.min, max: g.max }));

  return (
    <View style={styles.backdrop}>
      <Pressable style={StyleSheet.absoluteFill} onPress={onClose} accessibilityLabel={t('item.close')} />
      <View style={[styles.sheet, { paddingBottom: Math.max(insets.bottom, 16) }]}>
        <View style={styles.handle} />
        <ScrollView contentContainerStyle={styles.content} bounces={false}>
          <View style={styles.header}>
            <DrinkArt drink={{ name: item.name, category, image_url: item.image_url }} size={96} rounded={18} />
            <View style={styles.headerText}>
              <Text style={styles.name}>{pick(item.names, item.name, lang)}</Text>
              {item.description ? <Text style={styles.description}>{pick(item.descriptions, item.description, lang)}</Text> : null}
              <NutriGradeMark info={item.info} large />
            </View>
          </View>
          {item.groups.map((g) => (
            <View key={g.code} style={styles.group}>
              <View style={styles.groupHead}>
                <Text style={styles.groupLabel}>{pick(g.names, g.name, lang)}</Text>
                <Text style={styles.groupHint}>{hint(g)}</Text>
              </View>
              <View style={styles.chips}>
                {g.options.map((o) => {
                  const selected = (choices[g.code] ?? []).includes(o.code);
                  const label = pick(o.names, o.name, lang);
                  return (
                    <Pressable key={o.code} accessibilityRole="button" accessibilityState={{ selected, disabled: o.sold_out }}
                      accessibilityLabel={`${pick(g.names, g.name, lang)} ${label}`}
                      disabled={o.sold_out} onPress={() => toggle(g, o.code)}
                      style={[styles.chip, selected && styles.chipSelected, o.sold_out && { opacity: 0.45 }]}>
                      <Text style={[styles.chipText, selected && styles.chipTextSelected]}>{label}</Text>
                      {o.sold_out ? <Text style={styles.chipSub}>{t('item.soldOutOption')}</Text>
                        : o.price !== 0 ? <Text style={[styles.chipSub, selected && styles.chipSubSelected]}>
                          {o.price > 0 ? '+' : '−'}{formatMoney(Math.abs(o.price), currency, lang)}</Text> : null}
                    </Pressable>
                  );
                })}
              </View>
            </View>
          ))}
        </ScrollView>
        <Pressable accessibilityRole="button" disabled={!ok} onPress={() => onConfirm(choices)}
          style={({ pressed }) => [styles.confirm, (!ok || pressed) && { opacity: ok ? 0.85 : 0.5 }]}>
          <Text style={styles.confirmText}>{confirmLabel}</Text>
          <Text style={styles.confirmText}>{price}</Text>
        </Pressable>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  backdrop: { flex: 1, justifyContent: 'flex-end', backgroundColor: 'rgba(43,35,32,0.4)' },
  sheet: { maxHeight: '88%', width: '100%', maxWidth: 560, alignSelf: 'center', backgroundColor: colors.surface, borderTopLeftRadius: 24, borderTopRightRadius: 24, paddingHorizontal: 20 },
  handle: { alignSelf: 'center', width: 40, height: 5, borderRadius: 3, backgroundColor: colors.border, marginTop: 10, marginBottom: 6 },
  content: { paddingTop: 10, paddingBottom: 8, gap: 22 },
  header: { flexDirection: 'row', gap: 16, alignItems: 'center' },
  headerText: { flex: 1, gap: 4 },
  name: { fontFamily: fonts.serif, fontSize: 24, color: colors.text },
  description: { fontFamily: fonts.sans, fontSize: 14, lineHeight: 20, color: colors.muted },
  group: { gap: 10 },
  groupHead: { flexDirection: 'row', alignItems: 'baseline', justifyContent: 'space-between', gap: 8 },
  groupLabel: { fontFamily: fonts.sansBold, fontSize: 12, letterSpacing: 1.2, textTransform: 'uppercase', color: colors.muted },
  groupHint: { fontFamily: fonts.sans, fontSize: 12, color: colors.muted },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: 6 },
  chip: { flexGrow: 1, minWidth: 58, minHeight: 46, paddingHorizontal: 12, borderRadius: 23, borderWidth: 1, borderColor: colors.border, alignItems: 'center', justifyContent: 'center', flexDirection: 'row', gap: 6 },
  chipSelected: { backgroundColor: colors.primary, borderColor: colors.primary },
  chipText: { fontFamily: fonts.sansMedium, fontSize: 14, color: colors.text },
  chipTextSelected: { color: colors.surface },
  chipSub: { fontFamily: fonts.sans, fontSize: 12, color: colors.muted },
  chipSubSelected: { color: 'rgba(255,255,255,0.8)' },
  confirm: { marginTop: 12, minHeight: 54, borderRadius: 27, backgroundColor: colors.primary, flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingHorizontal: 24 },
  confirmText: { fontFamily: fonts.sansBold, fontSize: 16, color: colors.surface },
});
