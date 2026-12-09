import { useState } from 'react';
import { Alert, ScrollView, Switch, Text, View } from 'react-native';
import { useLocalSearchParams, useRouter } from 'expo-router';
import { useQueryClient } from '@tanstack/react-query';
import { api } from '../../lib/api';
import { useAuth } from '../../lib/auth';
import { mono, useTheme } from '../../lib/theme';
import { Button, Chip, Field, Header, P, Row, Screen, SignInPrompt } from '../../components/ui';

const CATS = [['question', 'Question'], ['discussion', 'Discussion'], ['showcase', 'Showcase'], ['resources', 'Resources'], ['exams', 'Exams'], ['careers', 'Careers']];

export default function NewPost() {
  const t = useTheme();
  const router = useRouter();
  const qc = useQueryClient();
  const { token } = useAuth();
  const params = useLocalSearchParams<{ title?: string }>();
  const [title, setTitle] = useState(params.title ?? '');
  const [body, setBody] = useState('');
  const [cat, setCat] = useState('question');
  const [tags, setTags] = useState('');
  const [code, setCode] = useState('');
  const [codeLang, setCodeLang] = useState('');
  const [askAi, setAskAi] = useState(true);
  const [busy, setBusy] = useState(false);

  const post = async () => {
    setBusy(true);
    try {
      const r = await api.post('/community/', { title, body, category: cat, tags, code, code_language: codeLang, ask_ai: askAi });
      qc.invalidateQueries({ queryKey: ['community'] });
      router.replace(`/community/${r.slug}`);
    } catch (e: any) { Alert.alert('Could not post', e.message); }
    setBusy(false);
  };

  return (
    <Screen padded={false}>
      <Header title="Ask the community" back />
      <View style={{ padding: 16 }}>
        {!token ? <SignInPrompt title="Sign in to post" text="Reading is free; posting needs a free account." /> : (
          <>
            <Field label="Title" value={title} onChangeText={setTitle} placeholder="e.g. Why does my VB.NET loop skip the last element?" maxLength={200} />
            <Text style={{ color: t.ink2, fontWeight: '700', fontSize: 13, marginBottom: 6 }}>Category</Text>
            <ScrollView horizontal showsHorizontalScrollIndicator={false} style={{ marginBottom: 14 }}>
              {CATS.map(([k, l]) => <Chip key={k} label={l} active={cat === k} onPress={() => setCat(k)} />)}
            </ScrollView>
            <Field label="Details" value={body} onChangeText={setBody} multiline placeholder="What are you trying to do? What did you try? What happened?" />
            <Field label="Tags (comma separated)" value={tags} onChangeText={setTags} placeholder="python, loops, a-level" autoCapitalize="none" />
            <Field label="Code (optional)" value={code} onChangeText={setCode} multiline autoCapitalize="none" autoCorrect={false} style={{ fontFamily: mono, fontSize: 13 }} />
            {!!code && <Field label="Language" value={codeLang} onChangeText={setCodeLang} placeholder="python" autoCapitalize="none" />}
            <Row style={{ justifyContent: 'space-between', marginBottom: 16 }}>
              <P style={{ flex: 1 }}>🤖 Ask Bluewave AI for an instant first answer</P>
              <Switch value={askAi} onValueChange={setAskAi} />
            </Row>
            <Button title={askAi ? 'Post (AI is answering…)' : 'Post'} loading={busy} onPress={post} disabled={title.length < 8 || body.length < 15} />
            <P muted style={{ fontSize: 12, marginTop: 10 }}>Be kind, share what you tried, and don't post live exam questions.</P>
          </>
        )}
      </View>
    </Screen>
  );
}
