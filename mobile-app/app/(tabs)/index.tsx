import { Link } from 'expo-router';
import { useState } from 'react';
import { ActivityIndicator, FlatList, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import ActiveOrders from '@/components/ActiveOrder';
import ClosedBanner from '@/components/ClosedBanner';
import DrinkCard from '@/components/DrinkCard';
import ErrorBanner from '@/components/ErrorBanner';
import ItemSheet from '@/components/ItemSheet';
import CartNotice from '@/components/Notice';
import OrderBar from '@/components/OrderBar';
import ShopList from '@/components/ShopList';
import { colors, fonts } from '@/constants/theme';
import { useCart } from '@/lib/cart';
import { LANGUAGES, useLanguage, useT } from '@/lib/i18n';
import { Category, Item, pick } from '@/lib/menu';

// English / 中文, each in its own language
function LanguageSwitch() {
  const { lang, setLang } = useLanguage();
  const t = useT();
  return (
    <View style={styles.lang} accessibilityRole="radiogroup" accessibilityLabel={t('menu.language')}>
      {LANGUAGES.map(({ code, label }) => (
        <Pressable key={code} accessibilityRole="radio" accessibilityState={{ checked: lang === code }}
          onPress={() => setLang(code)} style={[styles.langButton, lang === code && styles.langSelected]}>
          <Text style={[styles.langText, lang === code && styles.langTextSelected]}>{label}</Text>
        </Pressable>
      ))}
    </View>
  );
}

export default function MenuScreen() {
  const insets = useSafeAreaInsets();
  const { ready, shops, shop, menu, menuError, reloadMenu, lines, addLine } = useCart();
  const t = useT();
  const { lang } = useLanguage();
  const [category, setCategory] = useState<number | null | 'all'>('all');
  const [selected, setSelected] = useState<{ item: Item; category: string } | null>(null);

  // wait for the saved shop and the shop list before deciding to ask for a shop
  if (!ready) return <View style={styles.screen}><ActivityIndicator style={{ marginTop: 80 }} color={colors.primary} /></View>;
  if (!shop) {
    return (
      <View style={[styles.screen, { paddingTop: insets.top }]}>
        <View style={styles.subHeader}><LanguageSwitch /></View>
        <ShopList />
      </View>
    );
  }

  const categories = menu?.categories ?? [];
  const catName = (c: Category) => pick(c.names, c.name, lang) || t('menu.all');
  const shown = categories.filter((c) => category === 'all' || c.id === category);
  const rows = shown.flatMap((c) => c.items.map((item) => ({ item, category: c.name })));
  const many = (shops?.length ?? 0) > 1;

  return (
    <View style={[styles.screen, { paddingTop: insets.top }]}>
      <View style={styles.page}>
        {/* a slim header: where you're collecting, which is what changes the menu */}
        <View style={styles.header}>
          <View style={{ flexShrink: 1 }}>
            <Text style={styles.eyebrow}>{t('menu.pickUpAt')}</Text>
            <Text style={styles.shopName} numberOfLines={1}>{shop.name}</Text>
          </View>
          {many && <Link href="/shops" style={styles.change}>{t('menu.change')}</Link>}
        </View>
        <View style={styles.subHeader}>
          <LanguageSwitch />
        </View>

        <View style={styles.categoryBar}>
          <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.categories}>
            {[{ id: 'all' as const, label: t('menu.all') }, ...categories.map((c) => ({ id: c.id, label: catName(c) }))].map((c) => {
              const active = c.id === category;
              return (
                <Pressable key={String(c.id)} accessibilityRole="button" accessibilityState={{ selected: active }}
                  onPress={() => setCategory(c.id)} style={[styles.category, active && styles.categoryActive]}>
                  <Text style={[styles.categoryText, active && styles.categoryTextActive]}>{c.label}</Text>
                </Pressable>
              );
            })}
          </ScrollView>
        </View>

        <ErrorBanner message={menuError && !menu ? t('menu.offline') : null} onRetry={reloadMenu} />

        <FlatList
          data={rows}
          keyExtractor={(r) => r.item.id}
          contentContainerStyle={{ paddingBottom: lines.length ? 96 : 24 }}
          ItemSeparatorComponent={() => <View style={styles.separator} />}
          ListHeaderComponent={<>
            <ClosedBanner shop={shop} />
            <CartNotice />
            <ActiveOrders />
            {/* The drink designer used to be offered here. It is hidden until the base has one (see parked/). */}
          </>}
          ListEmptyComponent={menu === null
            ? (menuError ? null : <ActivityIndicator style={{ marginTop: 40 }} color={colors.primary} accessibilityLabel={t('menu.loading')} />)
            : <Text style={styles.empty}>{t('menu.empty')}</Text>}
          renderItem={({ item: r }) => <DrinkCard item={r.item} category={r.category} currency={menu?.currency ?? 'SGD'} onSelect={(item) => setSelected({ item, category: r.category })} />}
        />

        <OrderBar />
      </View>

      <ItemSheet
        item={selected?.item ?? null}
        category={selected?.category ?? ''}
        currency={menu?.currency ?? 'SGD'}
        confirmLabel={t('item.add')}
        onConfirm={(choices) => { if (selected) addLine(selected.item, choices); setSelected(null); }}
        onClose={() => setSelected(null)}
      />
    </View>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.background },
  page: { flex: 1, width: '100%', maxWidth: 560, alignSelf: 'center' },
  header: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingHorizontal: 16,
    paddingTop: 12,
    paddingBottom: 8,
    gap: 12,
  },
  eyebrow: { fontFamily: fonts.sansBold, fontSize: 11, letterSpacing: 1.1, textTransform: 'uppercase', color: colors.muted },
  shopName: { fontFamily: fonts.serif, fontSize: 22, color: colors.text },
  change: {
    flexShrink: 0,
    fontFamily: fonts.sansBold,
    fontSize: 14,
    color: colors.primary,
    paddingVertical: 8,
    paddingHorizontal: 14,
    borderRadius: 18,
    borderWidth: 1,
    borderColor: colors.border,
    overflow: 'hidden',
  },
  subHeader: { flexDirection: 'row', paddingHorizontal: 16, paddingBottom: 8, paddingTop: 4, width: '100%', maxWidth: 560, alignSelf: 'center' },
  lang: { flexDirection: 'row', backgroundColor: colors.header, borderRadius: 20, padding: 3 },
  langButton: { minHeight: 36, minWidth: 64, paddingHorizontal: 12, borderRadius: 18, alignItems: 'center', justifyContent: 'center' },
  langSelected: { backgroundColor: colors.surface, boxShadow: '0 1px 3px rgba(43,35,32,0.12)' },
  langText: { fontFamily: fonts.sansMedium, fontSize: 14, color: colors.muted },
  langTextSelected: { fontFamily: fonts.sansBold, color: colors.primary },
  categoryBar: { borderBottomWidth: StyleSheet.hairlineWidth, borderBottomColor: colors.border },
  categories: { paddingHorizontal: 16, gap: 22 },
  category: { minHeight: 44, justifyContent: 'center', paddingVertical: 12, borderBottomWidth: 2, borderBottomColor: 'transparent' },
  categoryActive: { borderBottomColor: colors.primary },
  categoryText: { fontFamily: fonts.sansMedium, fontSize: 15, color: colors.muted },
  categoryTextActive: { fontFamily: fonts.sansBold, color: colors.text },
  separator: { height: StyleSheet.hairlineWidth, backgroundColor: colors.border, marginLeft: 118 },
  empty: { textAlign: 'center', fontFamily: fonts.sans, color: colors.muted, marginTop: 40 },
});
