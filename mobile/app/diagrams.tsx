import { useMemo, useState } from 'react';
import { Alert, Image, Pressable, ScrollView, Share, Text, TextInput, View } from 'react-native';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useRouter } from 'expo-router';
import { Globe, Save, Share2, Sparkles, Trash2, Wand2 } from 'lucide-react-native';
import { api } from '../lib/api';
import { useAuth } from '../lib/auth';
import { base64Url } from '../lib/format';
import { openUrl, openWeb } from '../lib/web';
import { brand, mono, useTheme } from '../lib/theme';
import { Badge, Button, Card, Chip, Field, Header, Loading, P, Row, Screen, SectionTitle } from '../components/ui';

const TYPES = [['erd', 'ERD'], ['flowchart', 'Flowchart'], ['dfd', 'Data flow'], ['class', 'UML class'], ['sequence', 'Sequence'], ['state', 'State'], ['mindmap', 'Mind map'], ['gantt', 'Gantt']];
const EXAMPLES: Record<string, string[]> = {
  erd: ['School: students enrol in many courses taught by teachers; exams and results', 'Online shop: customers place orders containing many products; payments'],
  flowchart: ['Input 3 marks, average them, output Pass if ≥ 50 else Fail', 'ATM withdrawal with PIN check (3 tries)'],
  dfd: ['Level 0 DFD for a library loans system'], class: ['Bank accounts: SavingsAccount and CurrentAccount inherit Account'],
  sequence: ['User logs in: app, server, database, wrong password branch'], state: ['Traffic light controller'],
  mindmap: ['Computer Science A-Level syllabus'], gantt: ['6-week school project plan'],
};

