import React from 'react';
import {
  ActivityIndicator, Pressable, ScrollView, StyleProp, StyleSheet, Text, TextInput, TextInputProps, TextStyle, View, ViewStyle,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter } from 'expo-router';
import { ChevronLeft, LogIn } from 'lucide-react-native';
import { brand, mono, radius, Theme, useTheme } from '../lib/theme';
import { initials } from '../lib/format';

/* ------------------------------------------------------------------ layout */

export function Screen({ children, scroll = true, padded = true, refreshControl, edges }: {
  children: React.ReactNode; scroll?: boolean; padded?: boolean; refreshControl?: React.ReactElement<any>;
  edges?: ('top' | 'bottom' | 'left' | 'right')[];
}) {
  const t = useTheme();
  const inner = padded ? { padding: 16, paddingBottom: 40 } : undefined;
  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: t.bg }} edges={edges ?? ['top']}>
      {scroll ? (
        <ScrollView contentContainerStyle={inner} refreshControl={refreshControl} keyboardShouldPersistTaps="handled">
          {children}
        </ScrollView>
      ) : (
        <View style={[{ flex: 1 }, inner]}>{children}</View>
      )}
    </SafeAreaView>
  );
}

export function Header({ title, subtitle, back = false, right }: {
  title: string; subtitle?: string; back?: boolean; right?: React.ReactNode;
}) {
  const t = useTheme();
  const router = useRouter();
  return (
    <View style={[s.header, { borderBottomColor: t.line, backgroundColor: t.surface }]}>
      {back && (
        <Pressable onPress={() => (router.canGoBack() ? router.back() : router.replace('/'))} hitSlop={12} style={{ marginRight: 8 }}>
          <ChevronLeft color={t.ink} size={26} />
        </Pressable>
      )}
      <View style={{ flex: 1 }}>
        <Text style={[s.headerTitle, { color: t.ink }]} numberOfLines={1}>{title}</Text>
        {!!subtitle && <Text style={{ color: t.muted, fontSize: 12 }} numberOfLines={1}>{subtitle}</Text>}
      </View>
      {right}
    </View>
  );
}

export function H1({ children, style }: { children: React.ReactNode; style?: StyleProp<TextStyle> }) {
  const t = useTheme();
  return <Text style={[{ fontSize: 24, fontWeight: '800', color: t.ink, letterSpacing: -0.5 }, style]}>{children}</Text>;
}

export function H2({ children, style }: { children: React.ReactNode; style?: StyleProp<TextStyle> }) {
  const t = useTheme();
  return <Text style={[{ fontSize: 17, fontWeight: '800', color: t.ink, letterSpacing: -0.2 }, style]}>{children}</Text>;
}

export function P({ children, muted, style, numberOfLines }: {
  children: React.ReactNode; muted?: boolean; style?: StyleProp<TextStyle>; numberOfLines?: number;
}) {
  const t = useTheme();
  return <Text numberOfLines={numberOfLines} style={[{ fontSize: 14, lineHeight: 21, color: muted ? t.muted : t.ink2 }, style]}>{children}</Text>;
}

export function SectionTitle({ title, action, onAction }: { title: string; action?: string; onAction?: () => void }) {
  return (
    <View style={s.sectionTitle}>
      <H2>{title}</H2>
      {action && <Pressable onPress={onAction} hitSlop={8}><Text style={{ color: brand.blue, fontWeight: '700', fontSize: 13 }}>{action}</Text></Pressable>}
    </View>
  );
}

export function Card({ children, style, onPress, padded = true }: {
  children: React.ReactNode; style?: StyleProp<ViewStyle>; onPress?: () => void; padded?: boolean;
}) {
  const t = useTheme();
  const base = [s.card, { backgroundColor: t.surface, borderColor: t.line }, padded && { padding: 14 }, style];
  if (!onPress) return <View style={base}>{children}</View>;
  return (
    <Pressable onPress={onPress} style={({ pressed }) => [...base, pressed && { opacity: 0.85, transform: [{ scale: 0.995 }] }]}>
      {children}
    </Pressable>
  );
}

