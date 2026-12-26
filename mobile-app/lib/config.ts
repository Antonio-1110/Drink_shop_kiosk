// Settings, read when the app is built or started (Expo inlines EXPO_PUBLIC_* variables).
import Constants from 'expo-constants';
import { Platform } from 'react-native';

// Which business this website orders from: its slug in the shared base.
export const BUSINESS = process.env.EXPO_PUBLIC_BUSINESS || 'demo-kiosk';

function defaultApiBase() {
  // in the browser, the dev server (metro.config.js) proxies /api to the base
  if (Platform.OS === 'web') return '/api';
  // on a phone running the dev server, assume the base runs on the same computer
  const host = Constants.expoConfig?.hostUri?.split(':')[0];
  return `http://${host ?? 'localhost'}:8097`;
}

// Where the base answers; every call goes to <API_BASE>/v1/...
export const API_BASE = (process.env.EXPO_PUBLIC_API_BASE || defaultApiBase()).replace(/\/+$/, '');
