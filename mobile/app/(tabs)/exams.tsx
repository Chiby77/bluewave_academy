import { useState } from 'react';
import { FlatList, RefreshControl, ScrollView, Text, View } from 'react-native';
import { useRouter } from 'expo-router';
import { useQuery } from '@tanstack/react-query';
import { Clock, FileText, Lock } from 'lucide-react-native';
import { api, qs } from '../../lib/api';
import { useAuth } from '../../lib/auth';
import { brand, useTheme } from '../../lib/theme';
import { Badge, Button, Card, Chip, Empty, ErrorBox, Field, Header, Loading, P, Progress, Row } from '../../components/ui';
import { SafeAreaView } from 'react-native-safe-area-context';

export default function Exams() {
  const t = useTheme();
  const router = useRouter();
  const { token } = useAuth();
  const [type, setType] = useState('');
  const [search, setSearch] = useState('');
  const q = useQuery({ queryKey: ['exams', type, search, !!token], queryFn: () => api.get(`/exams/${qs({ type, q: search })}`) });
  const types = q.data?.types ?? [];

  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: t.bg }} edges={['top']}>
      <Header title="Exams & Tests" subtitle="Timed exams, class tests, quizzes and practice papers"
        right={token ? <Button title="Results" small kind="secondary" onPress={() => router.push('/results')} /> : undefined} />
      <FlatList
        data={q.data?.results ?? []}
        keyExtractor={(e: any) => String(e.id)}
        contentContainerStyle={{ padding: 16, paddingBottom: 40 }}
        refreshControl={<RefreshControl refreshing={q.isRefetching} onRefresh={() => q.refetch()} tintColor={brand.blue} />}
        ListHeaderComponent={
          <View>
            <Field placeholder="Search papers…" value={search} onChangeText={setSearch} returnKeyType="search" />
            <ScrollView horizontal showsHorizontalScrollIndicator={false} style={{ marginBottom: 14 }}>
              <Chip label="All" active={!type} onPress={() => setType('')} />
              {types.map((x: any) => <Chip key={x.key} label={x.label.split(' (')[0]} active={type === x.key} onPress={() => setType(x.key)} />)}
            </ScrollView>
            {!token && (
              <Card style={{ marginBottom: 14, backgroundColor: t.blueSoft, borderColor: 'transparent' }}>
                <Row><Lock color={brand.blue} size={18} /><P style={{ flex: 1 }}>Browse freely. Sign in to sit a paper and get instant marks.</P></Row>
              </Card>
            )}
            {q.isLoading && <Loading />}
            {q.error && <ErrorBox error={q.error} onRetry={() => q.refetch()} />}
          </View>
        }
        ListEmptyComponent={!q.isLoading ? <Empty icon={<FileText color={t.muted} size={36} />} title="No papers open right now" text="New exams appear here as soon as they open." /> : null}
        renderItem={({ item: e }: any) => (
          <Card style={{ marginBottom: 12 }} onPress={() => router.push(`/exams/${e.id}`)}>
            <Row gap={6} style={{ flexWrap: 'wrap' }}>
              <Badge text={e.type_label.split(' (')[0]} tone={e.practice ? 'green' : e.type === 'quiz' ? 'violet' : 'blue'} />
              {e.in_progress ? <Badge text="In progress" tone="amber" /> : null}
              {e.has_code ? <Badge text="🔒 code" /> : null}
            </Row>
            <Text style={{ color: t.ink, fontSize: 16, fontWeight: '800', marginTop: 8 }}>{e.title}</Text>
            <Row gap={12} style={{ marginTop: 6 }}>
              <P muted style={{ fontSize: 12 }}>{e.question_count} Qs</P>
              <Row gap={4}><Clock color={t.muted} size={12} /><P muted style={{ fontSize: 12 }}>{e.practice ? 'untimed' : `${e.duration_minutes} min`}</P></Row>
              <P muted style={{ fontSize: 12 }}>{e.total_marks} marks</P>
            </Row>
            <P muted style={{ fontSize: 12, marginTop: 2 }}>Closes {new Date(e.end_date).toLocaleString()}</P>
            {e.best != null && (
              <View style={{ marginTop: 10 }}>
                <Row style={{ justifyContent: 'space-between', marginBottom: 4 }}><P muted style={{ fontSize: 12 }}>Best</P><P style={{ fontSize: 12, fontWeight: '700' }}>{Math.round(e.best)}%</P></Row>
                <Progress value={e.best} />
              </View>
            )}
            {e.attempts_allowed !== undefined && (
              <P muted style={{ fontSize: 12, marginTop: 8 }}>
                {e.attempts_allowed === null ? 'Unlimited attempts' : `${e.attempts_used}/${e.attempts_allowed} attempts used`}
              </P>
            )}
          </Card>
        )}
      />
    </SafeAreaView>
  );
}
