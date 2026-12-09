import { Image, Pressable, RefreshControl, ScrollView, Text, View } from 'react-native';
import { useRouter } from 'expo-router';
import { useQuery } from '@tanstack/react-query';
import { Bell, Bot, CloudDownload, Code2, FileText, Network, PlayCircle, Video } from 'lucide-react-native';
import { api } from '../../lib/api';
import { useAuth } from '../../lib/auth';
import { brand, useTheme } from '../../lib/theme';
import { dateTime, timeAgo } from '../../lib/format';
import { Badge, Button, Card, ErrorBox, H2, Loading, P, Progress, Row, Screen, SectionTitle } from '../../components/ui';

export default function Home() {
  const t = useTheme();
  const router = useRouter();
  const { user, token } = useAuth();
  const q = useQuery({ queryKey: ['home', !!token], queryFn: () => api.get('/home/') });
  const d = q.data;
  const me = d?.me;

  const tiles = [
    { label: 'Exams', icon: FileText, color: brand.blue, go: () => router.push('/(tabs)/exams') },
    { label: 'Live', icon: Video, color: brand.red, go: () => router.push('/live') },
    { label: 'Code IDE', icon: Code2, color: brand.green, go: () => router.push('/(tabs)/code') },
    { label: 'Diagram AI', icon: Network, color: brand.violet, go: () => router.push('/diagrams') },
    { label: 'AI Tutor', icon: Bot, color: brand.cyan, go: () => router.push('/tutor') },
    { label: 'Downloads', icon: CloudDownload, color: brand.amber, go: () => router.push('/downloads') },
  ];

  return (
    <Screen padded={false} refreshControl={<RefreshControl refreshing={q.isRefetching} onRefresh={() => q.refetch()} tintColor={brand.blue} />}>
      {/* Hero */}
      <View style={{ backgroundColor: brand.navy, paddingHorizontal: 18, paddingTop: 18, paddingBottom: 26, borderBottomLeftRadius: 26, borderBottomRightRadius: 26 }}>
        <Row style={{ justifyContent: 'space-between' }}>
          <Row gap={10}>
            <View style={{ width: 36, height: 36, borderRadius: 11, backgroundColor: brand.blue, alignItems: 'center', justifyContent: 'center' }}>
              <Text style={{ color: '#fff', fontWeight: '900' }}>B</Text>
            </View>
            <View>
              <Text style={{ color: '#fff', fontWeight: '800', fontSize: 15 }}>Bluewave Academy</Text>
              <Text style={{ color: '#67e8f9', fontSize: 10, fontWeight: '800', letterSpacing: 1.5 }}>LEARN · BUILD · EXCEL</Text>
            </View>
          </Row>
          {token ? (
            <Pressable onPress={() => router.push('/notifications')} hitSlop={10} style={{ padding: 6 }}>
              <Bell color="#fff" size={22} />
              {!!me?.unread && <View style={{ position: 'absolute', top: 2, right: 2, minWidth: 16, height: 16, borderRadius: 8, backgroundColor: brand.red, alignItems: 'center', justifyContent: 'center' }}>
                <Text style={{ color: '#fff', fontSize: 9, fontWeight: '900' }}>{me.unread > 9 ? '9+' : me.unread}</Text></View>}
            </Pressable>
          ) : (
            <Button title="Sign in" small kind="secondary" onPress={() => router.push('/(auth)/login')} />
          )}
        </Row>
        <Text style={{ color: '#fff', fontSize: 26, fontWeight: '800', marginTop: 22, letterSpacing: -0.6 }}>
          {user ? `Hi ${user.first_name || user.username} 👋` : 'Computer Science, done properly.'}
        </Text>
        <Text style={{ color: '#cbd5e1', marginTop: 6, lineHeight: 20 }}>
          {me?.in_progress?.length ? 'You have a paper in progress — pick up where you left off.'
            : user ? 'Practise, get marked, get help — all in one place.'
              : 'Browse papers, run code, draw ERDs and read the community — no account needed.'}
        </Text>
        {me && (
          <Row style={{ marginTop: 16 }} gap={8}>
            {[['🔥 ' + me.streak, 'day streak'], [String(me.completed), 'papers done'], [me.avg != null ? `${Math.round(me.avg)}%` : '–', 'average']].map(([v, l]) => (
              <View key={l} style={{ flex: 1, backgroundColor: 'rgba(255,255,255,0.08)', borderRadius: 14, padding: 10 }}>
                <Text style={{ color: '#fff', fontWeight: '800', fontSize: 18 }}>{v}</Text>
                <Text style={{ color: '#94a3b8', fontSize: 11 }}>{l}</Text>
              </View>
            ))}
          </Row>
        )}
        {me?.in_progress?.[0] && (
          <Button title={`Resume: ${me.in_progress[0].title}`} icon={<PlayCircle color="#fff" size={18} />} style={{ marginTop: 14 }}
            onPress={() => router.push(`/exams/take/${me.in_progress[0].exam_id}`)} />
        )}
      </View>

      <View style={{ padding: 16 }}>
        {/* Quick tiles */}
        <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 10 }}>
          {tiles.map(({ label, icon: Icon, color, go }) => (
            <Pressable key={label} onPress={go} style={({ pressed }) => ({ width: '31.5%', opacity: pressed ? 0.8 : 1 })}>
              <Card style={{ alignItems: 'center', paddingVertical: 16 }}>
                <View style={{ width: 42, height: 42, borderRadius: 13, backgroundColor: color + '22', alignItems: 'center', justifyContent: 'center' }}>
                  <Icon color={color} size={21} />
                </View>
                <Text style={{ color: t.ink, fontWeight: '700', fontSize: 12.5, marginTop: 8 }}>{label}</Text>
              </Card>
            </Pressable>
          ))}
        </View>

        {q.isLoading && <Loading />}
        {q.error && <View style={{ marginTop: 16 }}><ErrorBox error={q.error} onRetry={() => q.refetch()} /></View>}

        {!!me?.live?.length && (
          <>
            <SectionTitle title="Live classes" action="All" onAction={() => router.push('/live')} />
            {me.live.map((s: any) => (
              <Card key={s.room} style={{ marginBottom: 10 }} onPress={() => router.push('/live')}>
                <Row style={{ justifyContent: 'space-between' }}>
                  <View style={{ flex: 1 }}>
                    <Text style={{ color: t.ink, fontWeight: '800' }} numberOfLines={1}>{s.title}</Text>
                    <P muted style={{ fontSize: 12 }}>{dateTime(s.start)} · {s.type}</P>
                  </View>
                  {s.status === 'live' ? <Badge text="● LIVE" tone="red" /> : s.joinable ? <Badge text="Join" tone="green" /> : null}
                </Row>
              </Card>
            ))}
          </>
        )}

        {!!d?.open_exams?.length && (
          <>
            <SectionTitle title="Open papers" action="See all" onAction={() => router.push('/(tabs)/exams')} />
            <ScrollView horizontal showsHorizontalScrollIndicator={false} style={{ marginHorizontal: -16 }} contentContainerStyle={{ paddingHorizontal: 16, gap: 10 }}>
              {d.open_exams.map((e: any) => (
                <Card key={e.id} style={{ width: 230 }} onPress={() => router.push(`/exams/${e.id}`)}>
                  <Badge text={e.type_label} tone={e.practice ? 'green' : 'blue'} />
                  <Text style={{ color: t.ink, fontWeight: '800', fontSize: 15, marginTop: 8 }} numberOfLines={2}>{e.title}</Text>
                  <P muted style={{ fontSize: 12, marginTop: 4 }}>{e.question_count} Qs · {e.practice ? 'untimed' : `${e.duration_minutes} min`} · {e.total_marks} marks</P>
                  {e.best != null && <View style={{ marginTop: 10 }}><Progress value={e.best} /></View>}
                </Card>
              ))}
            </ScrollView>
          </>
        )}

        {!!me?.recent?.length && (
          <>
            <SectionTitle title="Recent results" action="All" onAction={() => router.push('/results')} />
            <Card padded={false}>
              {me.recent.slice(0, 4).map((r: any, i: number) => (
                <Pressable key={r.attempt_id} onPress={() => router.push(`/exams/result/${r.attempt_id}`)}
                  style={{ padding: 14, flexDirection: 'row', alignItems: 'center', borderTopWidth: i ? 1 : 0, borderTopColor: t.line }}>
                  <View style={{ flex: 1 }}>
                    <Text style={{ color: t.ink, fontWeight: '700' }} numberOfLines={1}>{r.title}</Text>
                    <P muted style={{ fontSize: 12 }}>{timeAgo(r.date)}</P>
                  </View>
                  <Badge text={`${Math.round(r.pct)}%`} tone={r.passed ? 'green' : 'red'} />
                </Pressable>
              ))}
            </Card>
          </>
        )}

        {!token && (
          <Card style={{ marginTop: 20, backgroundColor: t.blueSoft, borderColor: 'transparent' }}>
            <H2>Free account, more power</H2>
            <P muted style={{ marginTop: 4 }}>Sit timed exams with instant marking, join live classes, save your code and diagrams, and get an AI tutor that knows your weak topics.</P>
            <Row style={{ marginTop: 12 }}>
              <Button title="Create account" onPress={() => router.push('/(auth)/register')} />
              <Button title="Sign in" kind="secondary" onPress={() => router.push('/(auth)/login')} />
            </Row>
          </Card>
        )}

        {!!d?.community?.length && (
          <>
            <SectionTitle title="Community" action="Open" onAction={() => router.push('/(tabs)/community')} />
            {d.community.map((p: any) => (
              <Card key={p.slug} style={{ marginBottom: 10 }} onPress={() => router.push(`/community/${p.slug}`)}>
                <Text style={{ color: t.ink, fontWeight: '700' }} numberOfLines={2}>{p.solved ? '✅ ' : ''}{p.title}</Text>
                <P muted style={{ fontSize: 12, marginTop: 4 }}>{p.author} · {p.replies ?? 0} replies · {timeAgo(p.last_activity)}</P>
              </Card>
            ))}
          </>
        )}

        {!!d?.announcements?.length && (
          <>
            <SectionTitle title="Announcements" />
            {d.announcements.slice(0, 3).map((a: any) => (
              <Card key={a.id} style={{ marginBottom: 10 }}>
                <Text style={{ color: t.ink, fontWeight: '800' }}>{a.title}</Text>
                <P muted style={{ marginTop: 4 }} numberOfLines={4}>{a.content}</P>
              </Card>
            ))}
          </>
        )}

        {!!d?.blog?.length && (
          <>
            <SectionTitle title="From the blog" action="All" onAction={() => router.push('/blog')} />
            {d.blog.slice(0, 3).map((b: any) => (
              <Card key={b.slug} padded={false} style={{ marginBottom: 10, overflow: 'hidden' }} onPress={() => router.push(`/blog/${b.slug}`)}>
                {b.image ? <Image source={{ uri: b.image }} style={{ width: '100%', height: 140 }} /> : null}
                <View style={{ padding: 14 }}>
                  <Badge text={b.category || 'Article'} />
                  <Text style={{ color: t.ink, fontWeight: '800', marginTop: 6 }}>{b.title}</Text>
                </View>
              </Card>
            ))}
          </>
        )}

        {d?.stats && (
          <Card style={{ marginTop: 20, backgroundColor: brand.navy, borderColor: brand.navy }}>
            <Row style={{ justifyContent: 'space-around' }}>
              {[[d.stats.students, 'students'], [d.stats.attempts, 'papers marked'], [d.stats.resources, 'downloads']].map(([v, l]) => (
                <View key={String(l)} style={{ alignItems: 'center' }}>
                  <Text style={{ color: '#fff', fontWeight: '800', fontSize: 20 }}>{v}</Text>
                  <Text style={{ color: '#94a3b8', fontSize: 11 }}>{l}</Text>
                </View>
              ))}
            </Row>
          </Card>
        )}
      </View>
    </Screen>
  );
}