export function Row({ children, style, gap = 10 }: { children: React.ReactNode; style?: StyleProp<ViewStyle>; gap?: number }) {
  return <View style={[{ flexDirection: 'row', alignItems: 'center', gap }, style]}>{children}</View>;
}

/* ------------------------------------------------------------------ controls */

type BtnKind = 'primary' | 'secondary' | 'ghost' | 'danger' | 'success' | 'dark';

export function Button({ title, onPress, kind = 'primary', icon, loading, disabled, small, style, block }: {
  title: string; onPress?: () => void; kind?: BtnKind; icon?: React.ReactNode; loading?: boolean; disabled?: boolean;
  small?: boolean; style?: StyleProp<ViewStyle>; block?: boolean;
}) {
  const t = useTheme();
  const bg: Record<BtnKind, string> = {
    primary: brand.blue, secondary: t.surface, ghost: 'transparent', danger: brand.red, success: brand.green, dark: brand.navy,
  };
  const fg = kind === 'secondary' || kind === 'ghost' ? t.ink : '#fff';
  return (
    <Pressable
      onPress={onPress}
      disabled={disabled || loading}
      style={({ pressed }) => [
        s.btn, small && s.btnSm, block && { alignSelf: 'stretch' },
        { backgroundColor: bg[kind], borderColor: kind === 'secondary' ? t.line : bg[kind] },
        (disabled || loading) && { opacity: 0.55 }, pressed && { opacity: 0.8 }, style,
      ]}
    >
      {loading ? <ActivityIndicator color={fg} size="small" /> : icon}
      <Text style={{ color: fg, fontWeight: '700', fontSize: small ? 13 : 15 }}>{title}</Text>
    </Pressable>
  );
}

export function IconButton({ icon, onPress, label }: { icon: React.ReactNode; onPress?: () => void; label?: string }) {
  const t = useTheme();
  return (
    <Pressable accessibilityLabel={label} onPress={onPress} hitSlop={8}
      style={({ pressed }) => [s.iconBtn, { backgroundColor: pressed ? t.line : 'transparent' }]}>
      {icon}
    </Pressable>
  );
}

export function Badge({ text, tone = 'neutral', style }: {
  text: string; tone?: 'neutral' | 'blue' | 'green' | 'amber' | 'red' | 'violet'; style?: StyleProp<ViewStyle>;
}) {
  const t = useTheme();
  const map = {
    neutral: [t.line, t.ink2], blue: [t.blueSoft, brand.blue], green: [t.greenSoft, brand.green],
    amber: [t.amberSoft, brand.amber], red: [t.redSoft, brand.red], violet: [t.violetSoft, brand.violet],
  } as const;
  const [bg, fg] = map[tone];
  return (
    <View style={[s.badge, { backgroundColor: bg }, style]}>
      <Text style={{ color: fg, fontSize: 11, fontWeight: '800' }} numberOfLines={1}>{text}</Text>
    </View>
  );
}

export function Chip({ label, active, onPress }: { label: string; active?: boolean; onPress?: () => void }) {
  const t = useTheme();
  return (
    <Pressable onPress={onPress} style={[s.chip, { borderColor: active ? brand.blue : t.line, backgroundColor: active ? t.blueSoft : t.surface }]}>
      <Text style={{ color: active ? brand.blue : t.ink2, fontWeight: '700', fontSize: 13 }}>{label}</Text>
    </Pressable>
  );
}

export function Field({ label, help, style, ...props }: TextInputProps & { label?: string; help?: string }) {
  const t = useTheme();
  return (
    <View style={{ marginBottom: 14 }}>
      {!!label && <Text style={[s.label, { color: t.ink2 }]}>{label}</Text>}
      <TextInput
        placeholderTextColor={t.muted}
        {...props}
        style={[s.input, { backgroundColor: t.surface, borderColor: t.line, color: t.ink }, props.multiline && { minHeight: 100, textAlignVertical: 'top' }, style]}
      />
      {!!help && <Text style={{ color: t.muted, fontSize: 12, marginTop: 4 }}>{help}</Text>}
    </View>
  );
}

