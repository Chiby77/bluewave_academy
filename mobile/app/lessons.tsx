import { useState } from 'react';
import { Alert, Text, View } from 'react-native';
import { useQuery } from '@tanstack/react-query';
import { Video } from 'lucide-react-native';
import { api } from '../lib/api';
import { useAuth } from '../lib/auth';
import { dateTime, timeAgo } from '../lib/format';
import { openUrl } from '../lib/web';
import { useTheme } from '../lib/theme';
import { Badge, Button, Card, Chip, Field, Header, P, Row, Screen, SectionTitle, SignInPrompt } from '../components/ui';

export default function Lessons() {
  const t = useTheme();
  const { token } = useAuth();
  const q = useQuery({ queryKey: ['lessons'], queryFn: () => api.get('/lessons/'), enabled: !!token });
  const [topic, setTopic] = useState('');
  const [details, setDetails] = useState('');
  const [times, setTimes] = useState('');
  const [mode, setMode] = useState('online');
  const [busy, setBusy] = useState(false);

  const send = async () => {
    setBusy(true);
    try {
      await api.post('/lessons/', { topic, details, preferred_times: times, mode });
      setTopic(''); setDetails(''); setTimes('');
      Alert.alert('Request sent', "You'll get a notification when your lesson is scheduled.");
      q.refetch();
    } catch (e: any) { Alert.alert('Could not send', e.message); }
    setBusy(false);
  };
  const join = async (room: string) => { try { const r = await api.post(`/live/${room}/join/`); openUrl(r.url); } catch (e: any) { Alert.alert(e.message); } };

  return (
    <Screen padded={false}>
      <Header title="Private lessons" subtitle="One-on-one help over video or in person" back />
      <View style={{ padding: 16 }}>
        {!token ? <SignInPrompt title="Sign in to book a lesson" /> : (
          <>
            <Card>
              <Field label="What do you need help with?" value={topic} onChangeText={setTopic} placeholder="e.g. SQL joins for my practical" />
              <Field label="Details (optional)" value={details} onChangeText={setDetails} multiline placeholder="Your level, exam date, what you've tried…" />
              <Field label="Preferred days / times" value={times} onChangeText={setTimes} placeholder="e.g. weekdays after 4pm" />
              <Row gap={0} style={{ marginBottom: 14 }}>
                <Chip label="Online (video)" active={mode === 'online'} onPress={() => setMode('online')} />
                <Chip label="In person (Harare)" active={mode === 'physical'} onPress={() => setMode('physical')} />
              </Row>
              <Button title="Send request" loading={busy} disabled={!topic.trim()} onPress={send} />
            </Card>
            <SectionTitle title="My requests" />
            {(q.data?.results ?? []).map((r: any) => (
              <Card key={r.id} style={{ marginBottom: 8 }}>
                <Row style={{ justifyContent: 'space-between' }}>
                  <Text style={{ color: t.ink, fontWeight: '700', flex: 1 }}>{r.topic}</Text>
                  <Badge text={r.status_label} tone={r.status === 'scheduled' ? 'green' : r.status === 'declined' ? 'red' : 'amber'} />
                </Row>
                <P muted style={{ fontSize: 12 }}>{r.mode} · {timeAgo(r.created_at)}</P>
                {!!r.note && <P style={{ marginTop: 4 }}>{r.note}</P>}
                {r.room && <Button title={`Join · ${dateTime(r.start)}`} small icon={<Video color="#fff" size={14} />} style={{ marginTop: 8, alignSelf: 'flex-start' }} onPress={() => join(r.room)} />}
              </Card>
            ))}
            {q.data && !q.data.results.length && <P muted>No requests yet.</P>}
          </>
        )}
      </View>
    </Screen>
  );
}
