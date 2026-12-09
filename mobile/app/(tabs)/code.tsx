import { useEffect, useMemo, useState } from 'react';
import { Alert, FlatList, KeyboardAvoidingView, Modal, Platform, Pressable, ScrollView, Share, Text, TextInput, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useRouter } from 'expo-router';
import * as SecureStore from 'expo-secure-store';
import { ChevronDown, FolderOpen, Globe, Play, Save, Share2, Sparkles, Trash2, X } from 'lucide-react-native';
import { api } from '../../lib/api';
import { useAuth } from '../../lib/auth';
import { openWeb } from '../../lib/web';
import { brand, mono, useTheme } from '../../lib/theme';
import { Button, Card, Empty, Loading, Markdown, P, Row } from '../../components/ui';

type Lang = { key: string; label: string; filename: string; browser: string | null; starter: string };

const AI_ACTIONS = [
  ['explain', 'Explain this code'], ['fix', 'Find & fix bugs'], ['optimize', 'Improve / optimise'],
  ['comment', 'Add comments'], ['tests', 'Suggest test cases'], ['convert', 'Convert to Python'],
] as const;

export default function CodeScreen() {
  const t = useTheme();
  const router = useRouter();
  const qc = useQueryClient();
  const { token } = useAuth();
  const langs = useQuery({ queryKey: ['langs'], queryFn: () => api.get('/ide/languages/'), staleTime: 3600_000 });
  const snippets = useQuery({ queryKey: ['snippets', !!token], queryFn: () => api.get('/ide/snippets/'), enabled: !!token });
  const list: Lang[] = langs.data?.languages ?? [];
  const server: boolean = !!langs.data?.server;

  const [lang, setLang] = useState('python');
  const [code, setCode] = useState('');
  const [stdin, setStdin] = useState('');
  const [title, setTitle] = useState('Untitled');
  const [snippetId, setSnippetId] = useState<number | null>(null);
  const [output, setOutput] = useState('');
  const [panel, setPanel] = useState<'output' | 'input' | 'ai'>('output');
  const [aiText, setAiText] = useState('');
  const [busy, setBusy] = useState(false);
  const [picker, setPicker] = useState(false);
  const [files, setFiles] = useState(false);
  const [aiMenu, setAiMenu] = useState(false);
  const current = useMemo(() => list.find((l) => l.key === lang), [list, lang]);

  // restore last draft
  useEffect(() => {
    SecureStore.getItemAsync('bw_ide_draft').then((raw) => {
      if (!raw) return;
      try { const d = JSON.parse(raw); setLang(d.lang || 'python'); setCode(d.code || ''); setTitle(d.title || 'Untitled'); } catch { /* ignore */ }
    }).catch(() => undefined);
  }, []);
  useEffect(() => {
    if (!code && current) setCode(current.starter);
  }, [current]);
  useEffect(() => {
    const h = setTimeout(() => { SecureStore.setItemAsync('bw_ide_draft', JSON.stringify({ lang, code: code.slice(0, 1500), title })).catch(() => undefined); }, 800);
    return () => clearTimeout(h);
  }, [lang, code, title]);

  const pickLang = (l: Lang) => {
    setPicker(false);
    if (l.key === lang) return;
    const keep = code.trim() && code !== current?.starter;
    const apply = () => { setLang(l.key); setCode(l.starter); setSnippetId(null); setOutput(''); };
    if (keep) Alert.alert('Switch language?', 'Your current code will be replaced with a starter program.', [{ text: 'Cancel', style: 'cancel' }, { text: 'Switch', onPress: apply }]);
    else apply();
  };

  const run = async () => {
    if (current?.browser === 'html') { openWeb(`/ide/?lang=${lang}`, { signedIn: false }); return; }
    if (!server) {
      setPanel('output');
      setOutput(current?.browser
        ? `${current.label} runs in the web IDE without a sandbox. Tap "Open in web IDE" to run it in your browser.`
        : 'The code sandbox is not connected yet. Ask your admin, or try JavaScript/Python/SQL in the web IDE.');
      return;
    }
    setBusy(true); setPanel('output'); setOutput('▶ Running…');
    try {
      const r = await api.post('/ide/run/', { language: lang, code, stdin });
      if (r.error && !('stdout' in r)) setOutput(r.error);
      else setOutput(`${r.compile_output || ''}${r.stdout || ''}${r.stderr ? `\n${r.stderr}` : ''}\n— ${r.status || (r.ok ? 'OK' : 'Error')}${r.time ? ` · ${r.time}s` : ''}`.trim());
    } catch (e: any) { setOutput(e.message); }
    setBusy(false);
  };

  const ai = async (action: string) => {
    setAiMenu(false);
    if (!token) { Alert.alert('Sign in to use the AI assistant', '', [{ text: 'Later' }, { text: 'Sign in', onPress: () => router.push('/(auth)/login') }]); return; }
    setPanel('ai'); setAiText('Thinking…');
    try {
      const r = await api.post('/ide/ai/', { action, code, language: current?.label ?? lang, error: action === 'fix' ? output : undefined, target: 'Python' });
      setAiText(r.text);
    } catch (e: any) { setAiText(e.message); }
  };

  const save = async (makePublic = false) => {
    if (!token) { Alert.alert('Sign in to save your code', '', [{ text: 'Later' }, { text: 'Sign in', onPress: () => router.push('/(auth)/login') }]); return null; }
    try {
      const r = await api.post('/ide/snippets/', { id: snippetId, title, language: lang, code, stdin, is_public: makePublic });
      setSnippetId(r.id);
      qc.invalidateQueries({ queryKey: ['snippets'] });
      if (!makePublic) Alert.alert('Saved', `"${title}" is in My snippets.`);
      return r;
    } catch (e: any) { Alert.alert('Could not save', e.message); return null; }
  };
  const share = async () => { const r = await save(true); if (r) Share.share({ message: `${title} — ${r.share_url}` }); };
  const del = (id: number) => Alert.alert('Delete snippet?', '', [{ text: 'Cancel', style: 'cancel' }, { text: 'Delete', style: 'destructive', onPress: async () => {
    await api.del(`/ide/snippets/${id}/`); qc.invalidateQueries({ queryKey: ['snippets'] }); if (id === snippetId) setSnippetId(null);
  } }]);

  const insert = (c: string) => setCode((v) => v + c);

  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: '#0B1220' }} edges={['top']}>
      {/* toolbar */}
      <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6, paddingHorizontal: 10, paddingVertical: 8, backgroundColor: '#0F1729', borderBottomWidth: 1, borderBottomColor: '#1F2A3D' }}>
        <Pressable onPress={() => setFiles(true)} style={{ padding: 8 }}><FolderOpen color="#E2E8F0" size={20} /></Pressable>
        <Pressable onPress={() => setPicker(true)} style={{ flexDirection: 'row', alignItems: 'center', gap: 4, backgroundColor: '#1E293B', paddingHorizontal: 10, paddingVertical: 7, borderRadius: 9, maxWidth: 160 }}>
          <Text style={{ color: '#E2E8F0', fontWeight: '700', fontSize: 13 }} numberOfLines={1}>{current?.label ?? lang}</Text>
          <ChevronDown color="#94A3B8" size={14} />
        </Pressable>
        <TextInput value={title} onChangeText={setTitle} style={{ flex: 1, color: '#E2E8F0', fontWeight: '700', fontSize: 13, paddingHorizontal: 6 }} maxLength={150} />
        <Pressable onPress={() => setAiMenu(true)} style={{ padding: 8 }}><Sparkles color="#c4b5fd" size={20} /></Pressable>
        <Pressable onPress={() => save(false)} style={{ padding: 8 }}><Save color="#E2E8F0" size={20} /></Pressable>
        <Pressable onPress={share} style={{ padding: 8 }}><Share2 color="#E2E8F0" size={20} /></Pressable>
        <Pressable onPress={run} disabled={busy} style={{ flexDirection: 'row', alignItems: 'center', gap: 4, backgroundColor: brand.green, paddingHorizontal: 12, paddingVertical: 8, borderRadius: 9, opacity: busy ? 0.6 : 1 }}>
          <Play color="#fff" size={15} fill="#fff" /><Text style={{ color: '#fff', fontWeight: '800' }}>Run</Text>
        </Pressable>
      </View>

      <KeyboardAvoidingView style={{ flex: 1 }} behavior={Platform.OS === 'ios' ? 'padding' : undefined}>
        <ScrollView style={{ flex: 1.3 }} keyboardShouldPersistTaps="handled">
          <TextInput
            value={code} onChangeText={setCode} multiline autoCapitalize="none" autoCorrect={false} spellCheck={false}
            textAlignVertical="top" scrollEnabled={false}
            style={{ color: '#E2E8F0', fontFamily: mono, fontSize: 13.5, lineHeight: 20, padding: 14, minHeight: 320 }}
          />
        </ScrollView>
        <ScrollView horizontal keyboardShouldPersistTaps="always" showsHorizontalScrollIndicator={false}
          style={{ flexGrow: 0, backgroundColor: '#0F1729', borderTopWidth: 1, borderTopColor: '#1F2A3D' }} contentContainerStyle={{ padding: 6, gap: 6 }}>
          {['    ', '\n', '(', ')', '{', '}', '[', ']', ':', ';', '=', '"', "'", '<', '>', '+', '-', '*', '/', '#', '_', '&'].map((c) => (
            <Pressable key={c} onPress={() => insert(c)} style={{ paddingHorizontal: 12, paddingVertical: 8, borderRadius: 8, backgroundColor: '#1E293B' }}>
              <Text style={{ color: '#E2E8F0', fontFamily: mono }}>{c === '    ' ? '⇥' : c === '\n' ? '↵' : c}</Text>
            </Pressable>
          ))}
        </ScrollView>

        {/* bottom panel */}
        <View style={{ flex: 1, backgroundColor: t.surface }}>
          <Row gap={4} style={{ padding: 6, borderBottomWidth: 1, borderBottomColor: t.line }}>
            {(['output', 'input', 'ai'] as const).map((p) => (
              <Pressable key={p} onPress={() => setPanel(p)} style={{ paddingHorizontal: 12, paddingVertical: 6, borderRadius: 8, backgroundColor: panel === p ? t.line : 'transparent' }}>
                <Text style={{ color: panel === p ? t.ink : t.muted, fontWeight: '700', fontSize: 12.5 }}>{p === 'output' ? 'Output' : p === 'input' ? 'Input (stdin)' : 'AI'}</Text>
              </Pressable>
            ))}
            <View style={{ flex: 1 }} />
            <Pressable onPress={() => openWeb(`/ide/?lang=${lang}`, { signedIn: !!token })} style={{ flexDirection: 'row', alignItems: 'center', gap: 4, padding: 6 }}>
              <Globe color={brand.blue} size={14} /><Text style={{ color: brand.blue, fontSize: 12, fontWeight: '700' }}>Web IDE</Text>
            </Pressable>
          </Row>
          {panel === 'output' && (
            <ScrollView contentContainerStyle={{ padding: 12 }}>
              <Text selectable style={{ color: t.ink, fontFamily: mono, fontSize: 12.5 }}>{output || 'Press ▶ Run. Programs that read input use the Input tab.'}</Text>
            </ScrollView>
          )}
          {panel === 'input' && (
            <TextInput value={stdin} onChangeText={setStdin} multiline placeholder="One value per line — input(), Scanner, Console.ReadLine() read from here." placeholderTextColor={t.muted}
              autoCapitalize="none" autoCorrect={false} style={{ flex: 1, padding: 12, color: t.ink, fontFamily: mono, textAlignVertical: 'top' }} />
          )}
          {panel === 'ai' && <ScrollView contentContainerStyle={{ padding: 12 }}>{aiText ? <Markdown text={aiText} /> : <P muted>Tap ✨ to have AI explain, fix or improve your code.</P>}</ScrollView>}
        </View>
      </KeyboardAvoidingView>

      {/* language picker */}
      <Modal visible={picker} animationType="slide" onRequestClose={() => setPicker(false)}>
        <SafeAreaView style={{ flex: 1, backgroundColor: t.bg }}>
          <Row style={{ padding: 16, justifyContent: 'space-between' }}><Text style={{ color: t.ink, fontWeight: '800', fontSize: 18 }}>{list.length} languages</Text>
            <Pressable onPress={() => setPicker(false)}><X color={t.ink} /></Pressable></Row>
          {!server && <P muted style={{ paddingHorizontal: 16, marginBottom: 8 }}>Server sandbox not connected: compiled languages can be written and saved here; run JS/Python/SQL/HTML in the web IDE.</P>}
          {langs.isLoading ? <Loading /> : (
            <FlatList data={list} keyExtractor={(l) => l.key} contentContainerStyle={{ paddingHorizontal: 16, paddingBottom: 30 }}
              renderItem={({ item }) => (
                <Pressable onPress={() => pickLang(item)} style={{ paddingVertical: 14, borderBottomWidth: 1, borderBottomColor: t.line, flexDirection: 'row', justifyContent: 'space-between' }}>
                  <Text style={{ color: item.key === lang ? brand.blue : t.ink, fontWeight: '700' }}>{item.label}</Text>
                  <Text style={{ color: t.muted, fontFamily: mono, fontSize: 12 }}>{item.filename}</Text>
                </Pressable>
              )} />
          )}
        </SafeAreaView>
      </Modal>

      {/* snippets */}
      <Modal visible={files} animationType="slide" onRequestClose={() => setFiles(false)}>
        <SafeAreaView style={{ flex: 1, backgroundColor: t.bg }}>
          <Row style={{ padding: 16, justifyContent: 'space-between' }}><Text style={{ color: t.ink, fontWeight: '800', fontSize: 18 }}>My snippets</Text>
            <Pressable onPress={() => setFiles(false)}><X color={t.ink} /></Pressable></Row>
          <View style={{ paddingHorizontal: 16 }}>
            <Button title="New file" kind="secondary" onPress={() => { setSnippetId(null); setTitle('Untitled'); setCode(current?.starter ?? ''); setFiles(false); }} />
          </View>
          {!token ? <Empty title="Sign in to save snippets" text="Your code is kept on this phone as a draft until you sign in." action={<Button title="Sign in" onPress={() => { setFiles(false); router.push('/(auth)/login'); }} />} />
            : snippets.isLoading ? <Loading /> : (
              <FlatList data={snippets.data?.results ?? []} keyExtractor={(s: any) => String(s.id)} contentContainerStyle={{ padding: 16 }}
                ListEmptyComponent={<Empty title="No saved snippets yet" />}
                renderItem={({ item }: any) => (
                  <Card style={{ marginBottom: 8 }} onPress={() => { setSnippetId(item.id); setTitle(item.title); setLang(item.language); setCode(item.code); setStdin(item.stdin || ''); setFiles(false); }}>
                    <Row style={{ justifyContent: 'space-between' }}>
                      <View style={{ flex: 1 }}><Text style={{ color: t.ink, fontWeight: '700' }}>{item.title}</Text><P muted style={{ fontSize: 12 }}>{item.language}</P></View>
                      <Pressable onPress={() => del(item.id)} hitSlop={10}><Trash2 color={brand.red} size={18} /></Pressable>
                    </Row>
                  </Card>
                )} />
            )}
        </SafeAreaView>
      </Modal>

      {/* AI menu */}
      <Modal visible={aiMenu} transparent animationType="fade" onRequestClose={() => setAiMenu(false)}>
        <Pressable style={{ flex: 1, backgroundColor: 'rgba(2,6,23,0.6)', justifyContent: 'flex-end' }} onPress={() => setAiMenu(false)}>
          <View style={{ backgroundColor: t.surface, borderTopLeftRadius: 22, borderTopRightRadius: 22, padding: 16, paddingBottom: 30 }}>
            <Text style={{ color: t.ink, fontWeight: '800', fontSize: 16, marginBottom: 8 }}>✨ AI coding mentor</Text>
            {AI_ACTIONS.map(([k, l]) => (
              <Pressable key={k} onPress={() => ai(k)} style={{ paddingVertical: 14, borderBottomWidth: 1, borderBottomColor: t.line }}>
                <Text style={{ color: t.ink, fontWeight: '600' }}>{l}</Text>
              </Pressable>
            ))}
          </View>
        </Pressable>
      </Modal>
    </SafeAreaView>
  );
}
