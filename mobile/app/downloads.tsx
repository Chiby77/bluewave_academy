import { useState } from 'react';
import { Alert, FlatList, Pressable, RefreshControl, ScrollView, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter } from 'expo-router';
import { useInfiniteQuery } from '@tanstack/react-query';
import { Download, ExternalLink, Lock, Star } from 'lucide-react-native';
import { api, qs } from '../lib/api';
import { useAuth } from '../lib/auth';
import { openUrl } from '../lib/web';
import { brand, useTheme } from '../lib/theme';
import { Badge, Card, Chip, Empty, ErrorBox, Field, Header, Loading, P, Row, SectionTitle } from '../components/ui';

const EXT_COLORS: Record<string, string> = { pdf: '#DC2626', doc: '#2563EB', docx: '#2563EB', ppt: '#EA580C', pptx: '#EA580C', zip: '#7C3AED', xls: '#16A34A', xlsx: '#16A34A' };

export default function Downloads() {
  const t = useTheme();
  const router = useRouter();
  const { token } = useAuth();
  const [search, setSearch] = useState('');
  const [cat, setCat] = useState('');
  const [mathTab, setMathTab] = useState<'paper1' | 'paper2'>('paper1');
  const q = useInfiniteQuery({
    queryKey: ['downloads', search, cat], initialPageParam: 1,
    queryFn: ({ pageParam }) => api.get(`/downloads/${qs({ q: search, category: cat, page: pageParam as number })}`),
    getNextPageParam: (last: any) => (last.has_next ? last.page + 1 : undefined),
  });
  const first = q.data?.pages[0];
  const items = q.data?.pages.flatMap((p: any) => p.results) ?? [];

  const needLogin = () => Alert.alert('Sign in (free) to download', 'This file is for members.', [{ text: 'Later' }, { text: 'Sign in', onPress: () => router.push('/(auth)/login') }]);
  const open = async (path: string, locked: boolean) => {
    if (locked && !token) return needLogin();
    try { const r = await api.post(path); openUrl(r.url); } catch (e: any) { e.status === 401 ? needLogin() : Alert.alert('Download failed', e.message); }
  };

  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: t.bg }} edges={['top']}>
      <Header title="Downloads" subtitle="Past papers, notes, books & practicals" back />
      <FlatList
        data={items}
        keyExtractor={(r: any) => String(r.id)}
        contentContainerStyle={{ padding: 16, paddingBottom: 40 }}
        refreshControl={<RefreshControl refreshing={q.isRefetching} onRefresh={() => q.refetch()} tintColor={brand.blue} />}
        onEndReached={() => q.hasNextPage && !q.isFetchingNextPage && q.fetchNextPage()}
        ListHeaderComponent={
          <View>
            <Field placeholder="Search: 2023 paper 2, normalisation, VB.NET…" value={search} onChangeText={setSearch} returnKeyType="search" />
            <ScrollView horizontal showsHorizontalScrollIndicator={false} style={{ marginBottom: 12 }}>
              <Chip label="All" active={!cat} onPress={() => setCat('')} />
              {(first?.categories ?? []).map((c: any) => <Chip key={c.key} label={`${c.label} ${c.count}`} active={cat === c.key} onPress={() => setCat(c.key)} />)}
            </ScrollView>
            {q.isLoading && <Loading />}
            {q.error && <ErrorBox error={q.error} onRetry={() => q.refetch()} />}
            {!!first?.papers?.length && (
              <>
                <SectionTitle title="⭐ ZIMSEC examination papers" />
                {first.papers.map((p: any) => (
                  <Card key={`p${p.id}`} style={{ marginBottom: 8 }} onPress={() => open(`/papers/${p.id}/link/`, !p.public)}>
                    <Row>
                      <View style={{ width: 40, height: 46, borderRadius: 8, backgroundColor: '#DC2626', alignItems: 'center', justifyContent: 'center' }}><Text style={{ color: '#fff', fontWeight: '800', fontSize: 10 }}>PDF</Text></View>
                      <View style={{ flex: 1 }}>
                        <Text style={{ color: t.ink, fontWeight: '700' }} numberOfLines={2}>{p.title}{p.paper ? ` · ${p.paper}` : ''}</Text>
                        <Row gap={6} style={{ marginTop: 4 }}>{p.year && <Badge text={String(p.year)} />}<Badge text={p.category} tone="amber" /></Row>
                      </View>
                      {!p.public && !token ? <Lock color={t.muted} size={18} /> : <Download color={brand.blue} size={18} />}
                    </Row>
                  </Card>
                ))}
                <SectionTitle title="All resources" />
              </>
            )}
          </View>
        }
        ListEmptyComponent={!q.isLoading ? <Empty title="No files match" text="Try another search or category." /> : null}
        renderItem={({ item: r }: any) => (
          <Card style={{ marginBottom: 8 }} onPress={() => open(`/downloads/${r.id}/link/`, r.requires_login)}>
            <Row style={{ alignItems: 'flex-start' }}>
              <View style={{ width: 40, height: 46, borderRadius: 8, backgroundColor: EXT_COLORS[r.ext] ?? '#475569', alignItems: 'center', justifyContent: 'center' }}>
                <Text style={{ color: '#fff', fontWeight: '800', fontSize: 10 }}>{(r.ext || 'file').toUpperCase()}</Text>
              </View>
              <View style={{ flex: 1 }}>
                <Text style={{ color: t.ink, fontWeight: '700' }} numberOfLines={2}>{r.featured ? '★ ' : ''}{r.title}</Text>
                <Row gap={6} style={{ marginTop: 4, flexWrap: 'wrap' }}>
                  <Badge text={r.category} tone="blue" />{!!r.year && <Badge text={String(r.year)} />}{!!r.level && <Badge text={r.level} />}
                </Row>
                <P muted style={{ fontSize: 12, marginTop: 4 }}>{r.size} · {r.downloads} downloads</P>
              </View>
              {r.requires_login && !token ? <Lock color={t.muted} size={18} /> : <Download color={brand.blue} size={18} />}
            </Row>
          </Card>
        )}
        ListFooterComponent={
          <View>
            {q.isFetchingNextPage && <Loading />}
            {!!first?.math && !cat && !search && (
              <>
                <SectionTitle title="Pure Mathematics past papers" />
                <Row gap={0} style={{ marginBottom: 8 }}>
                  <Chip label="Paper 1" active={mathTab === 'paper1'} onPress={() => setMathTab('paper1')} />
                  <Chip label="Paper 2" active={mathTab === 'paper2'} onPress={() => setMathTab('paper2')} />
                </Row>
                <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
                  {first.math[mathTab].map((m: any) => (
                    <Pressable key={m.url} onPress={() => openUrl(m.url)} style={{ width: '48%' }}>
                      <Card><Text style={{ color: t.ink, fontWeight: '700', fontSize: 13 }}>{m.label}</Text><Row gap={4} style={{ marginTop: 4 }}><ExternalLink color={brand.blue} size={12} /><P muted style={{ fontSize: 11 }}>Open</P></Row></Card>
                    </Pressable>
                  ))}
                </View>
              </>
            )}
            {!!first?.links?.length && !cat && !search && (
              <>
                <SectionTitle title="Free learning links" />
                {first.links.map((l: any) => (
                  <Card key={l.url} style={{ marginBottom: 8 }} onPress={() => openUrl(l.url)}>
                    <Row><Star color={brand.amber} size={16} /><View style={{ flex: 1 }}><Text style={{ color: t.ink, fontWeight: '700' }}>{l.title}</Text><P muted style={{ fontSize: 12 }}>{l.note}</P></View></Row>
                  </Card>
                ))}
              </>
            )}
          </View>
        }
      />
    </SafeAreaView>
  );
}
