import Constants from 'expo-constants';

const extra = (Constants.expoConfig?.extra ?? {}) as { apiUrl?: string };

/** Website + API origin. Override at build time with EXPO_PUBLIC_API_URL. */
export const SITE_URL = (process.env.EXPO_PUBLIC_API_URL || extra.apiUrl || 'https://bluewaveacademy-production.up.railway.app').replace(/\/$/, '');
export const API_URL = `${SITE_URL}/api/mobile`;
export const WHATSAPP = 'https://wa.me/263718176525';
export const PHONE = '0718176525';
