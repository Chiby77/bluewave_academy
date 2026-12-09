import { Alert, Linking } from 'react-native';
import { SITE_URL } from './config';
import { api } from './api';
import { useAuth } from './auth';

/** Open a website page. When signed in, the browser is signed in too (one-time link). */
export async function openWeb(path: string, opts: { signedIn?: boolean } = {}) {
  const wantAuth = opts.signedIn !== false && !!useAuth.getState().token;
  try {
    if (wantAuth) {
      const { url } = await api.post<{ url: string }>('/web-link/', { next: path });
      await Linking.openURL(url);
      return;
    }
    await Linking.openURL(`${SITE_URL}${path}`);
  } catch (e: any) {
    Alert.alert('Could not open the page', e?.message ?? 'Please try again.');
  }
}

export async function openUrl(url: string) {
  try { await Linking.openURL(url); } catch { Alert.alert('Could not open link'); }
}
