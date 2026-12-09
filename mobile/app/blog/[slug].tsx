import { Image, Share, Text, View } from 'react-native';
import { useLocalSearchParams } from 'expo-router';
import { useQuery } from '@tanstack/react-query';
import { Share2 } from 'lucide-react-native';
import { api } from '../../lib/api';
import { timeAgo } from '../../lib/format';
import { useTheme } from '../../lib/theme';
import { Badge, ErrorBox, Header, IconButton, Loading, Markdown, P, Screen } from '../../components/ui';

/** Blog posts are stored as HTML on the website; show them as clean text. */
function htmlToText(html: string) {
  return html
    .replace(/<\s*(br|\/p|\/h\d|\/li|\/div)\s*\/?>/gi, '\n\n')
    .replace(/<li[^>]*>/gi, '- ')
    .replace(/<(strong|b)>([\s\S]*?)<\/\1>/gi, '**$2**')
    .replace(/<code>([\s\S]*?)<\/code>/gi, '`$1`')
    .replace(/<[^>]+>/g, '')
    .replace(/&nbsp;/g, ' ').replace(/&amp;/g, '&').replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&quot;/g, '"').replace(/&#39;/g, "'")
    .replace(/\n{3,}/g, '\n\n').trim();
}

export default function BlogPost() {
  const { slug } = useLocalSearchParams<{ slug: string }>();
  const t = useTheme();
  const q = useQuery({ queryKey: ['blog', slug], queryFn: () => api.get(`/blog/${slug}/`) });
  const b = q.data;
  return (
    <Screen padded={false}>
      <Header title="Article" back right={b ? <IconButton icon={<Share2 color={t.ink} size={20} />} onPress={() => Share.share({ message: `${b.title} — ${b.url}` })} /> : undefined} />
      {q.isLoading && <Loading />}
      {q.error && <View style={{ padding: 16 }}><ErrorBox error={q.error} /></View>}
      {b && (
        <View>
          {b.image && <Image source={{ uri: b.image }} style={{ width: '100%', height: 220 }} />}
          <View style={{ padding: 16 }}>
            <Badge text={b.category || 'Article'} />
            <Text style={{ color: t.ink, fontSize: 24, fontWeight: '800', marginTop: 8, letterSpacing: -0.5 }}>{b.title}</Text>
            <P muted style={{ marginTop: 4, marginBottom: 14, fontSize: 12 }}>{b.author} · {timeAgo(b.date)}</P>
            <Markdown text={htmlToText(b.content)} />
          </View>
        </View>
      )}
    </Screen>
  );
}
