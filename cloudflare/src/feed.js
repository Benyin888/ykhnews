// RSS 2.0 / Atom 解析 —— 在 Worker 里跑，不能依赖 DOM 或第三方库。
// 做法：先按 <item>/<entry> 切块，再在块内取字段。比写完整 XML 解析器省事且够用。

const ENTITIES = { amp: '&', lt: '<', gt: '>', quot: '"', apos: "'", nbsp: ' ' };

export function decodeEntities(input) {
  if (!input || input.indexOf('&') === -1) return input || '';
  return String(input).replace(/&(#x?[0-9a-fA-F]+|[a-zA-Z][a-zA-Z0-9]*);/g, (whole, body) => {
    if (body[0] === '#') {
      const code = body[1] === 'x' || body[1] === 'X'
        ? parseInt(body.slice(2), 16)
        : parseInt(body.slice(1), 10);
      if (Number.isFinite(code) && code > 0 && code < 0x10ffff) {
        try { return String.fromCodePoint(code); } catch (_) { return whole; }
      }
      return whole;
    }
    const hit = ENTITIES[body.toLowerCase()];
    return hit === undefined ? whole : hit;
  });
}

const TAG_RE = /<[^>]*>/g;
const WS_RE = /\s+/g;

export function cleanText(raw, limit) {
  if (!raw) return '';
  let s = String(raw).replace(/<!\[CDATA\[([\s\S]*?)\]\]>/g, '$1');
  s = decodeEntities(s);
  s = s.replace(TAG_RE, ' ');
  s = decodeEntities(s);      // 有些源把 HTML 又转义了一层
  s = s.replace(WS_RE, ' ').trim();
  if (limit && s.length > limit) {
    let cut = s.slice(0, limit);
    if (cut.lastIndexOf(' ') > limit - 40) cut = cut.slice(0, cut.lastIndexOf(' '));
    s = cut.replace(/[,;:]+$/, '') + '…';
  }
  return s;
}

function tagText(block, names) {
  for (const name of names) {
    const escaped = name.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    const m = block.match(new RegExp('<' + escaped + '(?:\\s[^>]*)?>([\\s\\S]*?)<\\/' + escaped + '>', 'i'));
    if (m && m[1] && m[1].trim()) return m[1];
  }
  return '';
}

function attrOf(attrs, name) {
  const m = attrs.match(new RegExp(name + '\\s*=\\s*"([^"]*)"', 'i'))
    || attrs.match(new RegExp(name + '\\s*=\\s*\'([^\']*)\'', 'i'));
  return m ? decodeEntities(m[1]).trim() : '';
}

function entryLink(block) {
  // Atom: <link rel="alternate" href="..."/>
  const selfClosing = block.match(/<link\b([^>]*)\/?>/gi) || [];
  let fallback = '';
  for (const tag of selfClosing) {
    const attrs = tag.replace(/^<link/i, '').replace(/\/?>$/, '');
    const href = attrOf(attrs, 'href');
    if (!href) continue;
    const rel = (attrOf(attrs, 'rel') || 'alternate').toLowerCase();
    if (rel === 'alternate') return href;
    if (!fallback) fallback = href;
  }
  // RSS: <link>https://…</link>
  const inner = tagText(block, ['link']);
  const text = cleanText(inner).trim();
  if (/^https?:\/\//i.test(text)) return text;
  if (fallback) return fallback;
  const guid = cleanText(tagText(block, ['guid', 'id'])).trim();
  return /^https?:\/\//i.test(guid) ? guid : '';
}

function entryImage(block, bodyHtml) {
  const media = block.match(/<(?:media:content|media:thumbnail|enclosure)\b([^>]*)>/gi) || [];
  for (const tag of media) {
    const attrs = tag.replace(/^<[a-z:]+/i, '').replace(/\/?>$/i, '');
    const url = attrOf(attrs, 'url');
    if (!url || !/^https?:\/\//i.test(url)) continue;
    const type = attrOf(attrs, 'type').toLowerCase();
    const medium = attrOf(attrs, 'medium').toLowerCase();
    if (!type || type.indexOf('image') === 0 || medium === 'image') return url;
  }
  if (bodyHtml) {
    const m = String(bodyHtml).match(/<img[^>]+src=["']([^"']+)["']/i);
    if (m) {
      const url = decodeEntities(m[1]);
      if (/^https?:\/\//i.test(url) && !/pixel/i.test(url) && !/\.svg$/i.test(url)) return url;
    }
  }
  return '';
}

export function parseDate(value) {
  if (!value) return 0;
  const cleaned = cleanText(value).trim();
  if (!cleaned) return 0;
  const t = Date.parse(cleaned);
  return Number.isFinite(t) ? Math.floor(t / 1000) : 0;
}

/**
 * @returns {Array<{title,url,summary,image,published,ts,source}>}
 */
export function parseFeed(xml, source, maxItems = 40) {
  if (!xml || typeof xml !== 'string') return [];
  const blocks = xml.match(/<(item|entry)(?:\s[^>]*)?>[\s\S]*?<\/\1>/gi) || [];
  const out = [];

  for (const block of blocks) {
    const title = cleanText(tagText(block, ['title']));
    if (!title) continue;
    const url = entryLink(block);
    if (!url) continue;

    const body = tagText(block, ['content:encoded', 'encoded', 'content', 'description', 'summary']);
    let summary = cleanText(body, 240);
    if (summary && summary.toLowerCase() === title.toLowerCase()) summary = '';

    const ts = parseDate(tagText(block, ['pubDate', 'published', 'updated', 'dc:date', 'date', 'created']));

    out.push({
      title,
      url,
      summary,
      image: entryImage(block, body),
      published: ts ? new Date(ts * 1000).toISOString() : '',
      ts,
      source: source.id,
    });

    if (out.length >= maxItems) break;
  }
  return out;
}
