import { useState } from 'react';
import { Alert, Text, View } from 'react-native';
import { useLocalSearchParams, useRouter } from 'expo-router';
import { useQuery } from '@tanstack/react-query';
import { Clock, Play } from 'lucide-react-native';
import { api } from '../../lib/api';
import { useAuth } from '../../lib/auth';
import { brand, useTheme } from '../../lib/theme';
import { Badge, Button, Card, ErrorBox, Field, H1, Header, Loading, Markdown, P, Row, Screen, SignInPrompt } from '../../components/ui';

export default function ExamDetail() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const t = useTheme();
  const router = useRouter();
  const { token } = useAuth();
  const [code, setCode] = useState('');
  const q = useQuery({ queryKey: ['exam', id, !!token], queryFn: () => api.get(`/exams/${id}/`) });
  const e = q.data;
  const pol = e?.policy;

  const start = () => {
    const go = () => router.push({ pathname: '/exams/take/[id]', params: { id: String(id), code } });
    if (pol?.in_progress) return go();
    Alert.alert('Start the paper?', e.practice ? 'Practice mode — untimed.' : `The ${e.duration_minutes}-minute timer starts now and keeps running if you leave the app.`, [
      { text: 'Not yet', style: 'cancel' }, { text: 'Start', onPress: go },
    ]);
  };

  const rules: string[] = [];
  if (e) {
    rules.push('Answers save automatically — a dropped connection won\'t lose your work.');
    if (!e.practice && e.duration_minutes) rules.push('The timer keeps running if you close the app; the paper submits itself when time is up.');
    if (e.rules?.track_tabs) rules.push(`Leaving the app is recorded${e.rules.max_tab_switches ? ` — ${e.rules.max_tab_switches} times submits the paper` : ''}.`);
    if (e.rules?.negative_marking_pct) rules.push(`Wrong objective answers lose ${e.rules.negative_marking_pct}% of their marks. Blank answers lose nothing.`);
    if (e.rules?.pool) rules.push(`You get a random set of ${e.question_count} questions.`);
    if (e.rules && !e.rules.allow_back) rules.push('You cannot go back to earlier questions.');
    if (e.practice) rules.push('Practice mode: check each answer as you go.');
  }

  return (
    <Screen padded={false}>
      <Header title="Paper details" back />
      <View style={{ padding: 16 }}>
        {q.isLoading && <Loading />}
        {q.error && <ErrorBox error={q.error} onRetry={() => q.refetch()} />}
        {e && (
          <>
            <Card style={{ backgroundColor: brand.navy, borderColor: brand.navy }}>
              <Row gap={6}><Badge text={e.type_label.split(' (')[0]} tone="blue" /><Badge text={e.level} /></Row>
              <H1 style={{ color: '#fff', marginTop: 10 }}>{e.title}</H1>
              <P style={{ color: '#94a3b8', marginTop: 4 }}>{e.category}</P>
              <Row style={{ marginTop: 14 }} gap={8}>
                {[[String(e.question_count), 'questions'], [e.practice ? '∞' : `${e.duration_minutes}m`, 'time'], [String(e.total_marks), `marks · pass ${e.passing_marks}`]].map(([v, l]) => (
                  <View key={l} style={{ flex: 1, backgroundColor: 'rgba(255,255,255,0.08)', borderRadius: 12, padding: 10 }}>
                    <Text style={{ color: '#fff', fontWeight: '800', fontSize: 18 }}>{v}</Text>
                    <Text style={{ color: '#94a3b8', fontSize: 11 }}>{l}</Text>
                  </View>
                ))}
              </Row>
            </Card>

            {!!e.description && <Card style={{ marginTop: 12 }}><P>{e.description}</P></Card>}

            <Card style={{ marginTop: 12 }}>
              <Text style={{ color: t.ink, fontWeight: '800', marginBottom: 8 }}>Before you start</Text>
              {!!e.instructions && <View style={{ marginBottom: 8 }}><Markdown text={e.instructions} /></View>}
              {rules.map((r) => <P key={r} style={{ marginBottom: 6 }}>• {r}</P>)}
              <P muted style={{ fontSize: 12, marginTop: 4 }}>Closes {new Date(e.end_date).toLocaleString()}</P>
            </Card>

            <View style={{ marginTop: 16 }}>
              {!token ? (
                <SignInPrompt title="Sign in to sit this paper" text="Your answers are marked instantly and saved to your results." />
              ) : pol?.in_progress ? (
                <Button title="Resume paper" icon={<Play color="#fff" size={18} />} onPress={start} />
              ) : !pol?.classroom_ok ? (
                <ErrorBox error={{ message: 'This paper is only for students in its classroom.' }} />
              ) : pol?.can_start ? (
                <>
                  {e.has_code && <Field label="Access code" placeholder="From your instructor" value={code} onChangeText={setCode} autoCapitalize="characters" />}
                  <Button title={pol.allowed && pol.remaining !== pol.allowed ? `Start attempt ${pol.allowed - pol.remaining + 1}` : 'Start paper'}
                    icon={<Play color="#fff" size={18} />} onPress={start} />
                  <P muted style={{ textAlign: 'center', marginTop: 8, fontSize: 12 }}>
                    {pol.allowed === null ? 'Unlimited attempts' : `${pol.remaining} of ${pol.allowed} attempts left`}
                  </P>
                </>
              ) : (
                <Card>
                  <Row><Clock color={t.muted} size={18} /><P style={{ flex: 1 }}>{e.available ? "You've used all your attempts." : 'This paper is not open right now.'}</P></Row>
                  {pol?.last_finished && <Button title="View my result" kind="secondary" style={{ marginTop: 12 }} onPress={() => router.push(`/exams/result/${pol.last_finished}`)} />}
                </Card>
              )}
            </View>
          </>
        )}
      </View>
    </Screen>
  );
}
