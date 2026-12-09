import { useState } from 'react';
import { FlatList, RefreshControl, ScrollView, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter } from 'expo-router';
import { useInfiniteQuery } from '@tanstack/react-query';
import { CheckCircle2, MessageCircle, Pin, Plus } from 'lucide-react-native';
import { api, qs } from '../../lib/api';
import { useAuth } from '../../lib/auth';
import { timeAgo } from '../../lib/format';
import { brand, useTheme } from '../../lib/theme';
import { Badge, Button, Card, Chip, Empty, ErrorBox, Field, Header, Loading, P, Row } from '../../components/ui';

const CATS = [['', 'All'], ['question', 'Questions'], ['discussion', 'Discussion'], ['showcase', 'Showcase'], ['resources', 'Resources'], ['exams', 'Exams'], ['careers', 'Careers']];

export default function Community() {
  const t = useTheme();
  const router = useRouter();
  const { token } = useAuth();
  const [cat, setCat] = useState('');
  const [sort, setSort] = useState('active');
  const [search, setSearch] = useState('');
  const q = useInfiniteQuery({
    queryKey: ['community', cat, sort, search],
    initialPageParam: 1,
    queryFn: ({ pageParam }) => api.get(`/community/${qs({ category: cat, sort, q: search, page: pageParam as number })}`),
    getNextPageParam: (last: any) => (last.has_next ? last.page + 1 : undefined),
  });
  const items = q.data?.pages.flatMap((p: any) => p.results) ?? [];

  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: t.bg }} edges={['top']}>
      <Header title="Community" subtitle="Ask, answer and share with other CS students"
        right={<Button title="Ask" small icon={<Plus color="#fff" size={16} />} onPress={() => (token ? router.push('/community/new') : router.push('/(auth)/login'))} />} />
      <FlatList
        data={items}
        keyExtractor={(p: any) => p.slug}
        contentContainerStyle={{ padding: 16, paddingBottom: 40 }}
        refreshControl={<RefreshControl refreshing={q.isRefetching} onRefresh={() => q.refetch()} tintColor={brand.blue} />}
        onEndReached={() => q.hasNextPage && !q.isFetchingNextPage && q.fetchNextPage()}
        onEndReachedThreshold={0.4}
        ListHeaderComponent={
          <View>
            <Field placeholder="Search questions, code, tags…" value={search} onChangeText={setSearch} returnKeyType="search" />
            <ScrollView horizontal showsHorizontalScrollIndicator={false} style={{ marginBottom: 10 }}>
              {CATS.map(([k, l]) => <Chip key={k} label={l} active={cat === k} onPress={() => setCat(k)} />)}
            </ScrollView>
            <Row gap={0} style={{ marginBottom: 12 }}>
              {[['active', 'Active'], ['new', 'Newest'], ['top', 'Top']].map(([k, l]) => <Chip key={k} label={l} active={sort === k} onPress={() => setSort(k)} />)}
            </Row>
            {q.isLoading && <Loading />}
            {q.error && <ErrorBox error={q.error} onRetry={() => q.refetch()} />}
          </View>
        }
        ListEmptyComponent={!q.isLoading ? <Empty icon={<MessageCircle color={t.muted} size={34} />} title="Nothing here yet" text="Be the first to start a discussion." /> : null}
        ListFooterComponent={q.isFetchingNextPage ? <Loading /> : null}
        renderItem={({ item: p }: any) => (
          <Card style={{ marginBottom: 10 }} onPress={() => router.push(`/community/${p.slug}`)}>
            <Row gap={6} style={{ flexWrap: 'wrap', marginBottom: 6 }}>
              {p.pinned && <Pin color={brand.amber} size={14} />}
              <Badge text={p.category} />
              {p.solved && <Badge text="Solved" tone="green" />}
              {p.tags.slice(0, 3).map((tg: string) => <Badge key={tg} text={`#${tg}`} tone="blue" />)}
            </Row>
            <Text style={{ color: t.ink, fontWeight: '800', fontSize: 15 }} numberOfLines={2}>{p.title}</Text>
            <P muted numberOfLines={2} style={{ marginTop: 4, fontSize: 13 }}>{p.excerpt}</P>
            <Row gap={12} style={{ marginTop: 8 }}>
              <P muted style={{ fontSize: 12 }}>▲ {p.score}</P>
              <Row gap={4}><MessageCircle color={t.muted} size={13} /><P muted style={{ fontSize: 12 }}>{p.replies ?? 0}</P></Row>
              {p.solved && <CheckCircle2 color={brand.green} size={13} />}
              <P muted style={{ fontSize: 12, flex: 1 }} numberOfLines={1}>{p.author} · {timeAgo(p.last_activity)}</P>
            </Row>
          </Card>
        )}
      />
    </SafeAreaView>
  );
}
