import { Alert, Pressable, Text, View } from 'react-native';
import { useRouter } from 'expo-router';
import { useQueryClient } from '@tanstack/react-query';
import {
  Bell, Bot, ChevronRight, CloudDownload, GraduationCap, Globe, LineChart, LogOut, MessageCircle, Network, Newspaper, Phone, Video,
} from 'lucide-react-native';
import { api } from '../../lib/api';
import { useAuth } from '../../lib/auth';
import { PHONE, WHATSAPP } from '../../lib/config';
import { openUrl, openWeb } from '../../lib/web';
import { brand, useTheme } from '../../lib/theme';
import { Avatar, Badge, Button, Card, H1, P, Row, Screen } from '../../components/ui';
import Constants from 'expo-constants';

export default function More() {
  const t = useTheme();
  const router = useRouter();
  const qc = useQueryClient();
  const { user, token, signOut } = useAuth();

  const items: { icon: any; label: string; sub: string; go: () => void; color: string; auth?: boolean }[] = [
    { icon: Bot, label: 'AI Tutor', sub: 'Teach, quiz, model answers', go: () => router.push('/tutor'), color: brand.cyan, auth: true },
    { icon: Video, label: 'Live classes', sub: 'Join lectures & lessons', go: () => router.push('/live'), color: brand.red, auth: true },
    { icon: GraduationCap, label: 'Private lessons', sub: 'Book 1-on-1 help', go: () => router.push('/lessons'), color: brand.violet, auth: true },
    { icon: Network, label: 'Diagram Studio', sub: 'ERDs & flowcharts from a prompt', go: () => router.push('/diagrams'), color: brand.violet },
    { icon: CloudDownload, label: 'Downloads', sub: 'Past papers, notes, books', go: () => router.push('/downloads'), color: brand.amber },
    { icon: LineChart, label: 'My results', sub: 'Every paper and score', go: () => router.push('/results'), color: brand.green, auth: true },
    { icon: Bell, label: 'Notifications', sub: 'Results, replies, classes', go: () => router.push('/notifications'), color: brand.blue, auth: true },
    { icon: Newspaper, label: 'Blog', sub: 'Articles & guides', go: () => router.push('/blog'), color: brand.blueDeep },
    { icon: Globe, label: 'Open the website', sub: 'Full portal in your browser', go: () => openWeb(token ? '/student/dashboard/' : '/'), color: brand.blue },
  ];

  const logout = () => Alert.alert('Sign out?', '', [{ text: 'Cancel', style: 'cancel' }, { text: 'Sign out', style: 'destructive', onPress: async () => {
    try { await api.post('/auth/logout/'); } catch { /* ignore */ }
    await signOut(); qc.clear();
  } }]);

  return (
    <Screen>
      {token ? (
        <Card style={{ backgroundColor: brand.navy, borderColor: brand.navy }}>
          <Row>
            <Avatar name={user?.full_name} size={54} />
            <View style={{ flex: 1 }}>
              <Text style={{ color: '#fff', fontWeight: '800', fontSize: 18 }}>{user?.full_name ?? 'Student'}</Text>
              <Text style={{ color: '#94a3b8', fontSize: 12 }}>{user?.email}</Text>
              <Row gap={6} style={{ marginTop: 6 }}>
                {!!user?.student_id && <Badge text={user.student_id} tone="blue" />}
                {!!user?.level && <Badge text={user.level} />}
                {user?.is_staff && <Badge text="Staff" tone="violet" />}
              </Row>
            </View>
          </Row>
          {user?.is_staff && <Button title="Admin panel (web)" small kind="secondary" style={{ marginTop: 12, alignSelf: 'flex-start' }} onPress={() => openWeb('/administration/dashboard/')} />}
        </Card>
      ) : (
        <Card>
          <H1>You're browsing as a guest</H1>
          <P muted style={{ marginTop: 6 }}>Run code, draw diagrams, read the community and download free papers without an account. Sign in to sit exams, join live classes and save your work.</P>
          <Row style={{ marginTop: 14 }}>
            <Button title="Sign in" onPress={() => router.push('/(auth)/login')} />
            <Button title="Create account" kind="secondary" onPress={() => router.push('/(auth)/register')} />
          </Row>
        </Card>
      )}

      <Card padded={false} style={{ marginTop: 16 }}>
        {items.map(({ icon: Icon, label, sub, go, color, auth }, i) => (
          <Pressable key={label} onPress={() => (auth && !token ? router.push('/(auth)/login') : go())}
            style={({ pressed }) => ({ flexDirection: 'row', alignItems: 'center', gap: 12, padding: 14, borderTopWidth: i ? 1 : 0, borderTopColor: t.line, opacity: pressed ? 0.7 : 1 })}>
            <View style={{ width: 38, height: 38, borderRadius: 11, backgroundColor: color + '22', alignItems: 'center', justifyContent: 'center' }}><Icon color={color} size={19} /></View>
            <View style={{ flex: 1 }}>
              <Text style={{ color: t.ink, fontWeight: '700' }}>{label}</Text>
              <Text style={{ color: t.muted, fontSize: 12 }}>{sub}{auth && !token ? ' · sign in' : ''}</Text>
            </View>
            <ChevronRight color={t.muted} size={18} />
          </Pressable>
        ))}
      </Card>

      <Card style={{ marginTop: 16 }}>
        <Text style={{ color: t.ink, fontWeight: '800' }}>Need help or private lessons?</Text>
        <Row style={{ marginTop: 10 }}>
          <Button title="WhatsApp" small kind="success" icon={<MessageCircle color="#fff" size={15} />} onPress={() => openUrl(WHATSAPP)} />
          <Button title={PHONE} small kind="secondary" icon={<Phone color={t.ink} size={15} />} onPress={() => openUrl(`tel:${PHONE}`)} />
        </Row>
      </Card>

      {token && <Button title="Sign out" kind="ghost" icon={<LogOut color={brand.red} size={16} />} style={{ marginTop: 16 }} onPress={logout} />}
      <P muted style={{ textAlign: 'center', marginTop: 12, fontSize: 12 }}>Bluewave Academy v{Constants.expoConfig?.version ?? '3'} · Harare, Zimbabwe</P>
    </Screen>
  );
}
