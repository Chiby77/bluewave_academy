import { useState } from 'react';
import { Alert, KeyboardAvoidingView, Platform, Pressable, ScrollView, Text, View } from 'react-native';
import { useRouter } from 'expo-router';
import { useQueryClient } from '@tanstack/react-query';
import { X } from 'lucide-react-native';
import { api } from '../../lib/api';
import { useAuth } from '../../lib/auth';
import { brand, useTheme } from '../../lib/theme';
import { Button, Chip, Field, H1, P, Row, Screen } from '../../components/ui';

export default function Register() {
  const t = useTheme();
  const router = useRouter();
  const qc = useQueryClient();
  const { signIn } = useAuth();
  const [f, setF] = useState({ first_name: '', last_name: '', email: '', school: '', phone: '', password: '', level: 'beginner' });
  const [busy, setBusy] = useState(false);
  const set = (k: keyof typeof f) => (v: string) => setF((x) => ({ ...x, [k]: v }));

  const submit = async () => {
    setBusy(true);
    try {
      const r = await api.post('/auth/register/', f);
      await signIn(r.token, r.user);
      qc.invalidateQueries();
      Alert.alert('Welcome to Bluewave!', `Your student ID is ${r.user.student_id || 'being generated'}.`);
      router.replace('/(tabs)');
    } catch (e: any) { Alert.alert('Could not create account', e.message); }
    setBusy(false);
  };

  return (
    <KeyboardAvoidingView style={{ flex: 1 }} behavior={Platform.OS === 'ios' ? 'padding' : undefined}>
      <Screen>
        <Pressable onPress={() => (router.canGoBack() ? router.back() : router.replace('/(tabs)'))} style={{ alignSelf: 'flex-end', padding: 6 }}><X color={t.ink} /></Pressable>
        <H1>Create your free account</H1>
        <P muted style={{ marginTop: 4, marginBottom: 20 }}>Works on the website too.</P>
        <Row><View style={{ flex: 1 }}><Field label="First name" value={f.first_name} onChangeText={set('first_name')} /></View>
          <View style={{ flex: 1 }}><Field label="Last name" value={f.last_name} onChangeText={set('last_name')} /></View></Row>
        <Field label="Email" value={f.email} onChangeText={set('email')} autoCapitalize="none" keyboardType="email-address" />
        <Field label="School / college" value={f.school} onChangeText={set('school')} />
        <Field label="Phone (optional)" value={f.phone} onChangeText={set('phone')} keyboardType="phone-pad" placeholder="+263…" />
        <Text style={{ color: t.ink2, fontWeight: '700', fontSize: 13, marginBottom: 6 }}>Level</Text>
        <ScrollView horizontal showsHorizontalScrollIndicator={false} style={{ marginBottom: 14 }}>
          {[['beginner', 'Beginner'], ['intermediate', 'Intermediate'], ['advanced', 'Advanced']].map(([k, l]) => <Chip key={k} label={l} active={f.level === k} onPress={() => set('level')(k)} />)}
        </ScrollView>
        <Field label="Password" value={f.password} onChangeText={set('password')} secureTextEntry help="At least 8 characters." />
        <Button title="Create account" loading={busy} disabled={!f.first_name || !f.email || f.password.length < 8} onPress={submit} />
        <Pressable onPress={() => router.replace('/(auth)/login')} style={{ marginTop: 20, alignSelf: 'center' }}>
          <Text style={{ color: t.muted }}>Already have an account? <Text style={{ color: brand.blue, fontWeight: '800' }}>Sign in</Text></Text>
        </Pressable>
      </Screen>
    </KeyboardAvoidingView>
  );
}
