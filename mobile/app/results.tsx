import { RefreshControl, Text, View } from 'react-native';
import { useRouter } from 'expo-router';
import { useQuery } from '@tanstack/react-query';
import { api } from '../lib/api';
import { useAuth } from '../lib/auth';
import { timeAgo } from '../lib/format';
import { brand, useTheme } from '../lib/theme';
import { Badge, Card, Empty, ErrorBox, Header, Loading, P, Row, Screen, SignInPrompt } from '../components/ui';

export default function Results() {
  const t = useTheme();
  const router = useRouter();
  const { token } = useAuth();
  const q = useQuery({ queryKey: ['results'], queryFn: () => api.get('/results/'), enabled: !!token });
  return (
    <Screen padded={false} refreshControl={<RefreshControl refreshing={q.isRefetching} onRefresh={() => q.refetch()} tintColor={brand.blue} />}>
      <Header title="My results" back />
      <View style={{ padding: 16 }}>
        {!token ? <SignInPrompt /> : (
          <>
            {q.isLoading && <Loading />}
            {q.error && <ErrorBox error={q.error} onRetry={() => q.refetch()} />}
            {q.data && (
              <Row style={{ marginBottom: 14 }}>
                {[['Average', q.data.avg], ['Best', q.data.best]].map(([l, v]) => (
                  <Card key={String(l)} style={{ flex: 1 }}><Text style={{ color: t.ink, fontSize: 22, fontWeight: '800' }}>{v != null ? `${Math.round(Number(v))}%` : '–'}</Text><P muted style={{ fontSize: 12 }}>{l}</P></Card>
                ))}
              </Row>
            )}
            {q.data && !q.data.results.length && <Empty title="No results yet" text="Sit your first paper to see it here." />}
            {q.data?.results.map((r: any) => (
              <Card key={r.attempt_id} style={{ marginBottom: 8 }} onPress={() => router.push(`/exams/result/${r.attempt_id}`)}>
                <Row style={{ justifyContent: 'space-between' }}>
                  <View style={{ flex: 1 }}>
                    <Text style={{ color: t.ink, fontWeight: '700' }} numberOfLines={1}>{r.title}</Text>
                    <P muted style={{ fontSize: 12 }}>Attempt {r.attempt_number} · {timeAgo(r.date)}</P>
                  </View>
                  {r.pct != null ? <Badge text={`${Math.round(r.pct)}%`} tone={r.passed ? 'green' : 'red'} /> : <Badge text={r.status === 'graded' ? 'Pending release' : 'Marking'} tone="amber" />}
                </Row>
              </Card>
            ))}
          </>
        )}
      </View>
    </Screen>
  );
}
