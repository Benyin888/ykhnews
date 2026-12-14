// 抓取 + 归并 + 聚类，产出前端直接可用的快照。
// 这个模块不碰 Workers API，所以能在 Node 里直接跑测试（见 tools/test-local.mjs）。

import { SOURCES } from './sources.js';
import { parseFeed } from './feed.js';
import { prepare, clusterItems, collapse, storyRank, classifyTopic } from './cluster.js';

const UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36';
// 实测：往 UA 里加自定义后缀、或者加 x-client 之类的头，会让 Newsweek(406)、Guardian(403)、
// Federalist(403) 直接拒掉。RSS 阅读器用标准浏览器 UA 是惯例，所以这里不额外加标识头。
const HEADERS = {
  'user-agent': UA,
  accept: 'application/rss+xml, application/atom+xml, application/xml, text/xml, */*',
  'accept-language': 'en-US,en;q=0.9',
};

export const MAX_AGE_HOURS = 36;
export const MAX_ITEMS_PER_FEED = 40;
const FETCH_TIMEOUT_MS = 12000;
const CONCURRENCY = 12;

async function fetchOnce(source, fetchImpl, etag) {
  const started = Date.now();
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), FETCH_TIMEOUT_MS);
  try {
    const headers = { ...HEADERS };
    if (etag) headers['if-none-match'] = etag;

    const res = await fetchImpl(source.feed, { headers, signal: controller.signal, redirect: 'follow' });
    const elapsed = (Date.now() - started) / 1000;

    if (res.status === 304) {
      return { source, items: [], etag, notModified: true, error: null, elapsed };
    }
    if (!res.ok) {
      return { source, items: [], error: 'HTTP ' + res.status, elapsed };
    }
    const xml = await res.text();
    const items = parseFeed(xml, source, MAX_ITEMS_PER_FEED);
    return {
      source,
      items,
      etag: res.headers.get('etag') || '',
      error: items.length ? null : '解析后没有条目',
      elapsed,
    };
  } catch (err) {
    const name = err && err.name === 'AbortError' ? '超时' : (err && err.name) || 'Error';
    const message = (err && err.message) || String(err);
    return { source, items: [], error: (name + ': ' + message).slice(0, 80), elapsed: (Date.now() - started) / 1000 };
  } finally {
    clearTimeout(timer);
  }
}

async function fetchSource(source, fetchImpl, etag) {
  const first = await fetchOnce(source, fetchImpl, etag);
  const transient = first.error && /^(超时|AbortError|TypeError|Error)/.test(first.error);
  if (!transient) return first;
  await new Promise((r) => setTimeout(r, 800));
  return fetchOnce(source, fetchImpl, etag);
}

function groupBySource(snapshot) {
  const map = new Map();
  if (!snapshot || !Array.isArray(snapshot.latest)) return map;
  for (const item of snapshot.latest) {
    if (!map.has(item.source)) map.set(item.source, []);
    map.get(item.source).push(item);
  }
  return map;
}

/** 上一次每个源「去重前」抓到多少条 —— 304 时用它判断这个源到底有没有内容。 */
function previousCounts(snapshot) {
  const map = new Map();
  if (!snapshot || !Array.isArray(snapshot.sources)) return map;
  for (const s of snapshot.sources) map.set(s.id, s.count || 0);
  return map;
}

/**
 * @param {object} opts
 * @param {Function} [opts.fetchImpl]
 * @param {object|null} [opts.previous] 上一次的快照，用于 304 时复用条目
 * @param {object} [opts.etags] 上次记下的 etag
 */
