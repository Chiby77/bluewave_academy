import { useColorScheme } from 'react-native';

export const brand = {
  navy: '#0B1324',
  navy2: '#10224A',
  blue: '#2563EB',
  blueDeep: '#1D4ED8',
  cyan: '#06B6D4',
  green: '#16A34A',
  amber: '#D97706',
  red: '#DC2626',
  violet: '#7C3AED',
};

export type Theme = {
  dark: boolean;
  bg: string; surface: string; surface2: string; line: string; ink: string; ink2: string; muted: string;
  blueSoft: string; greenSoft: string; amberSoft: string; redSoft: string; violetSoft: string; code: string;
};

const light: Theme = {
  dark: false, bg: '#F5F7FB', surface: '#FFFFFF', surface2: '#F8FAFC', line: '#E2E8F0', ink: '#0B1324', ink2: '#334155',
  muted: '#64748B', blueSoft: '#E8EFFF', greenSoft: '#DCFCE7', amberSoft: '#FEF3C7', redSoft: '#FEE2E2', violetSoft: '#EDE9FE',
  code: '#0B1220',
};
const dark: Theme = {
  dark: true, bg: '#0A101D', surface: '#0F1729', surface2: '#131D33', line: '#1F2A3D', ink: '#E6EDF7', ink2: '#C3CEDE',
  muted: '#8B9AB3', blueSoft: 'rgba(37,99,235,0.18)', greenSoft: 'rgba(22,163,74,0.18)', amberSoft: 'rgba(217,119,6,0.2)',
  redSoft: 'rgba(220,38,38,0.2)', violetSoft: 'rgba(124,58,237,0.22)', code: '#050A14',
};

export function useTheme(): Theme {
  return useColorScheme() === 'dark' ? dark : light;
}

export const radius = { sm: 10, md: 14, lg: 20 };
export const mono = 'monospace';
