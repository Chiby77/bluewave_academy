import { useState } from 'react';
import { Alert, KeyboardAvoidingView, Platform, Pressable, ScrollView, Share, Text, TextInput, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useLocalSearchParams, useRouter } from 'expo-router';
import { useQuery } from '@tanstack/react-query';
import { Bot, CheckCircle2, ChevronDown, ChevronUp, Send, Share2 } from 'lucide-react-native';
import { api } from '../../lib/api';
import { useAuth } from '../../lib/auth';
import { timeAgo } from '../../lib/format';
import { brand, useTheme } from '../../lib/theme';
import { Avatar, Badge, Button, Card, CodeBlock, ErrorBox, Header, IconButton, Loading, Markdown, P, Row } from '../../components/ui';

export default function Post() {
  const { slug } = useLocalSearchParams<{ slug: string }>();
  const t = useTheme();
  const router = useRouter();
  const { token } = useAuth();
  const q = useQuery({ queryKey: ['post', slug, !!token], queryFn: () => api.get(`/community/${slug}/`) });
  const p = q.data;
  const [reply, setReply] = useState('');
  const [busy, setBusy] = useState(false);
  const [aiBusy, setAiBusy] = useState(false);

  const needLogin = () => Alert.alert('Sign in to take part', 'Reading is free — answering and voting need an account.', [
    { text: 'Later' }, { text: 'Sign in', onPress: () => router.push('/(auth)/login') }]);

  const vote = async (kind: 'post' | 'reply', id: number, value: number) => {
    if (!token) return needLogin();
    try { await api.post('/community/vote/', { kind, id, value }); q.refetch(); } catch (e: any) { Alert.alert(e.message); }
  };
  const send = async () => {
    if (!token) return needLogin();
    setBusy(true);
    try { await api.post(`/community/${slug}/reply/`, { body: reply }); setReply(''); q.refetch(); } catch (e: any) { Alert.alert('Could not reply', e.message); }
    setBusy(false);
  };
  const askAi = async () => {
    if (!token) return needLogin();
    setAiBusy(true);
    try { await api.post(`/community/${slug}/ai/`); q.refetch(); } catch (e: any) { Alert.alert(e.message); }
    setAiBusy(false);
  };
  const accept = async (id: number) => { try { await api.post(`/community/reply/${id}/accept/`); q.refetch(); } catch (e: any) { Alert.alert(e.message); } };

  const Votes = ({ kind, id, score, mine }: { kind: 'post' | 'reply'; id: number; score: number; mine: number }) => (
    <View style={{ alignItems: 'center', width: 40 }}>
      <Pressable onPress={() => vote(kind, id, 1)} hitSlop={6}><ChevronUp color={mine === 1 ? brand.blue : t.muted} size={24} /></Pressable>
      <Text style={{ color: t.ink, fontWeight: '800' }}>{score}</Text>
      <Pressable onPress={() => vote(kind, id, -1)} hitSlop={6}><ChevronDown color={mine === -1 ? brand.blue : t.muted} size={24} /></Pressable>
    </View>
  );

  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: t.bg }} edges={['top', 'bottom']}>
      <Header title="Discussion" back right={p ? <IconButton icon={<Share2 color={t.ink} size={20} />} onPress={() => Share.share({ message: `${p.title} — ${p.url}` })} /> : undefined} />
      <KeyboardAvoidingView style={{ flex: 1 }} behavior={Platform.OS === 'ios' ? 'padding' : undefined}>
        <ScrollView contentContainerStyle={{ padding: 16, paddingBottom: 30 }}>
          {q.isLoading && <Loading />}
          {q.error && <ErrorBox error={q.error} onRetry={() => q.refetch()} />}
          {p && (
            <>
              <Card>
                <Row gap={6} style={{ flexWrap: 'wrap', marginBottom: 8 }}>
                  <Badge text={p.category} />{p.solved && <Badge text="Solved" tone="green" />}{p.locked && <Badge text="Locked" tone="amber" />}
                  {p.tags.map((tg: string) => <Badge key={tg} text={`#${tg}`} tone="blue" />)}
                </Row>
                <Text style={{ color: t.ink, fontSize: 20, fontWeight: '800', letterSpacing: -0.3 }}>{p.title}</Text>
                <Row style={{ marginVertical: 10 }}><Avatar name={p.author} size={28} /><P muted style={{ fontSize: 12 }}>{p.author} · {timeAgo(p.created_at)} · {p.views} views</P></Row>
                <Row style={{ alignItems: 'flex-start' }}>
                  <Votes kind="post" id={p.id} score={p.score} mine={p.my_vote} />
                  <View style={{ flex: 1 }}>
                    <Markdown text={p.body} />
                    {!!p.code && <CodeBlock code={p.code} lang={p.code_language} />}
                  </View>
                </Row>
              </Card>

              <Row style={{ justifyContent: 'space-between', marginTop: 20, marginBottom: 10 }}>
                <Text style={{ color: t.ink, fontWeight: '800', fontSize: 16 }}>{p.replies.length} repl{p.replies.length === 1 ? 'y' : 'ies'}</Text>
                {!p.has_ai && <Button title="Ask Bluewave AI" small kind="secondary" loading={aiBusy} icon={<Bot color={t.ink} size={15} />} onPress={askAi} />}
              </Row>
              {p.replies.map((r: any) => (
                <Card key={r.id} style={{ marginBottom: 10, borderLeftWidth: r.accepted || r.ai ? 3 : StyleHair, borderLeftColor: r.accepted ? brand.green : r.ai ? brand.blue : t.line, backgroundColor: r.accepted ? t.greenSoft : t.surface }}>
                  <Row style={{ marginBottom: 8 }}>
                    {r.ai ? <View style={{ width: 28, height: 28, borderRadius: 8, backgroundColor: brand.blue, alignItems: 'center', justifyContent: 'center' }}><Bot color="#fff" size={16} /></View> : <Avatar name={r.author} size={28} />}
                    <Text style={{ color: t.ink, fontWeight: '700' }}>{r.author}</Text>
                    {r.ai && <Badge text="AI" tone="blue" />}{r.tutor && <Badge text="Tutor" tone="violet" />}
                    <P muted style={{ fontSize: 12 }}>{timeAgo(r.created_at)}</P>
                  </Row>
                  <Row style={{ alignItems: 'flex-start' }}>
                    <Votes kind="reply" id={r.id} score={r.score} mine={r.my_vote} />
                    <View style={{ flex: 1 }}><Markdown text={r.body} /></View>
                  </Row>
                  {r.accepted && <Row gap={4}><CheckCircle2 color={brand.green} size={14} /><Text style={{ color: brand.green, fontWeight: '700', fontSize: 12 }}>Accepted answer</Text></Row>}
                  {p.can_accept && <Button title={r.accepted ? 'Unaccept' : 'Accept answer'} small kind="ghost" onPress={() => accept(r.id)} style={{ alignSelf: 'flex-start', marginTop: 4 }} />}
                </Card>
              ))}
            </>
          )}
        </ScrollView>
        {p && !p.locked && !token && (
          <View style={{ padding: 10, borderTopWidth: 1, borderTopColor: t.line, backgroundColor: t.surface }}>
            <Button title="Sign in to answer or vote" onPress={() => router.push('/(auth)/login')} />
          </View>
        )}
        {p && !p.locked && !!token && (
          <View style={{ flexDirection: 'row', gap: 8, padding: 10, borderTopWidth: 1, borderTopColor: t.line, backgroundColor: t.surface, alignItems: 'flex-end' }}>
            <TextInput value={reply} onChangeText={setReply} multiline placeholder="Write an answer… (``` for code)" placeholderTextColor={t.muted}
              style={{ flex: 1, maxHeight: 140, borderWidth: 1, borderColor: t.line, borderRadius: 12, paddingHorizontal: 12, paddingVertical: 10, color: t.ink, backgroundColor: t.bg }} />
            <Button title="" icon={<Send color="#fff" size={18} />} loading={busy} disabled={reply.trim().length < 2} onPress={send} />
          </View>
        )}
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}

const StyleHair = 1;
