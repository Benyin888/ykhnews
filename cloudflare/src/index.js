// Cloudflare Worker 入口：同时承担三件事
//   1. 托管静态前端（assets，直接指向 ../static，不复制文件）
//   2. 提供 /api/stories 给页面读
//   3. cron 每 10 分钟抓一次，把结果写进 KV
import { buildSnapshot } from './aggregate.js';

const SNAPSHOT_KEY = 'snapshot';
const ETAG_KEY = 'etags';
const BACKOFF_KEY = 'backoff';
const MARKETS_KEY = 'markets_html';
const TRENDING_KEY = 'trending_html';
const VIDEOS_KEY = 'videos_html';

// 顶部行情条/1 分钟刷新：与 markets_build.py 的 QUOTE_SYMBOLS 保持一致
const QUOTE_SYMBOLS = [
  ['.DJI', 'DJIA'], ['.SPX', 'S&P 500'], ['.IXIC', 'NASDAQ'], ['.VIX', 'VIX'],
  ['US10Y', 'US 10-YR'], ['@CL.1', 'OIL'], ['@GC.1', 'GOLD'], ['@S.1', 'SOYBEAN'],
  ['BTC=', 'BITCOIN'], ['.SSEC', 'SHANGHAI'], ['.SZSC', 'SHENZHEN'], ['.HSI', 'HANG SENG'],
  ['CNY=', 'USD/CNY'],
];
const QUOTE_UPSTREAM = 'https://quote.cnbc.com/quote-html-webservice/restQuote/symbolType/symbol?symbols=';

async function handleQuotes() {
  const cache = typeof caches !== 'undefined' ? caches.default : null;
  const cacheKey = new Request('https://sortwater.internal/api/quotes');
  if (cache) {
    const hit = await cache.match(cacheKey);
    if (hit) return hit;
  }
  let upstream;
  try {
    const syms = QUOTE_SYMBOLS.map(function (s) { return encodeURIComponent(s[0]); }).join('|');
    upstream = await fetch(QUOTE_UPSTREAM + syms, {
      headers: {
        'user-agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36',
        'accept': '*/*',
        'referer': 'https://www.marketwatch.com/',
      },
    });
  } catch (err) {
    return json({ ok: false, error: 'upstream_failed' }, 502, 'no-store');
  }
  if (!upstream.ok) return json({ ok: false, error: 'upstream_' + upstream.status }, 502, 'no-store');
  const data = await upstream.json().catch(function () { return null; });
  const rows = (data && data.FormattedQuoteResult && data.FormattedQuoteResult.FormattedQuote) || [];
  const by = {};
  rows.forEach(function (r) { if (r && r.symbol) by[r.symbol] = r; });
  const quotes = QUOTE_SYMBOLS.map(function (pair) {
    const r = by[pair[0]];
    if (!r || r.last == null) return null;
    return { symbol: pair[0], label: pair[1], last: r.last, pct: r.change_pct || '' };
  }).filter(Boolean);
  if (!quotes.length) return json({ ok: false, error: 'no_data' }, 502, 'no-store');
  const resp = json({ ok: true, asOf: new Date().toISOString(), quotes: quotes }, 200, 'public, max-age=60');
  if (cache) {
    try { await cache.put(cacheKey, resp.clone()); } catch (_) { /* 边缘缓存不可用时跳过 */ }
  }
  return resp;
}

function json(payload, status = 200, cache = 'no-store') {
  return new Response(JSON.stringify(payload), {
    status,
    headers: {
      'content-type': 'application/json; charset=utf-8',
      'cache-control': cache,
    },
  });
}

function text(body, type = 'text/plain; charset=utf-8', cache = 'public, max-age=300') {
  return new Response(body, {
    headers: { 'content-type': type, 'cache-control': cache },
  });
}

function xmlEsc(s) {
  return String(s == null ? '' : s)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;').replace(/'/g, '&apos;');
}

// canonical / og:url / og:image / apple-touch-icon 用请求域名拼成绝对地址（换域名自动生效）
function htmlWithSeo(html, url) {
  if (!html || html.indexOf('</head>') === -1) return html;
  const origin = url.origin;
  html = html.replace(/<link rel="canonical" href="([^"]*)"/, function (m, href) {
    let abs = href;
    try { abs = new URL(href, origin + '/').href; } catch (_) {}
    return '<link rel="canonical" href="' + abs + '"';
  });
  if (html.indexOf('property="og:url"') === -1) {
    const pagePath = (url.pathname === '/' || url.pathname === '/index.html') ? '/' : url.pathname;
    html = html.replace('<meta property="og:site_name" content="Sortwater" />',
      '<meta property="og:site_name" content="Sortwater" />\n'
      + '<meta property="og:url" content="' + origin + pagePath + '" />');
  }
  html = html.replace(/content="og-image\.png"/g, 'content="' + origin + '/og-image.png"');
  html = html.replace(/href="apple-touch-icon\.png"/g, 'href="' + origin + '/apple-touch-icon.png"');
  return html;
}