export function Avatar({ name, size = 40 }: { name?: string; size?: number }) {
  return (
    <View style={{ width: size, height: size, borderRadius: size * 0.3, backgroundColor: brand.blueDeep, alignItems: 'center', justifyContent: 'center' }}>
      <Text style={{ color: '#fff', fontWeight: '800', fontSize: size * 0.36 }}>{initials(name)}</Text>
    </View>
  );
}

export function Progress({ value, color }: { value: number; color?: string }) {
  const t = useTheme();
  return (
    <View style={{ height: 8, borderRadius: 8, backgroundColor: t.line, overflow: 'hidden' }}>
      <View style={{ width: `${Math.max(0, Math.min(100, value))}%`, height: '100%', backgroundColor: color ?? brand.blue, borderRadius: 8 }} />
    </View>
  );
}

/* ------------------------------------------------------------------ states */

export function Loading({ label }: { label?: string }) {
  const t = useTheme();
  return (
    <View style={{ padding: 40, alignItems: 'center' }}>
      <ActivityIndicator color={brand.blue} />
      {!!label && <Text style={{ color: t.muted, marginTop: 10 }}>{label}</Text>}
    </View>
  );
}

export function Empty({ icon, title, text, action }: { icon?: React.ReactNode; title: string; text?: string; action?: React.ReactNode }) {
  const t = useTheme();
  return (
    <View style={{ alignItems: 'center', padding: 28 }}>
      {icon}
      <Text style={{ color: t.ink, fontWeight: '800', fontSize: 16, marginTop: 10, textAlign: 'center' }}>{title}</Text>
      {!!text && <Text style={{ color: t.muted, textAlign: 'center', marginTop: 6, lineHeight: 20 }}>{text}</Text>}
      {action && <View style={{ marginTop: 14 }}>{action}</View>}
    </View>
  );
}

export function ErrorBox({ error, onRetry }: { error: any; onRetry?: () => void }) {
  const t = useTheme();
  return (
    <Card style={{ backgroundColor: t.redSoft, borderColor: 'transparent' }}>
      <Text style={{ color: brand.red, fontWeight: '700' }}>{error?.message ?? 'Something went wrong.'}</Text>
      {onRetry && <Button title="Try again" small kind="secondary" onPress={onRetry} style={{ marginTop: 10, alignSelf: 'flex-start' }} />}
    </Card>
  );
}

export function SignInPrompt({ title = 'Sign in to continue', text }: { title?: string; text?: string }) {
  const router = useRouter();
  const t = useTheme();
  return (
    <Card style={{ alignItems: 'center', paddingVertical: 28 }}>
      <View style={{ width: 54, height: 54, borderRadius: 16, backgroundColor: t.blueSoft, alignItems: 'center', justifyContent: 'center' }}>
        <LogIn color={brand.blue} size={26} />
      </View>
      <H2 style={{ marginTop: 12, textAlign: 'center' }}>{title}</H2>
      <P muted style={{ textAlign: 'center', marginTop: 6 }}>{text ?? 'A free account saves your work and unlocks exams, live classes and the AI tutor.'}</P>
      <Row style={{ marginTop: 16 }}>
        <Button title="Sign in" onPress={() => router.push('/(auth)/login')} />
        <Button title="Create account" kind="secondary" onPress={() => router.push('/(auth)/register')} />
      </Row>
    </Card>
  );
}

/* ------------------------------------------------------------------ rich text */

export function CodeBlock({ code, lang }: { code: string; lang?: string }) {
  return (
    <View style={s.code}>
      {!!lang && <Text style={{ color: '#7dd3fc', fontSize: 10, fontWeight: '800', marginBottom: 6 }}>{lang.toUpperCase()}</Text>}
      <ScrollView horizontal showsHorizontalScrollIndicator={false}>
        <Text selectable style={{ color: '#E2E8F0', fontFamily: mono, fontSize: 12.5, lineHeight: 19 }}>{code}</Text>
      </ScrollView>
    </View>
  );
}

