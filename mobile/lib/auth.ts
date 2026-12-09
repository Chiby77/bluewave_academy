import { create } from 'zustand';
import * as SecureStore from 'expo-secure-store';

export interface User {
  id: number;
  username: string;
  email: string;
  first_name: string;
  last_name: string;
  full_name: string;
  student_id: string;
  school: string;
  level: string;
  is_staff: boolean;
  avatar: string | null;
}

interface AuthState {
  token: string | null;
  user: User | null;
  ready: boolean;
  signIn: (token: string, user: User) => Promise<void>;
  setUser: (user: User | null) => void;
  signOut: () => Promise<void>;
  restore: () => Promise<string | null>;
}

const KEY = 'bw_token';

export const useAuth = create<AuthState>((set) => ({
  token: null,
  user: null,
  ready: false,
  signIn: async (token, user) => {
    await SecureStore.setItemAsync(KEY, token);
    set({ token, user });
  },
  setUser: (user) => set({ user }),
  signOut: async () => {
    await SecureStore.deleteItemAsync(KEY).catch(() => undefined);
    set({ token: null, user: null });
  },
  restore: async () => {
    let token: string | null = null;
    try { token = await SecureStore.getItemAsync(KEY); } catch { token = null; }
    set({ token, ready: true });
    return token;
  },
}));

export const isSignedIn = () => !!useAuth.getState().token;