export default function Diagrams() {
  const t = useTheme();
  const router = useRouter();
  const qc = useQueryClient();
  const { token } = useAuth();
  const [kind, setKind] = useState('erd');
  const [prompt, setPrompt] = useState('');
  const [source, setSource] = useState('');
  const [engine, setEngine] = useState('');
  const [title, setTitle] = useState('');
  const [id, setId] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);
  const [imgErr, setImgErr] = useState(false);
  const mine = useQuery({ queryKey: ['diagrams'], queryFn: () => api.get('/diagrams/'), enabled: !!token });
  const img = useMemo(() => (source ? `https://mermaid.ink/img/${base64Url(source)}?type=png&bgColor=FFFFFF&width=1600` : ''), [source]);

  const gen = async (refine = false) => {
    if (!prompt.trim()) return Alert.alert('Describe the diagram first.');
    setBusy(true); setImgErr(false);
    try {
      const r = await api.post('/diagrams/generate/', { prompt, type: kind, refine, current: source });
      setSource(r.source); setEngine(r.note || `Drawn by ${r.engine}`);
      if (!title) setTitle(prompt.slice(0, 60));
    } catch (e: any) { Alert.alert('Could not generate', e.message); }
    setBusy(false);
  };
  const save = async (pub = false) => {
    if (!token) { Alert.alert('Sign in to save diagrams', '', [{ text: 'Later' }, { text: 'Sign in', onPress: () => router.push('/(auth)/login') }]); return null; }
    try {
      const r = await api.post('/diagrams/', { id, title: title || 'Untitled diagram', type: kind, source, prompt, engine, is_public: pub });
      setId(r.id); qc.invalidateQueries({ queryKey: ['diagrams'] });
      if (!pub) Alert.alert('Saved');
      return r;
    } catch (e: any) { Alert.alert('Could not save', e.message); return null; }
  };

  return (
    <Screen padded={false}>
      <Header title="Diagram Studio" subtitle="ERDs, flowcharts & UML from a description" back
        right={<Pressable onPress={() => openWeb('/diagrams/')} style={{ padding: 8 }}><Globe color={brand.blue} size={20} /></Pressable>} />
      <View style={{ padding: 16 }}>
        <ScrollView horizontal showsHorizontalScrollIndicator={false} style={{ marginBottom: 12 }}>
          {TYPES.map(([k, l]) => <Chip key={k} label={l} active={kind === k} onPress={() => setKind(k)} />)}
        </ScrollView>
        <Field value={prompt} onChangeText={setPrompt} multiline placeholder="e.g. A library: members borrow many books; each book has one author and a category; track loans and fines." />
        <Row gap={6} style={{ flexWrap: 'wrap', marginTop: -6, marginBottom: 12 }}>
          {(EXAMPLES[kind] || []).map((e) => <Pressable key={e} onPress={() => setPrompt(e)}><Badge text={e.length > 40 ? e.slice(0, 40) + '…' : e} /></Pressable>)}
        </Row>
        <Row>
          <Button title="Generate" icon={<Sparkles color="#fff" size={16} />} loading={busy} onPress={() => gen(false)} style={{ flex: 1 }} />
          {!!source && <Button title="Refine" kind="secondary" icon={<Wand2 color={t.ink} size={16} />} onPress={() => gen(true)} />}
        </Row>
        {!token && <P muted style={{ fontSize: 12, marginTop: 8 }}>Guests get the instant template generator. Sign in for AI-quality, textbook-correct diagrams.</P>}

        {busy && <Loading label="Designing your diagram…" />}
        {!!source && !busy && (
          <>
            <Card padded={false} style={{ marginTop: 16, overflow: 'hidden', backgroundColor: '#fff' }}>
              {!imgErr ? (
                <Pressable onPress={() => openUrl(img)}>
                  <Image source={{ uri: img }} style={{ width: '100%', height: 340 }} resizeMode="contain" onError={() => setImgErr(true)} />
                </Pressable>
              ) : (
                <View style={{ padding: 16 }}><P>Preview unavailable offline. Open in the web studio to see and export it.</P></View>
              )}
            </Card>
            <P muted style={{ fontSize: 12, marginTop: 6 }}>{engine} · tap to open full size</P>
            <Field label="Title" value={title} onChangeText={setTitle} />
            <Row>
              <Button title="Save" kind="secondary" small icon={<Save color={t.ink} size={15} />} onPress={() => save(false)} />
              <Button title="Share" kind="secondary" small icon={<Share2 color={t.ink} size={15} />} onPress={async () => { const r = await save(true); if (r) Share.share({ message: `${title} — ${r.share_url}` }); }} />
              <Button title="Export" kind="secondary" small onPress={() => openUrl(img)} />
            </Row>
            <SectionTitle title="Source (editable)" />
            <TextInput value={source} onChangeText={(v) => { setSource(v); setImgErr(false); }} multiline autoCapitalize="none" autoCorrect={false}
              style={{ fontFamily: mono, fontSize: 12, color: t.ink, backgroundColor: t.surface, borderWidth: 1, borderColor: t.line, borderRadius: 12, padding: 12, minHeight: 180, textAlignVertical: 'top' }} />
          </>
        )}

        {token && !!mine.data?.results?.length && (
          <>
            <SectionTitle title="My diagrams" />
            {mine.data.results.map((d: any) => (
              <Card key={d.id} style={{ marginBottom: 8 }} onPress={() => { setId(d.id); setTitle(d.title); setKind(d.type); setSource(d.source); setPrompt(d.prompt || ''); setImgErr(false); }}>
                <Row style={{ justifyContent: 'space-between' }}>
                  <View style={{ flex: 1 }}><Text style={{ color: t.ink, fontWeight: '700' }}>{d.title}</Text><P muted style={{ fontSize: 12 }}>{d.type}</P></View>
                  <Pressable hitSlop={10} onPress={() => Alert.alert('Delete diagram?', '', [{ text: 'Cancel', style: 'cancel' }, { text: 'Delete', style: 'destructive', onPress: async () => { await api.del(`/diagrams/${d.id}/`); mine.refetch(); } }])}>
                    <Trash2 color={brand.red} size={18} />
                  </Pressable>
                </Row>
              </Card>
            ))}
          </>
        )}
      </View>
    </Screen>
  );
}