function safeParse(raw, fallback) {
  if (!raw) return fallback;
  try { return JSON.parse(raw); } catch (_) { return fallback; }
}

async function refresh(env) {
  const [prevRaw, etagRaw, backoffRaw] = await Promise.all([
    env.SORTWATER.get(SNAPSHOT_KEY),
    env.SORTWATER.get(ETAG_KEY),
    env.SORTWATER.get(BACKOFF_KEY),
  ]);

  const { snapshot, etags, backoff } = await buildSnapshot({
    previous: safeParse(prevRaw, null),
    etags: safeParse(etagRaw, {}),
    backoff: safeParse(backoffRaw, {}),
  });

  await Promise.all([
    env.SORTWATER.put(SNAPSHOT_KEY, JSON.stringify(snapshot)),
    env.SORTWATER.put(ETAG_KEY, JSON.stringify(etags)),
    env.SORTWATER.put(BACKOFF_KEY, JSON.stringify(backoff)),
  ]);

  return snapshot;
}

export default {
  /**
   * Cron Trigger 的入口。频率在 wrangler.toml 的 [triggers] 里配置。
   * cron 的 wall time 上限是 15 分钟，足够跑完 35 个源；
   * 真正的限制是 CPU：免费版 10ms 跑不完解析和聚类，需要 Workers Paid。
   */
  async scheduled(controller, env, ctx) {
    const started = Date.now();
    try {
      const snapshot = await refresh(env);
      console.log('[sortwater] cron 完成 %s · %d/%d 源 · %d 条 · %d 事件 · 退避 %d · %dms',
        controller.cron, snapshot.stats.sourcesOk, snapshot.stats.sourcesTotal,
        snapshot.stats.items, snapshot.stats.stories, snapshot.stats.backoff || 0,
        Date.now() - started);
    } catch (err) {
      // 失败时保留上一次的快照，不要把站点弄空
      console.error('[sortwater] cron 失败，保留旧快照：', err && err.stack ? err.stack : err);
    }
  },

  async fetch(request, env, ctx) {
    const url = new URL(request.url);

    if (url.pathname === '/api/stories') {
      const raw = await env.SORTWATER.get(SNAPSHOT_KEY);
      if (!raw) {
        return json({ ready: false, message: '首次抓取还没完成，请稍候…' }, 200);
      }
      // 让 Cloudflare 边缘缓存 2 分钟，减少 KV 读取
      return new Response(raw, {
        headers: {
          'content-type': 'application/json; charset=utf-8',
          'cache-control': url.searchParams.has('fresh') ? 'no-store' : 'public, max-age=120',
        },
      });
    }

    if (url.pathname === '/api/health') {
      const raw = await env.SORTWATER.get(SNAPSHOT_KEY);
      return json({ ok: true, ready: !!raw });
    }

    if (url.pathname === '/api/quotes') {
      return handleQuotes();
    }

    // ---- SEO 端点：用请求的 origin 拼绝对地址，以后换域名也不用改代码 ----
    if (url.pathname === '/robots.txt') {
      const body = 'User-agent: *\nAllow: /\nDisallow: /api/\n\nSitemap: ' + url.origin + '/sitemap.xml\n';
      return text(body, 'text/plain; charset=utf-8', 'public, max-age=3600');
    }

    if (url.pathname === '/sitemap.xml') {
      const raw = await env.SORTWATER.get(SNAPSHOT_KEY);
      let lastmod = '';
      if (raw) {
        try {
          const lm = JSON.parse(raw).generatedAt;
          if (lm) lastmod = '    <lastmod>' + xmlEsc(lm) + '</lastmod>\n';
        } catch (_) { /* 快照还没生成，lastmod 留空 */ }
      }
      const pages = [
        ['/', '1.0', 'hourly', lastmod],
        ['/tech.html', '0.8', 'daily', ''],
        ['/bio.html', '0.8', 'daily', ''],
        ['/markets.html', '0.9', 'hourly', ''],
        ['/trending.html', '0.9', 'hourly', ''],
        ['/videos.html', '0.9', 'hourly', ''],
      ];
      const body = '<?xml version="1.0" encoding="UTF-8"?>\n'
        + '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + pages.map(function (p) {
            return '  <url>\n    <loc>' + xmlEsc(url.origin + p[0]) + '</loc>\n' + p[3]
              + '    <changefreq>' + p[2] + '</changefreq>\n    <priority>' + p[1] + '</priority>\n  </url>\n';
          }).join('')
        + '</urlset>\n';
      return text(body, 'application/xml; charset=utf-8', 'public, max-age=600');
    }

    if (url.pathname === '/feed.xml') {
      const raw = await env.SORTWATER.get(SNAPSHOT_KEY);
      let items = [];
      if (raw) {
        try { items = (JSON.parse(raw).latest || []).slice(0, 40); } catch (_) { items = []; }
      }
      const xml = '<?xml version="1.0" encoding="UTF-8"?>\n'
        + '<rss version="2.0"><channel>\n'
        + '<title>Sortwater · News, Sorted</title>\n'
        + '<link>' + xmlEsc(url.origin + '/') + '</link>\n'
        + '<description>News, tech, bio, markets and trending from U.S. and Chinese sources, sorted by story.</description>\n'
        + '<language>en-us</language>\n'
        + items.map(function (it) {
            return '<item><title>' + xmlEsc(it.title) + '</title>'
              + '<link>' + xmlEsc(it.url) + '</link>'
              + '<guid isPermaLink="true">' + xmlEsc(it.url) + '</guid>'
              + '<pubDate>' + new Date((it.ts || 0) * 1000).toUTCString() + '</pubDate>'
              + '<source>' + xmlEsc(it.short || it.sourceName || '') + '</source></item>\n';
          }).join('')
        + '</channel></rss>\n';
      return text(xml, 'application/rss+xml; charset=utf-8', 'public, max-age=300');
    }

    if (url.pathname === '/api/refresh') {
      // 手动刷新会消耗 CPU 额度，默认关闭；要开就在 wrangler 里设 REFRESH_TOKEN
      const token = env.REFRESH_TOKEN;
      if (!token) return json({ error: '手动刷新未启用' }, 403);
      const auth = request.headers.get('authorization') || '';
      if (auth !== 'Bearer ' + token) return json({ error: 'token 不对' }, 401);

      const started = Date.now();
      const snapshot = await refresh(env);
      return json({
        ok: true,
        tookMs: Date.now() - started,
        generatedAt: snapshot.generatedAt,
        stats: snapshot.stats,
      });
    }

    // /trending.html：优先返回 KV 里最新的热搜页
    if (url.pathname === '/trending.html') {
      const raw = await env.SORTWATER.get(TRENDING_KEY);
      if (raw) {
        return new Response(htmlWithSeo(raw, url), {
          headers: { 'content-type': 'text/html; charset=utf-8', 'cache-control': 'public, max-age=120' },
        });
      }
      const asset = await env.ASSETS.fetch(request);
      if ((asset.headers.get('content-type') || '').indexOf('text/html') === -1) return asset;
      return new Response(htmlWithSeo(await asset.text(), url), {
        headers: { 'content-type': 'text/html; charset=utf-8', 'cache-control': 'public, max-age=120' },
      });
    }

    // /markets.html：优先返回 KV 里最新的日报（每 10 分钟刷新），没有就回退到静态文件
    if (url.pathname === '/markets.html') {
      const raw = await env.SORTWATER.get(MARKETS_KEY);
      if (raw) {
        return new Response(htmlWithSeo(raw, url), {
          headers: {
            'content-type': 'text/html; charset=utf-8',
            'cache-control': 'public, max-age=120',
          },
        });
      }
      const asset = await env.ASSETS.fetch(request);
      if ((asset.headers.get('content-type') || '').indexOf('text/html') === -1) return asset;
      return new Response(htmlWithSeo(await asset.text(), url), {
        headers: { 'content-type': 'text/html; charset=utf-8', 'cache-control': 'public, max-age=120' },
      });
    }

    // /videos.html：优先返回 KV 里最新的热门视频页
    if (url.pathname === '/videos.html') {
      const raw = await env.SORTWATER.get(VIDEOS_KEY);
      if (raw) {
        return new Response(htmlWithSeo(raw, url), {
          headers: { 'content-type': 'text/html; charset=utf-8', 'cache-control': 'public, max-age=120' },
        });
      }
      const asset = await env.ASSETS.fetch(request);
      if ((asset.headers.get('content-type') || '').indexOf('text/html') === -1) return asset;
      return new Response(htmlWithSeo(await asset.text(), url), {
        headers: { 'content-type': 'text/html; charset=utf-8', 'cache-control': 'public, max-age=120' },
      });
    }

    // 静态栏目页：让 canonical / og:url / og:image 变成绝对地址
    const htmlPaths = ['/', '/index.html', '/tech.html', '/bio.html'];
    if ((request.method === 'GET' || request.method === 'HEAD') && htmlPaths.indexOf(url.pathname) !== -1) {
      const asset = await env.ASSETS.fetch(request);
      if ((asset.headers.get('content-type') || '').indexOf('text/html') === -1) return asset;
      return new Response(htmlWithSeo(await asset.text(), url), {
        headers: { 'content-type': 'text/html; charset=utf-8', 'cache-control': 'public, max-age=120' },
      });
    }

    if (request.method === 'GET' || request.method === 'HEAD') {
      return env.ASSETS.fetch(request);
    }
    return json({ error: 'not found' }, 404);
  },
};
