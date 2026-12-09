import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  ActivityIndicator, Alert, AppState, BackHandler, Image, KeyboardAvoidingView, Modal, Platform, Pressable, ScrollView, Text,
  TextInput, View,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useLocalSearchParams, useRouter } from 'expo-router';
import { Check, ChevronLeft, ChevronRight, Clock, Flag, Grid3x3, Play, Send } from 'lucide-react-native';
import { api } from '../../../lib/api';
import { SITE_URL } from '../../../lib/config';
import { clock } from '../../../lib/format';
import { brand, mono, useTheme } from '../../../lib/theme';
import { Badge, Button, Card, ErrorBox, Loading, Markdown, P, Row } from '../../../components/ui';

type Q = {
  id: number; number: number; type: string; type_label: string; text: string; marks: number; topic: string; image: string | null;
  options: { key: string; text: string }[]; saved: string; blanks?: number; language?: string; starter_code?: string;
  examples?: { input: string; expected: string }[];
};

export default function TakeExam() {
  const { id, code } = useLocalSearchParams<{ id: string; code?: string }>();
  const t = useTheme();
  const router = useRouter();
  const [data, setData] = useState<any>(null);
  const [error, setError] = useState<any>(null);
  const [answers, setAnswers] = useState<Record<number, string>>({});
  const [flagged, setFlagged] = useState<number[]>([]);
  const [idx, setIdx] = useState(0);
  const [left, setLeft] = useState<number | null>(null);
  const [saveState, setSaveState] = useState<'saved' | 'saving' | 'offline'>('saved');
  const [navOpen, setNavOpen] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [runOut, setRunOut] = useState<Record<number, string>>({});
  const [feedback, setFeedback] = useState<Record<number, any>>({});
  const dirty = useRef<Set<number>>(new Set());
  const endAt = useRef<number | null>(null);
  const done = useRef(false);
  const answersRef = useRef(answers);
  answersRef.current = answers;

  // ---------- load ----------
  useEffect(() => {
    api.post(`/exams/${id}/start/`, { access_code: code || '' }).then((d) => {
      if (d.submitted) { router.replace(`/exams/result/${d.attempt_id}`); return; }
      setData(d);
      const init: Record<number, string> = {};
      d.questions.forEach((q: Q) => { init[q.id] = q.saved || (q.type === 'code' ? q.starter_code || '' : ''); });
      setAnswers(init);
      setFlagged(d.flagged || []);
      if (typeof d.seconds_remaining === 'number') { endAt.current = Date.now() + d.seconds_remaining * 1000; setLeft(d.seconds_remaining); }
    }).catch(setError);
  }, [id]);

  // ---------- autosave ----------
  const save = useCallback(async (flags?: number[]) => {
    if (!data || done.current) return;
    const ids = Array.from(dirty.current);
    if (!ids.length && !flags) return;
    dirty.current.clear();
    const payload: Record<string, string> = {};
    ids.forEach((qid) => { payload[qid] = answersRef.current[qid] ?? ''; });
    setSaveState('saving');
    try {
      const r = await api.post(`/attempts/${data.attempt_id}/save/`, { answers: payload, flagged: flags ?? undefined });
      if (r.expired) { done.current = true; Alert.alert('Time is up', 'Your paper was submitted.'); router.replace(`/exams/result/${data.attempt_id}`); return; }
      if (typeof r.seconds_remaining === 'number') endAt.current = Date.now() + r.seconds_remaining * 1000;
      setSaveState('saved');
    } catch {
      ids.forEach((qid) => dirty.current.add(qid));
      setSaveState('offline');
    }
  }, [data]);

  useEffect(() => {
    const iv = setInterval(() => { if (dirty.current.size) save(); }, 8000);
    return () => clearInterval(iv);
  }, [save]);

  const setAnswer = (qid: number, v: string) => {
    setAnswers((a) => ({ ...a, [qid]: v }));
    dirty.current.add(qid);
    setSaveState('saving');
  };

  // ---------- timer ----------
  const submit = useCallback(async (auto = false) => {
    if (!data || done.current) return;
    done.current = true;
    setSubmitting(true);
    try {
      await api.post(`/attempts/${data.attempt_id}/submit/`, { answers: answersRef.current, auto });
      router.replace(`/exams/result/${data.attempt_id}`);
    } catch (e: any) {
      done.current = false;
      setSubmitting(false);
      Alert.alert('Could not submit', `${e.message}\nYour answers are kept on this phone — try again when you're online.`);
    }
  }, [data]);

  useEffect(() => {
    const iv = setInterval(() => {
      if (endAt.current == null) return;
      const s = Math.max(0, Math.round((endAt.current - Date.now()) / 1000));
      setLeft(s);
      if (s === 0) submit(true);
    }, 1000);
    return () => clearInterval(iv);
  }, [submit]);

  // ---------- proctoring: leaving the app ----------
  useEffect(() => {
    const sub = AppState.addEventListener('change', (st) => {
      if (!data || done.current) return;
      if (st === 'background') {
        save();
        if (data.exam.track_tabs) {
          api.post(`/attempts/${data.attempt_id}/proctor/`, { kind: 'hidden', detail: 'app backgrounded' }).then((r) => {
            if (r.force_submit) submit(true);
          }).catch(() => undefined);
        }
      }
    });
    return () => sub.remove();
  }, [data, save, submit]);

  useEffect(() => {
    const sub = BackHandler.addEventListener('hardwareBackPress', () => {
      Alert.alert('Leave the paper?', 'Your answers are saved and the timer keeps running.', [
        { text: 'Stay', style: 'cancel' }, { text: 'Leave', onPress: () => { save(); router.back(); } },
      ]);
      return true;
    });
    return () => sub.remove();
  }, [save]);

  const questions: Q[] = data?.questions ?? [];
  const q = questions[idx];
  const answered = useMemo(() => questions.filter((x) => (answers[x.id] || '').trim() && !(x.type === 'code' && answers[x.id] === (x.starter_code || ''))).length, [answers, questions]);

  if (error) return <SafeAreaView style={{ flex: 1, backgroundColor: t.bg, padding: 16 }}><ErrorBox error={error} /><Button title="Back" kind="secondary" style={{ marginTop: 12 }} onPress={() => router.back()} /></SafeAreaView>;
  if (!data) return <SafeAreaView style={{ flex: 1, backgroundColor: t.bg }}><Loading label="Preparing your paper…" /></SafeAreaView>;

  const go = (i: number) => {
    if (i < 0 || i >= questions.length) return;
    if (!data.exam.allow_back && i < idx) { Alert.alert('Going back is disabled for this paper.'); return; }
    save(); setIdx(i); setNavOpen(false);
  };
  const toggleFlag = () => {
    const next = flagged.includes(q.id) ? flagged.filter((x) => x !== q.id) : [...flagged, q.id];
    setFlagged(next); save(next);
  };
  const confirmSubmit = () => {
    const blank = questions.length - answered;
    Alert.alert('Submit your paper?', `${answered} answered · ${blank} unanswered · ${flagged.length} flagged.\nYou can't change answers after submitting.`, [
      { text: 'Keep working', style: 'cancel' }, { text: 'Submit', style: 'destructive', onPress: () => { save().then(() => submit(false)); } },
    ]);
  };
  const runCode = async () => {
    setRunOut((r) => ({ ...r, [q.id]: 'Running…' }));
    try {
      const r = await api.post(`/attempts/${data.attempt_id}/run/`, { question_id: q.id, code: answers[q.id] || '' });
      if (r.unavailable) return setRunOut((o) => ({ ...o, [q.id]: r.error || 'Code execution is unavailable — your code is saved and will still be marked.' }));
      if (r.results) {
        const pass = r.results.filter((x: any) => x.passed).length;
        setRunOut((o) => ({ ...o, [q.id]: `${pass}/${r.results.length} example tests passed\n` + r.results.map((x: any, i: number) =>
          x.passed ? `✔ Test ${i + 1}` : `✘ Test ${i + 1}\n  expected: ${x.expected}\n  got:      ${x.actual || '(no output)'}${x.stderr ? `\n  ${x.stderr}` : ''}`).join('\n') }));
      } else {
        const c = r.custom || {};
        setRunOut((o) => ({ ...o, [q.id]: c.error || `${c.stdout || ''}${c.stderr || ''}${c.compile_output || ''}` || '(no output)' }));
      }
    } catch (e: any) { setRunOut((o) => ({ ...o, [q.id]: e.message })); }
  };
  const check = async () => {
    try { setFeedback((f) => ({ ...f, [q.id]: { loading: true } })); const r = await api.post(`/attempts/${data.attempt_id}/check/`, { question_id: q.id, answer: answers[q.id] || '' }); setFeedback((f) => ({ ...f, [q.id]: r })); }
    catch (e: any) { setFeedback((f) => ({ ...f, [q.id]: { error: e.message } })); }
  };

  const val = answers[q.id] ?? '';
  const timerColor = left == null ? brand.blue : left <= 60 ? brand.red : left <= 300 ? brand.amber : brand.blue;

  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: t.bg }} edges={['top', 'bottom']}>
      {/* top bar */}
      <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8, paddingHorizontal: 12, paddingVertical: 10, backgroundColor: t.surface, borderBottomWidth: 1, borderBottomColor: t.line }}>
        <Pressable onPress={() => setNavOpen(true)} hitSlop={8} style={{ padding: 6 }}><Grid3x3 color={t.ink} size={22} /></Pressable>
        <View style={{ flex: 1 }}>
          <Text style={{ color: t.ink, fontWeight: '800' }} numberOfLines={1}>{data.exam.title}</Text>
          <Text style={{ color: saveState === 'offline' ? brand.red : t.muted, fontSize: 11 }}>
            {saveState === 'saved' ? '☁ Saved' : saveState === 'saving' ? 'Saving…' : 'Offline — will retry'} · {answered}/{questions.length} answered
          </Text>
        </View>
        {left != null && (
          <View style={{ flexDirection: 'row', alignItems: 'center', gap: 4, backgroundColor: timerColor + '22', paddingHorizontal: 10, paddingVertical: 6, borderRadius: 10 }}>
            <Clock color={timerColor} size={15} /><Text style={{ color: timerColor, fontWeight: '800', fontFamily: mono }}>{clock(left)}</Text>
          </View>
        )}
        <Pressable onPress={confirmSubmit} style={{ backgroundColor: brand.blue, padding: 9, borderRadius: 10 }}><Send color="#fff" size={18} /></Pressable>
      </View>
      <View style={{ height: 3, backgroundColor: t.line }}><View style={{ height: 3, width: `${questions.length ? (answered / questions.length) * 100 : 0}%`, backgroundColor: brand.cyan }} /></View>

      <KeyboardAvoidingView style={{ flex: 1 }} behavior={Platform.OS === 'ios' ? 'padding' : undefined}>
        <ScrollView contentContainerStyle={{ padding: 16, paddingBottom: 30 }} keyboardShouldPersistTaps="handled">
          <Row style={{ justifyContent: 'space-between', marginBottom: 10 }}>
            <Row gap={6} style={{ flex: 1, flexWrap: 'wrap' }}>
              <View style={{ width: 32, height: 32, borderRadius: 10, backgroundColor: t.ink, alignItems: 'center', justifyContent: 'center' }}>
                <Text style={{ color: t.bg, fontWeight: '800' }}>{idx + 1}</Text>
              </View>
              <Badge text={q.type_label} tone="blue" />
              <Badge text={`${q.marks} mark${q.marks === 1 ? '' : 's'}`} />
              {!!q.topic && <Badge text={q.topic} tone="violet" />}
            </Row>
            <Pressable onPress={toggleFlag} hitSlop={8} style={{ padding: 6 }}>
              <Flag color={flagged.includes(q.id) ? brand.amber : t.muted} fill={flagged.includes(q.id) ? brand.amber : 'transparent'} size={20} />
            </Pressable>
          </Row>

          <Markdown text={q.text} />
          {q.image && <Image source={{ uri: q.image.startsWith('http') ? q.image : SITE_URL + q.image }} style={{ width: '100%', height: 220, borderRadius: 12, marginBottom: 12 }} resizeMode="contain" />}

          {/* answer area */}
          {(q.type === 'mcq' || q.type === 'multi_select') && (
            <View>
              {q.type === 'multi_select' && <P muted style={{ marginBottom: 8, fontSize: 12 }}>Select all that apply.</P>}
              {q.options.map((o, i) => {
                const picked = q.type === 'mcq' ? val.toLowerCase() === o.key.toLowerCase() : val.split(',').includes(o.key);
                const onPress = () => {
                  if (q.type === 'mcq') setAnswer(q.id, o.key.toLowerCase());
                  else {
                    const set = new Set(val.split(',').filter(Boolean));
                    set.has(o.key) ? set.delete(o.key) : set.add(o.key);
                    setAnswer(q.id, Array.from(set).sort().join(','));
                  }
                };
                return (
                  <Pressable key={o.key} onPress={onPress} style={{ flexDirection: 'row', gap: 12, alignItems: 'flex-start', padding: 12, borderRadius: 12, borderWidth: 1.5, marginBottom: 8,
                    borderColor: picked ? brand.blue : t.line, backgroundColor: picked ? t.blueSoft : t.surface }}>
                    <View style={{ width: 28, height: 28, borderRadius: 8, alignItems: 'center', justifyContent: 'center', backgroundColor: picked ? brand.blue : t.line }}>
                      {q.type === 'multi_select' && picked ? <Check color="#fff" size={16} /> : <Text style={{ color: picked ? '#fff' : t.ink2, fontWeight: '800' }}>{String.fromCharCode(65 + i)}</Text>}
                    </View>
                    <View style={{ flex: 1, paddingTop: 3 }}><Markdown text={o.text} /></View>
                  </Pressable>
                );
              })}
            </View>
          )}
          {q.type === 'true_false' && (
            <Row>
              {['true', 'false'].map((v) => (
                <Pressable key={v} onPress={() => setAnswer(q.id, v)} style={{ flex: 1, padding: 16, borderRadius: 12, borderWidth: 1.5, alignItems: 'center',
                  borderColor: val === v ? brand.blue : t.line, backgroundColor: val === v ? t.blueSoft : t.surface }}>
                  <Text style={{ color: t.ink, fontWeight: '800' }}>{v === 'true' ? 'True' : 'False'}</Text>
                </Pressable>
              ))}
            </Row>
          )}
          {q.type === 'fill_blank' && (
            <View>
              {Array.from({ length: q.blanks || 1 }).map((_, i) => {
                const parts = val.split('||').map((x) => x.trim());
                return (
                  <TextInput key={i} value={parts[i] || ''} placeholder={`Blank ${i + 1}`} placeholderTextColor={t.muted} autoCapitalize="none" autoCorrect={false}
                    onChangeText={(v) => { const p = Array.from({ length: q.blanks || 1 }, (_, j) => parts[j] || ''); p[i] = v; setAnswer(q.id, (q.blanks || 1) > 1 ? p.join(' || ') : v); }}
                    style={{ borderWidth: 1, borderColor: t.line, backgroundColor: t.surface, color: t.ink, borderRadius: 12, padding: 12, marginBottom: 8, fontFamily: mono }} />
                );
              })}
            </View>
          )}
          {q.type === 'numeric' && (
            <TextInput value={val} onChangeText={(v) => setAnswer(q.id, v)} keyboardType="numbers-and-punctuation" placeholder="Enter a number" placeholderTextColor={t.muted}
              style={{ borderWidth: 1, borderColor: t.line, backgroundColor: t.surface, color: t.ink, borderRadius: 12, padding: 12, fontFamily: mono, fontSize: 16 }} />
          )}
          {(q.type === 'short_answer' || q.type === 'essay') && (
            <View>
              <TextInput value={val} onChangeText={(v) => setAnswer(q.id, v)} multiline placeholder="Type your answer…" placeholderTextColor={t.muted}
                style={{ borderWidth: 1, borderColor: t.line, backgroundColor: t.surface, color: t.ink, borderRadius: 12, padding: 12, minHeight: q.type === 'essay' ? 260 : 130, textAlignVertical: 'top', fontSize: 15, lineHeight: 22 }} />
              <P muted style={{ fontSize: 12, marginTop: 4 }}>{(val.trim().match(/\S+/g) || []).length} words</P>
            </View>
          )}
          {q.type === 'code' && (
            <View>
              <View style={{ backgroundColor: '#0B1220', borderRadius: 12, overflow: 'hidden' }}>
                <Row style={{ justifyContent: 'space-between', padding: 8, backgroundColor: '#0F1A2E' }}>
                  <Text style={{ color: '#7dd3fc', fontWeight: '800', fontSize: 12 }}>{(q.language || 'python').toUpperCase()}</Text>
                  <Button title="Run tests" small kind="dark" icon={<Play color="#fff" size={14} />} onPress={runCode} />
                </Row>
                <TextInput value={val} onChangeText={(v) => setAnswer(q.id, v)} multiline autoCapitalize="none" autoCorrect={false} spellCheck={false}
                  style={{ color: '#E2E8F0', fontFamily: mono, fontSize: 13, padding: 12, minHeight: 260, textAlignVertical: 'top' }} />
              </View>
              <Row gap={6} style={{ marginTop: 8, flexWrap: 'wrap' }}>
                {['    ', '(', ')', '{', '}', '[', ']', ':', ';', '=', '"', '<', '>'].map((c) => (
                  <Pressable key={c} onPress={() => setAnswer(q.id, val + c)} style={{ paddingHorizontal: 10, paddingVertical: 6, borderRadius: 8, backgroundColor: t.line }}>
                    <Text style={{ color: t.ink, fontFamily: mono }}>{c === '    ' ? 'tab' : c}</Text>
                  </Pressable>
                ))}
              </Row>
              {!!runOut[q.id] && <View style={{ backgroundColor: '#0B1220', borderRadius: 12, padding: 12, marginTop: 8 }}><Text style={{ color: '#E2E8F0', fontFamily: mono, fontSize: 12 }}>{runOut[q.id]}</Text></View>}
              {!!q.examples?.length && (
                <Card style={{ marginTop: 8 }}>
                  <Text style={{ color: t.ink, fontWeight: '800', marginBottom: 6 }}>Examples</Text>
                  {q.examples.map((ex, i) => <Text key={i} style={{ color: t.ink2, fontFamily: mono, fontSize: 12, marginBottom: 4 }}>in: {ex.input || '(none)'}  →  out: {ex.expected}</Text>)}
                </Card>
              )}
            </View>
          )}

          {data.exam.practice && (
            <View style={{ marginTop: 12 }}>
              <Button title="Check answer" small kind="secondary" onPress={check} />
              {feedback[q.id] && !feedback[q.id].loading && (
                <Card style={{ marginTop: 8, backgroundColor: feedback[q.id].objective ? (feedback[q.id].correct ? t.greenSoft : t.redSoft) : t.blueSoft, borderColor: 'transparent' }}>
                  {feedback[q.id].error ? <P>{feedback[q.id].error}</P> : feedback[q.id].objective
                    ? <Markdown text={(feedback[q.id].correct ? '**Correct!** ' : `**Not quite.** Answer: \`${feedback[q.id].answer}\`\n\n`) + (feedback[q.id].explanation || '')} />
                    : <Markdown text={`**Model answer:**\n\n${feedback[q.id].model_answer || ''}`} />}
                </Card>
              )}
            </View>
          )}
        </ScrollView>
      </KeyboardAvoidingView>

      {/* bottom nav */}
      <View style={{ flexDirection: 'row', gap: 10, padding: 12, borderTopWidth: 1, borderTopColor: t.line, backgroundColor: t.surface }}>
        <Button title="Previous" kind="secondary" icon={<ChevronLeft color={t.ink} size={18} />} disabled={idx === 0 || !data.exam.allow_back} onPress={() => go(idx - 1)} style={{ flex: 1 }} />
        {idx < questions.length - 1
          ? <Button title="Next" icon={<ChevronRight color="#fff" size={18} />} onPress={() => go(idx + 1)} style={{ flex: 1 }} />
          : <Button title="Finish" kind="success" icon={<Send color="#fff" size={16} />} onPress={confirmSubmit} style={{ flex: 1 }} />}
      </View>

      <Modal visible={navOpen} transparent animationType="fade" onRequestClose={() => setNavOpen(false)}>
        <Pressable style={{ flex: 1, backgroundColor: 'rgba(2,6,23,0.6)', justifyContent: 'flex-end' }} onPress={() => setNavOpen(false)}>
          <Pressable style={{ backgroundColor: t.surface, borderTopLeftRadius: 22, borderTopRightRadius: 22, padding: 18 }}>
            <Text style={{ color: t.ink, fontWeight: '800', fontSize: 16, marginBottom: 12 }}>Questions</Text>
            <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
              {questions.map((x, i) => {
                const a = (answers[x.id] || '').trim() && !(x.type === 'code' && answers[x.id] === (x.starter_code || ''));
                return (
                  <Pressable key={x.id} onPress={() => go(i)} style={{ width: 44, height: 44, borderRadius: 11, alignItems: 'center', justifyContent: 'center',
                    backgroundColor: a ? brand.blue : t.surface2, borderWidth: i === idx ? 2 : flagged.includes(x.id) ? 2 : 1,
                    borderColor: i === idx ? brand.cyan : flagged.includes(x.id) ? brand.amber : t.line }}>
                    <Text style={{ color: a ? '#fff' : t.ink2, fontWeight: '800' }}>{i + 1}</Text>
                  </Pressable>
                );
              })}
            </View>
            <P muted style={{ fontSize: 12, marginTop: 12 }}>Blue = answered · amber border = flagged</P>
            <Button title="Submit paper" style={{ marginTop: 14 }} onPress={() => { setNavOpen(false); confirmSubmit(); }} />
          </Pressable>
        </Pressable>
      </Modal>

      <Modal visible={submitting} transparent animationType="fade">
        <View style={{ flex: 1, backgroundColor: 'rgba(2,6,23,0.7)', alignItems: 'center', justifyContent: 'center', padding: 30 }}>
          <Card style={{ alignItems: 'center', padding: 24 }}>
            <ActivityIndicator color={brand.blue} size="large" />
            <Text style={{ color: t.ink, fontWeight: '800', fontSize: 16, marginTop: 12 }}>Submitting & marking…</Text>
            <P muted style={{ textAlign: 'center', marginTop: 6 }}>Written and code answers are checked by the AI grader.</P>
          </Card>
        </View>
      </Modal>
    </SafeAreaView>
  );
}