function Inline({ text, color, t }: { text: string; color: string; t: Theme }) {
  const parts = text.split(/(\*\*[^*]+\*\*|`[^`]+`)/g).filter(Boolean);
  return (
    <Text selectable style={{ color, fontSize: 14.5, lineHeight: 22 }}>
      {parts.map((p, i) => {
        if (p.startsWith('**') && p.endsWith('**')) return <Text key={i} style={{ fontWeight: '800' }}>{p.slice(2, -2)}</Text>;
        if (p.startsWith('`') && p.endsWith('`')) return <Text key={i} style={{ fontFamily: mono, backgroundColor: t.line, fontSize: 13 }}>{p.slice(1, -1)}</Text>;
        return <Text key={i}>{p}</Text>;
      })}
    </Text>
  );
}

/** Lightweight Markdown: paragraphs, headings, bullet lists, **bold**, `code`, ``` fences. */
export function Markdown({ text, color }: { text: string; color?: string }) {
  const t = useTheme();
  const c = color ?? t.ink;
  const blocks: React.ReactNode[] = [];
  const src = String(text || '').replace(/\r\n/g, '\n');
  const re = /```([\w+#.-]*)[^\n]*\n?([\s\S]*?)```/g;
  let last = 0; let m: RegExpExecArray | null; let k = 0;
  const pushText = (chunk: string) => {
    chunk.split(/\n{2,}/).forEach((para) => {
      const p = para.trim();
      if (!p) return;
      const lines = p.split('\n');
      if (lines.every((l) => /^\s*([-*]|\d+[.)])\s+/.test(l))) {
        blocks.push(
          <View key={k++} style={{ marginBottom: 8 }}>
            {lines.map((l, i) => (
              <View key={i} style={{ flexDirection: 'row', marginBottom: 3 }}>
                <Text style={{ color: c, width: 18 }}>{/^\s*\d/.test(l) ? `${i + 1}.` : '•'}</Text>
                <View style={{ flex: 1 }}><Inline text={l.replace(/^\s*([-*]|\d+[.)])\s+/, '')} color={c} t={t} /></View>
              </View>
            ))}
          </View>,
        );
      } else if (/^#{1,4}\s/.test(p) && lines.length === 1) {
        blocks.push(<Text key={k++} style={{ color: c, fontWeight: '800', fontSize: 15.5, marginBottom: 6 }}>{p.replace(/^#+\s/, '')}</Text>);
      } else {
        blocks.push(<View key={k++} style={{ marginBottom: 8 }}><Inline text={p} color={c} t={t} /></View>);
      }
    });
  };
  while ((m = re.exec(src))) {
    pushText(src.slice(last, m.index));
    blocks.push(<View key={k++} style={{ marginBottom: 8 }}><CodeBlock code={m[2].replace(/\n$/, '')} lang={m[1]} /></View>);
    last = m.index + m[0].length;
  }
  pushText(src.slice(last));
  return <View>{blocks}</View>;
}

const s = StyleSheet.create({
  header: { flexDirection: 'row', alignItems: 'center', paddingHorizontal: 14, paddingVertical: 12, borderBottomWidth: StyleSheet.hairlineWidth },
  headerTitle: { fontSize: 17, fontWeight: '800', letterSpacing: -0.2 },
  sectionTitle: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', marginTop: 22, marginBottom: 10 },
  card: { borderRadius: radius.md, borderWidth: StyleSheet.hairlineWidth },
  btn: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 8, paddingVertical: 12, paddingHorizontal: 16, borderRadius: 12, borderWidth: 1 },
  btnSm: { paddingVertical: 8, paddingHorizontal: 12, borderRadius: 10 },
  iconBtn: { width: 40, height: 40, borderRadius: 12, alignItems: 'center', justifyContent: 'center' },
  badge: { paddingHorizontal: 8, paddingVertical: 3, borderRadius: 999, alignSelf: 'flex-start' },
  chip: { paddingHorizontal: 12, paddingVertical: 7, borderRadius: 999, borderWidth: 1, marginRight: 8 },
  label: { fontSize: 13, fontWeight: '700', marginBottom: 6 },
  input: { borderWidth: 1, borderRadius: 12, paddingHorizontal: 14, paddingVertical: 12, fontSize: 15 },
  code: { backgroundColor: '#0B1220', borderRadius: 12, padding: 12 },
});
