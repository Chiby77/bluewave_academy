import { Alert, RefreshControl, Text, View } from 'react-native';
import { useRouter } from 'expo-router';
import { useQuery } from '@tanstack/react-query';
import { PlayCircle, Video } from 'lucide-react-native';
import { api } from '../lib/api';
import { useAuth } from '../lib/auth';
import { dateTime } from '../lib/format';
import { openUrl } from '../lib/web';
import { brand, useTheme } from '../lib/theme';
import { Badge, Button, Card, Empty, ErrorBox, Header, Loading, P, Row, Screen, SectionTitle, SignInPrompt } from '../components/ui';

export default function Live() {
  const t = useTheme();
  const router = useRouter();
  const { token } = useAuth();
  const q = useQuery({ queryKey: ['live'], queryFn: () => api.get('/live/'), enabled: !!token, refetchInterval: 60_000 });

  const join = async (room: string) => {
    try {
      const r = await api.post(`/live/${room}/join/`);
      await openUrl(r.url);
    } catch (e: any) { Alert.alert('Can\'t join yet', e.message); }
  };

  return (
    <Screen padded={false} refreshControl={<RefreshControl refreshing={q.isRefetching} onRefresh={() => q.refetch()} tintColor={brand.blue} />}>
      <Header title="Live classes" subtitle="Lectures, tutorials and private lessons" back />
      <View style={{ padding: 16 }}>
        {!token ? <SignInPrompt title="Sign in to join live classes" /> : (
          <>
            <Card style={{ backgroundColor: t.blueSoft, borderColor: 'transparent', marginBottom: 12 }}>
              <P>Classes open in your browser with camera, mic, screen sharing and chat — you're signed in automatically. Use headphones and good signal; on weak data, turn video off.</P>
            </Card>
            {q.isLoading && <Loading />}
            {q.error && <ErrorBox error={q.error} onRetry={() => q.refetch()} />}
            {q.data && !q.data.upcoming.length && (
              <Empty icon={<Video color={t.muted} size={34} />} title="No classes scheduled" text="You'll be notified when your instructor schedules one."
                action={<Button title="Book a private lesson" onPress={() => router.push('/lessons')} />} />
            )}
            {q.data?.upcoming.map((s: any) => (
              <Card key={s.room} style={{ marginBottom: 10 }}>
                <Row gap={6} style={{ marginBottom: 6 }}>
                  <Badge text={s.type} tone={s.type.startsWith('Private') ? 'violet' : 'blue'} />
                  {s.status === 'live' && <Badge text="● LIVE NOW" tone="red" />}
                </Row>
                <Text style={{ color: t.ink, fontWeight: '800', fontSize: 16 }}>{s.title}</Text>
                <P muted style={{ fontSize: 12, marginTop: 2 }}>{dateTime(s.start)} · {s.duration} min · {s.host}</P>
                {!!s.description && <P style={{ marginTop: 6 }} numberOfLines={3}>{s.description}</P>}
                <Button title={s.joinable || s.is_host ? (s.is_host && s.status !== 'live' ? 'Start class' : 'Join now') : 'Opens 15 min before'}
                  icon={<Video color="#fff" size={16} />} disabled={!s.joinable && !s.is_host} onPress={() => join(s.room)} style={{ marginTop: 12 }} />
              </Card>
            ))}
            {!!q.data?.recordings?.length && (
              <>
                <SectionTitle title="Recordings" />
                {q.data.recordings.map((r: any) => (
                  <Card key={r.url} style={{ marginBottom: 8 }} onPress={() => openUrl(r.url)}>
                    <Row><PlayCircle color={brand.blue} size={20} /><View style={{ flex: 1 }}><Text style={{ color: t.ink, fontWeight: '700' }}>{r.title}</Text><P muted style={{ fontSize: 12 }}>{dateTime(r.date)}</P></View></Row>
                  </Card>
                ))}
              </>
            )}
            <Button title="Request a private lesson" kind="secondary" style={{ marginTop: 16 }} onPress={() => router.push('/lessons')} />
          </>
        )}
      </View>
    </Screen>
  );
}
