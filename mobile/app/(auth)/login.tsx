import { useState } from 'react';
import { Alert, KeyboardAvoidingView, Platform, Pressable, Text, View } from 'react-native';
import { useRouter } from 'expo-router';
import { useQueryClient } from '@tanstack/react-query';
import { X } from 'lucide-react-native';
import { api } from '../../lib/api';
import { useAuth } from '../../lib/auth';
import { openWeb } from '../../lib/web';
import { brand, useTheme } from '../../lib/theme';
import { Button, Field, H1, P, Screen } from '../../components/ui';

export default function Login() {
  const t = useTheme();
  const router = useRouter();
  const qc = useQueryClient();
  const { signIn } = useAuth();
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [busy, setBusy] = useState(false);

  const submit = async () => {
    setBusy(true);
    try {
      const r = await api.post('/auth/login/', { username: username.trim(), password });
      await signIn(r.token, r.user);
      qc.invalidateQueries();
      router.canGoBack() ? router.back() : router.replace('/(tabs)');
    } catch (e: any) { Alert.alert('Sign in failed', e.message); }
    setBusy(false);
  };

  return (
    <KeyboardAvoidingView style={{ flex: 1 }} behavior={Platform.OS === 'ios' ? 'padding' : undefined}>
      <Screen>
        <Pressable onPress={() => (router.canGoBack() ? router.back() : router.replace('/(tabs)'))} style={{ alignSelf: 'flex-end', padding: 6 }}><X color={t.ink} /></Pressable>
        <View style={{ width: 54, height: 54, borderRadius: 16, backgroundColor: brand.blue, alignItems: 'center', justifyContent: 'center', marginTop: 10 }}>
          <Text style={{ color: '#fff', fontWeight: '900', fontSize: 24 }}>B</Text>
        </View>
        <H1 style={{ marginTop: 18 }}>Welcome back</H1>
        <P muted style={{ marginTop: 4, marginBottom: 24 }}>Use the same account as the Bluewave Academy website.</P>
        <Field label="Username, email or student ID" value={username} onChangeText={setUsername} autoCapitalize="none" autoCorrect={false} textContentType="username" />
        <Field label="Password" value={password} onChangeText={setPassword} secureTextEntry textContentType="password" onSubmitEditing={submit} />
        <Button title="Sign in" loading={busy} disabled={!username || !password} onPress={submit} />
        <Pressable onPress={() => openWeb('/password-reset/', { signedIn: false })} style={{ marginTop: 14, alignSelf: 'center' }}>
          <Text style={{ color: brand.blue, fontWeight: '700' }}>Forgot password?</Text>
        </Pressable>
        <Pressable onPress={() => router.replace('/(auth)/register')} style={{ marginTop: 24, alignSelf: 'center' }}>
          <Text style={{ color: t.muted }}>New here? <Text style={{ color: brand.blue, fontWeight: '800' }}>Create a free account</Text></Text>
        </Pressable>
      </Screen>
    </KeyboardAvoidingView>
  );
}
