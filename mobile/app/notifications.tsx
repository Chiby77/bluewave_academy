import { useEffect } from 'react';
import { RefreshControl, Text, View } from 'react-native';
import { useQuery } from '@tanstack/react-query';
import { Bell } from 'lucide-react-native';
import { api } from '../lib/api';
import { useAuth } from '../lib/auth';
import { timeAgo } from '../lib/format';
import { openWeb } from '../lib/web';
import { brand, useTheme } from '../lib/theme';
import { Card, Empty, Header, Loading, P, Screen, SignInPrompt } from '../components/ui';

export default function Notifications() {
  const t = useTheme();
  const { token } = useAuth();
  const q = useQuery({ queryKey: ['notifications'], queryFn: () => api.get('/notifications/'), enabled: !!token });
  useEffect(() => { if (q.data) api.post('/notifications/read-all/').catch(() => undefined); }, [q.data]);
  return (
    <Screen padded={false} refreshControl={<RefreshControl refreshing={q.isRefetching} onRefresh={() => q.refetch()} tintColor={brand.blue} />}>
      <Header title="Notifications" back />
      <View style={{ padding: 16 }}>
        {!token ? <SignInPrompt /> : q.isLoading ? <Loading /> : !(q.data?.results ?? []).length ? (
          <Empty icon={<Bell color={t.muted} size={34} />} title="You're all caught up" />
        ) : q.data.results.map((n: any) => (
          <Card key={n.id} style={{ marginBottom: 8, backgroundColor: n.read ? t.surface : t.blueSoft }} onPress={n.url ? () => openWeb(n.url) : undefined}>
            <Text style={{ color: t.ink, fontWeight: '800' }}>{n.title}</Text>
            <P style={{ marginTop: 2 }}>{n.message}</P>
            <P muted style={{ fontSize: 11, marginTop: 4 }}>{timeAgo(n.date)}</P>
          </Card>
        ))}
      </View>
    </Screen>
  );
}
