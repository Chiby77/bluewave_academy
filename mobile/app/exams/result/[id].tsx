import { Text, View } from 'react-native';
import { useLocalSearchParams, useRouter } from 'expo-router';
import { useQuery } from '@tanstack/react-query';
import { Bot, Lock, RotateCcw } from 'lucide-react-native';
import { api } from '../../../lib/api';
import { brand, mono, useTheme } from '../../../lib/theme';
import { Badge, Button, Card, ErrorBox, H2, Header, Loading, Markdown, P, Progress, Row, Screen, SectionTitle } from '../../../components/ui';

export default function Result() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const t = useTheme();
  const router = useRouter();
  const q = useQuery({
    queryKey: ['result', id], queryFn: () => api.get(`/attempts/${id}/result/`),
    refetchInterval: (query) => (query.state.data?.status === 'grading' || query.state.data?.status === 'submitted' ? 4000 : false),
  });
  const r = q.data;

  return (
    <Screen padded={false}>
      <Header title="Result" subtitle={r?.exam?.title} back />
      <View style={{ padding: 16 }}>
        {q.isLoading && <Loading label="Marking your paper…" />}
        {q.error && <ErrorBox error={q.error} onRetry={() => q.refetch()} />}
        {r?.status === 'grading' && <Loading label="Marking written and code answers…" />}
        {r?.hidden && (
          <Card style={{ alignItems: 'center', padding: 24 }}>
            <Lock color={brand.blue} size={30} />
            <H2 style={{ marginTop: 10, textAlign: 'center' }}>Submitted — results not released yet</H2>
            <P muted style={{ textAlign: 'center', marginTop: 6 }}>You'll get a notification as soon as your instructor releases them.</P>
          </Card>
        )}
        {r && r.hidden === false && (
          <>
            <Card style={{ backgroundColor: brand.navy, borderColor: brand.navy, alignItems: 'center', paddingVertical: 22 }}>
              <View style={{ width: 120, height: 120, borderRadius: 60, borderWidth: 10, borderColor: r.passed ? '#22c55e' : '#f87171', alignItems: 'center', justifyContent: 'center' }}>
                <Text style={{ color: '#fff', fontSize: 30, fontWeight: '800' }}>{Math.round(r.percentage)}%</Text>
                <Text style={{ color: '#94a3b8', fontSize: 12 }}>{r.score} / {r.exam.total_marks}</Text>
              </View>
              <Row style={{ marginTop: 14 }} gap={6}>
                <Badge text={r.passed ? '🏆 Passed' : 'Not yet passed'} tone={r.passed ? 'green' : 'red'} />
                {r.auto_submitted && <Badge text="Auto-submitted" tone="amber" />}
              </Row>
              <Text style={{ color: '#cbd5e1', marginTop: 10, textAlign: 'center' }}>
                Attempt {r.attempt_number}{r.time_taken_minutes != null ? ` · ${r.time_taken_minutes} min` : ''}{r.rank ? ` · #${r.rank} of ${r.cohort} in class` : ''}
              </Text>
            </Card>

            <Row style={{ marginTop: 12 }}>
              {r.can_retake && <Button title="Try again" icon={<RotateCcw color="#fff" size={16} />} onPress={() => router.replace(`/exams/${r.exam.id}`)} style={{ flex: 1 }} />}
              <Button title="Revise with AI" kind="secondary" icon={<Bot color={t.ink} size={16} />} onPress={() => router.push({ pathname: '/tutor', params: { topic: r.exam.title } })} style={{ flex: 1 }} />
            </Row>

            {!!r.topics?.length && (
              <>
                <SectionTitle title="Strengths & gaps" />
                <Card>
                  {r.topics.map((tp: any) => (
                    <View key={tp.topic} style={{ marginBottom: 10 }}>
                      <Row style={{ justifyContent: 'space-between', marginBottom: 4 }}><P style={{ flex: 1 }} numberOfLines={1}>{tp.topic}</P><Text style={{ color: t.ink, fontWeight: '800' }}>{tp.pct}%</Text></Row>
                      <Progress value={tp.pct} color={tp.pct < 50 ? brand.red : tp.pct < 75 ? brand.amber : brand.green} />
                    </View>
                  ))}
                </Card>
              </>
            )}

            <SectionTitle title="Question by question" />
            {!r.reveal && <P muted style={{ marginBottom: 8, fontSize: 12 }}>Correct answers are hidden by your instructor.</P>}
            {r.questions.map((x: any) => (
              <Card key={x.number} style={{ marginBottom: 10, borderLeftWidth: 4, borderLeftColor: x.unanswered ? t.muted : x.is_correct ? brand.green : x.partial ? brand.amber : brand.red }}>
                <Row style={{ justifyContent: 'space-between', marginBottom: 6 }}>
                  <Row gap={6}><Text style={{ color: t.ink, fontWeight: '800' }}>Q{x.number}</Text><Badge text={x.type_label} /></Row>
                  <Text style={{ color: t.ink, fontWeight: '800' }}>{x.earned} / {x.marks}</Text>
                </Row>
                <Markdown text={x.text} />
                <View style={{ backgroundColor: t.surface2, borderRadius: 10, padding: 10, marginTop: 4 }}>
                  <Text style={{ color: t.muted, fontSize: 11, fontWeight: '800' }}>YOUR ANSWER</Text>
                  {x.unanswered ? <P muted>Not answered</P> : x.type === 'code' ? <Text style={{ color: t.ink, fontFamily: mono, fontSize: 12 }}>{x.given}</Text> : <Markdown text={x.given} />}
                </View>
                {r.reveal && !!x.correct && (
                  <View style={{ backgroundColor: t.greenSoft, borderRadius: 10, padding: 10, marginTop: 6 }}>
                    <Text style={{ color: brand.green, fontSize: 11, fontWeight: '800' }}>{['essay', 'short_answer', 'code'].includes(x.type) ? 'MODEL ANSWER' : 'CORRECT ANSWER'}</Text>
                    {x.type === 'code' ? <Text style={{ color: t.ink, fontFamily: mono, fontSize: 12 }}>{x.correct}</Text> : <Markdown text={x.correct} />}
                  </View>
                )}
                {!!x.tests?.length && x.tests.map((ts: any, i: number) => (
                  <Text key={i} style={{ color: ts.passed ? brand.green : brand.red, fontFamily: mono, fontSize: 12, marginTop: 4 }}>
                    {ts.passed ? '✔' : '✘'} Example {i + 1}{!ts.passed && ts.expected ? ` — expected ${ts.expected.slice(0, 40)}, got ${(ts.actual || '(none)').slice(0, 40)}` : ''}
                  </Text>
                ))}
                {!!x.hidden_tests?.length && <P muted style={{ fontSize: 12, marginTop: 4 }}>Hidden tests: {x.hidden_tests.map((p: boolean) => (p ? '✔' : '✘')).join(' ')}</P>}
                {!!x.feedback && (
                  <View style={{ backgroundColor: t.blueSoft, borderRadius: 10, padding: 10, marginTop: 6 }}>
                    <Text style={{ color: brand.blue, fontSize: 11, fontWeight: '800', marginBottom: 2 }}>AI FEEDBACK</Text>
                    <Markdown text={x.feedback} />
                  </View>
                )}
                {!!x.explanation && <View style={{ marginTop: 6 }}><Markdown text={`**Explanation:** ${x.explanation}`} /></View>}
              </Card>
            ))}
          </>
        )}
      </View>
    </Screen>
  );
}
