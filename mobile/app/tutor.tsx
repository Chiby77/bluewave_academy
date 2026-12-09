import { useEffect, useRef, useState } from 'react';
import { ActivityIndicator, Alert, FlatList, KeyboardAvoidingView, Platform, ScrollView, Text, TextInput, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useLocalSearchParams } from 'expo-router';
import { Bot, RotateCcw, Send } from 'lucide-react-native';
import { api } from '../lib/api';
import { useAuth } from '../lib/auth';
import { brand, useTheme } from '../lib/theme';
import { Button, Chip, Header, IconButton, Markdown, P, SignInPrompt } from '../components/ui';

const MODES = [['tutor', 'Teach me'], ['explain', 'Explain simply'], ['quiz', 'Quiz me'], ['exam', 'Model answer'], ['code', 'Code mentor']];
const STARTERS = ['Explain 1NF, 2NF and 3NF with one example', 'Bubble sort in VB.NET and trace it', 'TCP vs UDP — when to use each?', 'Quiz me on SQL joins'];
type Msg = { role: 'user' | 'assistant'; content: string };

export default function Tutor() {
  const t = useTheme();
  const { token } = useAuth();
  const { topic } = useLocalSearchParams<{ topic?: string }>();
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [mode, setMode] = useState('tutor');
  const [text, setText] = useState(topic ? `I just finished "${topic}". Help me revise the topics I got wrong.` : '');
  const [busy, setBusy] = useState(false);
  const list = useRef<FlatList<Msg>>(null);

  useEffect(() => {
    if (!token) return;
    api.get('/tutor/history/').then((d) => setMsgs(d.messages.map((m: any) => ({ role: m.role, content: m.content })))).catch(() => undefined);
  }, [token]);

  const ask = async (q?: string) => {
    const message = (q ?? text).trim();
    if (!message || busy) return;
    setMsgs((m) => [...m, { role: 'user', content: message }]);
    setText(''); setBusy(true);
    try {
      const r = await api.post('/tutor/chat/', { message, mode });
      setMsgs((m) => [...m, { role: 'assistant', content: r.reply }]);
    } catch (e: any) { setMsgs((m) => [...m, { role: 'assistant', content: e.message }]); }
    setBusy(false);
  };
  const reset = () => Alert.alert('Start a new chat?', '', [{ text: 'Cancel', style: 'cancel' }, { text: 'New chat', onPress: async () => { await api.post('/tutor/reset/'); setMsgs([]); } }]);

  if (!token) return <SafeAreaView style={{ flex: 1, backgroundColor: t.bg }}><Header title="AI Tutor" back /><View style={{ padding: 16 }}><SignInPrompt title="Sign in to chat with the AI tutor" text="The tutor learns which topics you miss in exams and teaches those first." /></View></SafeAreaView>;

  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: t.bg }} edges={['top', 'bottom']}>
      <Header title="AI Tutor" subtitle="Your 24/7 Computer Science study partner" back right={<IconButton icon={<RotateCcw color={t.ink} size={19} />} onPress={reset} label="New chat" />} />
      <View>
        <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ padding: 10 }}>
          {MODES.map(([k, l]) => <Chip key={k} label={l} active={mode === k} onPress={() => setMode(k)} />)}
        </ScrollView>
      </View>
      <KeyboardAvoidingView style={{ flex: 1 }} behavior={Platform.OS === 'ios' ? 'padding' : undefined}>
        <FlatList
          ref={list}
          data={msgs}
          keyExtractor={(_, i) => String(i)}
          contentContainerStyle={{ padding: 14, gap: 10, flexGrow: 1 }}
          onContentSizeChange={() => list.current?.scrollToEnd({ animated: true })}
          ListEmptyComponent={
            <View style={{ alignItems: 'center', paddingTop: 30 }}>
              <View style={{ width: 60, height: 60, borderRadius: 18, backgroundColor: t.blueSoft, alignItems: 'center', justifyContent: 'center' }}><Bot color={brand.blue} size={30} /></View>
              <Text style={{ color: t.ink, fontWeight: '800', fontSize: 17, marginTop: 12 }}>What are we studying today?</Text>
              <View style={{ marginTop: 16, gap: 8, alignSelf: 'stretch' }}>
                {STARTERS.map((s) => <Button key={s} title={s} kind="secondary" small onPress={() => ask(s)} />)}
              </View>
            </View>
          }
          renderItem={({ item }) => (
            <View style={{ alignSelf: item.role === 'user' ? 'flex-end' : 'flex-start', maxWidth: '88%', padding: 12, borderRadius: 16,
              backgroundColor: item.role === 'user' ? brand.blue : t.surface, borderWidth: item.role === 'user' ? 0 : 1, borderColor: t.line,
              borderBottomRightRadius: item.role === 'user' ? 4 : 16, borderBottomLeftRadius: item.role === 'user' ? 16 : 4 }}>
              {item.role === 'user' ? <Text style={{ color: '#fff', fontSize: 15, lineHeight: 21 }}>{item.content}</Text> : <Markdown text={item.content} />}
            </View>
          )}
          ListFooterComponent={busy ? <View style={{ flexDirection: 'row', gap: 8, alignItems: 'center', padding: 6 }}><ActivityIndicator color={brand.blue} /><P muted>Thinking…</P></View> : null}
        />
        <View style={{ flexDirection: 'row', gap: 8, padding: 10, borderTopWidth: 1, borderTopColor: t.line, backgroundColor: t.surface, alignItems: 'flex-end' }}>
          <TextInput value={text} onChangeText={setText} multiline placeholder="Ask anything…" placeholderTextColor={t.muted}
            style={{ flex: 1, maxHeight: 140, borderWidth: 1, borderColor: t.line, borderRadius: 14, paddingHorizontal: 12, paddingVertical: 10, color: t.ink, backgroundColor: t.bg, fontSize: 15 }} />
          <Button title="" icon={<Send color="#fff" size={18} />} disabled={!text.trim() || busy} onPress={() => ask()} />
        </View>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}
