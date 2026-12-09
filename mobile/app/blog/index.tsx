import { Image, RefreshControl, Text, View } from 'react-native';
import { useRouter } from 'expo-router';
import { useQuery } from '@tanstack/react-query';
import { api } from '../../lib/api';
import { timeAgo } from '../../lib/format';
import { brand, useTheme } from '../../lib/theme';
import { Badge, Card, ErrorBox, Header, Loading, P, Screen } from '../../components/ui';

export default function Blog() {
  const t = useTheme();
  const router = useRouter();
  const q = useQuery({ queryKey: ['blog'], queryFn: () => api.get('/blog/') });
  return (
    <Screen padded={false} refreshControl={<RefreshControl refreshing={q.isRefetching} onRefresh={() => q.refetch()} tintColor={brand.blue} />}>
      <Header title="Blog" back />
      <View style={{ padding: 16 }}>
        {q.isLoading && <Loading />}
        {q.error && <ErrorBox error={q.error} onRetry={() => q.refetch()} />}
        {q.data?.results.map((b: any) => (
          <Card key={b.slug} padded={false} style={{ marginBottom: 12, overflow: 'hidden' }} onPress={() => router.push(`/blog/${b.slug}`)}>
            {b.image && <Image source={{ uri: b.image }} style={{ width: '100%', height: 160 }} />}
            <View style={{ padding: 14 }}>
              <Badge text={b.category || 'Article'} />
              <Text style={{ color: t.ink, fontWeight: '800', fontSize: 16, marginTop: 6 }}>{b.title}</Text>
              <P muted numberOfLines={2} style={{ marginTop: 4 }}>{b.excerpt.replace(/<[^>]+>/g, '')}</P>
              <P muted style={{ fontSize: 11, marginTop: 6 }}>{timeAgo(b.date)}</P>
            </View>
          </Card>
        ))}
      </View>
    </Screen>
  );
}