export async function buildSnapshot(opts = {}) {
  const fetchImpl = opts.fetchImpl || fetch;
  const previous = opts.previous || null;
  const etags = opts.etags || {};
  const prevBackoff = opts.backoff || {};
  const previousBySource = groupBySource(previous);
  const prevCounts = previousCounts(previous);

  const started = Date.now();
  const now = Math.floor(started / 1000);

  // 被某个站拦了就先别硬闯：失败的源按指数退避，最长 2 小时内不再请求
  const active = [];
  const cooled = [];
  for (const source of SOURCES) {
    const entry = prevBackoff[source.id];
    if (entry && entry.retryAt > now) cooled.push({ source, entry });
    else active.push(source);
  }

  const results = [];
  for (let i = 0; i < active.length; i += CONCURRENCY) {
    const batch = active.slice(i, i + CONCURRENCY);
    const settled = await Promise.all(batch.map((s) => fetchSource(s, fetchImpl, etags[s.id])));
    results.push(...settled);
  }

  const items = [];
  const sources = [];
  const nextEtags = {};
  const nextBackoff = {};

  // 退避中的源：不请求，直接沿用上一次的条目
  for (const { source, entry } of cooled) {
    nextBackoff[source.id] = entry;
    if (etags[source.id]) nextEtags[source.id] = etags[source.id];
    const rows = (previousBySource.get(source.id) || []).map((it) => ({ ...it, source: source.id }));
    const ok = rows.length > 0 || (prevCounts.get(source.id) || 0) > 0;
    sources.push({
      id: source.id, name: source.name, short: source.short, lean: source.lean, home: source.home,
      ok,
      error: '退避中（' + Math.max(1, Math.round((entry.retryAt - now) / 60)) + ' 分钟后再试）',
      count: rows.length,
      elapsed: 0,
    });
    for (const row of rows) {
      row.lean = source.lean; row.sourceName = source.name; row.short = source.short;
      row.home = source.home; row.source = source.id;
      if (!row.topic) row.topic = classifyTopic(row.title, row.summary || '');
      items.push(row);
    }
  }

  for (const result of results) {
    const { source } = result;
    if (result.etag) nextEtags[source.id] = result.etag;

    let rows = result.items;
    let ok = result.error === null && rows.length > 0;

    // 304：内容没变，用上一次抓到的条目
    if (result.notModified) {
      rows = (previousBySource.get(source.id) || []).map((it) => ({ ...it, source: source.id }));
      // 上一次这个源有内容就算成功，哪怕它的条目在去重时被同集团其它源抢走了
      ok = rows.length > 0 || (prevCounts.get(source.id) || 0) > 0;
      delete nextBackoff[source.id];
    } else if (ok) {
      delete nextBackoff[source.id];
    } else {
      const prevFails = (prevBackoff[source.id] && prevBackoff[source.id].failures) || 0;
      const failures = prevFails + 1;
      const delay = Math.min(600 * Math.pow(2, failures - 1), 7200);   // 10min → 20 → 40 → … 上限 2h
      nextBackoff[source.id] = { failures, retryAt: now + delay };
    }

    sources.push({
      id: source.id,
      name: source.name,
      short: source.short,
      lean: source.lean,
      home: source.home,
      ok,
      error: result.notModified && !ok ? '304 但本地没有缓存' : result.error,
      count: rows.length,
      elapsed: Math.round(result.elapsed * 100) / 100,
    });

    for (const row of rows) {
      row.lean = source.lean;
      row.sourceName = source.name;
      row.short = source.short;
      row.home = source.home;
      row.source = source.id;
      if (!row.topic) row.topic = classifyTopic(row.title, row.summary || '');
      items.push(row);
    }
  }

  // 去重：同一 URL 只留一条
  const byUrl = new Map();
  for (const item of items) {
    const key = item.url.split('?')[0].replace(/\/+$/, '');
    const prev = byUrl.get(key);
    if (!prev || item.ts > prev.ts) byUrl.set(key, item);
  }

  // 过期过滤
  const fresh = [];
  for (const item of byUrl.values()) {
    if (item.ts && now - item.ts <= MAX_AGE_HOURS * 3600) fresh.push(item);
  }

  prepare(fresh);
  const clusters = clusterItems(fresh);
  const stories = collapse(clusters);
  stories.sort((a, b) => storyRank(b, now, MAX_AGE_HOURS) - storyRank(a, now, MAX_AGE_HOURS));
  stories.forEach((s, i) => { s.rank = i + 1; });

  const latest = fresh.slice().sort((a, b) => b.ts - a.ts).slice(0, 600);

  // 只发前端用得到的字段
  const keep = ['title', 'url', 'short', 'sourceName', 'source', 'lean', 'ts', 'topic', 'image'];
  const trim = (it) => {
    const out = {};
    for (const k of keep) out[k] = it[k] === undefined ? '' : it[k];
    return out;
  };
  for (const s of stories) s.items = s.items.map(trim);
  const latestTrimmed = latest.map(trim);

  const sourcesOk = sources.filter((s) => s.ok).length;

  const snapshot = {
    ready: true,
    generatedAt: new Date(started).toISOString(),
    generatedTs: now,
    tookMs: Date.now() - started,
    windowHours: MAX_AGE_HOURS,
    runtime: 'cloudflare-worker',
    stats: {
      sourcesOk,
      sourcesTotal: sources.length,
      items: fresh.length,
      stories: stories.length,
      multiSource: stories.filter((s) => s.sourceCount > 1).length,
      backoff: cooled.length,
    },
    sources,
    stories,
    latest: latestTrimmed,
  };

  return { snapshot, etags: nextEtags, backoff: nextBackoff };
}
