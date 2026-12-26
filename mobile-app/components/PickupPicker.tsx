import { useEffect, useMemo, useState } from 'react';
import { Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';

import { colors, fonts } from '@/constants/theme';
import { useLanguage, useT } from '@/lib/i18n';
import type { ShopInfo } from '@/lib/menu';
import { formatDay, formatTime, groupByDay, orderingMode, pickupSlots } from '@/lib/shopTime';

// "As soon as possible" or a time later today or within 7 days, 15 minutes apart, in the shop's time zone.
export default function PickupPicker({ shop, value, onChange }: { shop: ShopInfo; value: string | null; onChange: (iso: string | null) => void }) {
  const t = useT();
  const { lang } = useLanguage();
  const [opened, setOpened] = useState(value !== null);
  const [day, setDay] = useState<string | null>(null);
  const mode = orderingMode(shop);
  const days = useMemo(() => groupByDay(pickupSlots(shop)), [shop]);
  const later = opened || mode === 'later';
  const selectedDay = day ?? days.find((d) => d.slots.some((s) => s.iso === value))?.day ?? days[0]?.day;
  const slots = days.find((d) => d.day === selectedDay)?.slots ?? [];

  // a shop that only takes orders for later starts with its first open time
  useEffect(() => {
    if (mode === 'later' && !value && days[0]) onChange(days[0].slots[0].iso);
  }, [mode, value, days]); // eslint-disable-line react-hooks/exhaustive-deps

  const asap = () => { setOpened(false); onChange(null); };
  const choose = () => { setOpened(true); if (!value && slots[0]) onChange(slots[0].iso); };

  return (
    <View style={styles.box}>
      <Text style={styles.title}>{t('pickup.title')}</Text>
      <View style={styles.modes}>
        {mode === 'now' && (
          <Mode selected={!later} onPress={asap} title={t('pickup.asap')} hint={t('pickup.asapHint', { minutes: shop.make_minutes })} />
        )}
        <Mode selected={later} onPress={choose} title={t('pickup.later')}
          hint={mode === 'later' ? t('pickup.asapUnavailable') : t('pickup.laterHint')} />
      </View>
      {later && (days.length === 0 ? <Text style={styles.hint}>{t('pickup.none')}</Text> : (
        <>
          <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.dayRow}>
            {days.map((d) => (
              <Pressable key={d.day} accessibilityRole="button" accessibilityState={{ selected: d.day === selectedDay }}
                onPress={() => { setDay(d.day); onChange(d.slots[0].iso); }}
                style={[styles.day, d.day === selectedDay && styles.daySelected]}>
                <Text style={[styles.dayText, d.day === selectedDay && styles.daySelectedText]}>{formatDay(d.slots[0].ts, shop, lang)}</Text>
              </Pressable>
            ))}
          </ScrollView>
          <ScrollView style={styles.slotScroll} nestedScrollEnabled>
            <View style={styles.slots}>
              {slots.map((s) => (
                <Pressable key={s.iso} accessibilityRole="button" accessibilityState={{ selected: s.iso === value }}
                  onPress={() => onChange(s.iso)} style={[styles.slot, s.iso === value && styles.daySelected]}>
                  <Text style={[styles.slotText, s.iso === value && styles.daySelectedText]}>{formatTime(s.ts, shop, lang, false)}</Text>
                </Pressable>
              ))}
            </View>
          </ScrollView>
          <Text style={styles.hint}>{t('pickup.fresh', { minutes: shop.make_minutes })} {t('pickup.zone')}</Text>
        </>
      ))}
    </View>
  );
}

function Mode({ selected, onPress, title, hint }: { selected: boolean; onPress: () => void; title: string; hint: string }) {
  return (
    <Pressable accessibilityRole="radio" accessibilityState={{ checked: selected }} onPress={onPress} style={[styles.mode, selected && styles.modeSelected]}>
      <View style={[styles.radio, selected && styles.radioOn]}>{selected && <View style={styles.radioDot} />}</View>
      <View style={{ flex: 1 }}>
        <Text style={styles.modeTitle}>{title}</Text>
        <Text style={styles.hint}>{hint}</Text>
      </View>
    </Pressable>
  );
}

const styles = StyleSheet.create({
  box: { margin: 16, marginTop: 8, padding: 16, backgroundColor: colors.surface, borderRadius: 16, borderWidth: 1, borderColor: colors.border, gap: 10 },
  title: { fontFamily: fonts.serif, fontSize: 18, color: colors.text },
  modes: { gap: 8 },
  mode: { flexDirection: 'row', alignItems: 'center', gap: 12, padding: 12, borderRadius: 14, borderWidth: 1, borderColor: colors.border, minHeight: 56 },
  modeSelected: { borderColor: colors.primary, backgroundColor: colors.primarySoft },
  modeTitle: { fontFamily: fonts.sansBold, fontSize: 15, color: colors.text },
  radio: { width: 22, height: 22, borderRadius: 11, borderWidth: 2, borderColor: colors.muted, alignItems: 'center', justifyContent: 'center' },
  radioOn: { borderColor: colors.primary },
  radioDot: { width: 10, height: 10, borderRadius: 5, backgroundColor: colors.primary },
  hint: { fontFamily: fonts.sans, fontSize: 13, color: colors.muted, lineHeight: 18 },
  dayRow: { gap: 8 },
  day: { minHeight: 40, paddingHorizontal: 14, borderRadius: 20, borderWidth: 1, borderColor: colors.border, justifyContent: 'center' },
  daySelected: { backgroundColor: colors.primary, borderColor: colors.primary },
  dayText: { fontFamily: fonts.sansMedium, fontSize: 14, color: colors.text },
  daySelectedText: { color: colors.surface },
  slotScroll: { maxHeight: 188 },
  slots: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  slot: { minWidth: 84, minHeight: 40, paddingHorizontal: 10, borderRadius: 20, borderWidth: 1, borderColor: colors.border, alignItems: 'center', justifyContent: 'center' },
  slotText: { fontFamily: fonts.sansMedium, fontSize: 14, color: colors.text },
});
