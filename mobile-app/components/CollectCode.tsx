import { useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import QrCode from '@/components/QrCode';
import { colors, fonts } from '@/constants/theme';
import { useT } from '@/lib/i18n';

// What the customer shows to collect: scan the QR, or key in the PIN.
export default function CollectCode({ pin, qr }: { pin: string; qr: string }) {
  const t = useT();
  const [mode, setMode] = useState<'qr' | 'pin'>(qr ? 'qr' : 'pin');
  if (!pin && !qr) return <Text style={styles.fallback}>{t('collect.missing')}</Text>;
  return (
    <View style={styles.box}>
      {qr && pin ? (
        <View style={styles.toggle} accessibilityRole="tablist">
          {(['qr', 'pin'] as const).map((m) => (
            <Pressable key={m} accessibilityRole="tab" accessibilityState={{ selected: mode === m }} onPress={() => setMode(m)}
              style={[styles.toggleButton, mode === m && styles.toggleSelected]}>
              <Text style={[styles.toggleText, mode === m && styles.toggleTextSelected]}>{t(`collect.${m}` as 'collect.qr')}</Text>
            </Pressable>
          ))}
        </View>
      ) : null}
      {mode === 'qr' ? (
        <>
          <QrCode value={qr} size={220} />
          <Text style={styles.hint}>{t('collect.qrHint')}</Text>
        </>
      ) : (
        <>
          <Text style={styles.pin} accessibilityLabel={t('collect.pinLabel', { digits: pin.split('').join(' ') })}>{pin}</Text>
          <Text style={styles.hint}>{t('collect.pinHint')}</Text>
        </>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  box: { alignItems: 'center', gap: 8, alignSelf: 'stretch' },
  toggle: { flexDirection: 'row', backgroundColor: colors.primarySoft, borderRadius: 20, padding: 3 },
  toggleButton: { minHeight: 44, justifyContent: 'center', paddingVertical: 8, paddingHorizontal: 22, borderRadius: 18 },
  toggleSelected: { backgroundColor: colors.primary },
  toggleText: { fontFamily: fonts.sansBold, color: colors.primary },
  toggleTextSelected: { color: colors.surface },
  pin: { fontFamily: fonts.serif, fontSize: 48, letterSpacing: 10, color: colors.text, marginVertical: 24, fontVariant: ['tabular-nums'] },
  hint: { fontFamily: fonts.sans, color: colors.muted, textAlign: 'center' },
  fallback: { color: colors.text, textAlign: 'center' },
});
