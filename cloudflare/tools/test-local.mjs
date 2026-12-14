// 本地验证：不开 wrangler、不花 CPU 额度，直接在 Node 里跑一遍 Worker 用到的聚合逻辑。
//
//   node tools/test-local.mjs
//
// 三个阶段：
//   1. 真实抓取 35 个源，检查聚类结果和前端要的字段
//   2. 模拟全部 304，验证 ETag 复用逻辑没把数据弄丢
//   3. 模拟部分源挂掉，验证降级行为
import { buildSnapshot } from '../src/aggregate.js';
import { SOURCES } from '../src/sources.js';

const RESET = '\x1b[0m';
const RED = '\x1b[31m';
const GREEN = '\x1b[32m';
const DIM = '\x1b[2m';

let failures = 0;
function check(name, ok, detail) {
  if (!ok) failures++;
  const tag = ok ? `${GREEN}PASS${RESET}` : `${RED}FAIL${RESET}`;
  console.log(`  ${tag}  ${name}${detail ? `  ${DIM}${detail}${RESET}` : ''}`);
}

async function phase1() {
  console.log('\n[1] 真实抓取');
  const started = Date.now();
  const { snapshot, etags } = await buildSnapshot({});
  const wall = ((Date.now() - started) / 1000).toFixed(1);

  const s = snapshot.stats;
  console.log(`  ${s.sourcesOk}/${s.sourcesTotal} 源 · ${s.items} 条 · ${s.stories} 事件（多源 ${s.multiSource}）· ${wall}s · 数据 ${(JSON.stringify(snapshot).length / 1024).toFixed(0)} KB`);

  check('抓通源数 ≥ 30', s.sourcesOk >= 30, `${s.sourcesOk}`);
  check('条目数 ≥ 400', s.items >= 400, `${s.items}`);
  check('事件数 ≥ 250', s.stories >= 250, `${s.stories}`);
  check('多源事件 ≥ 20', s.multiSource >= 20, `${s.multiSource}`);

  const failed = snapshot.sources.filter((x) => !x.ok);
  if (failed.length) console.log(`  ${DIM}失败：${failed.map((f) => f.short + '(' + f.error + ')').join(', ')}${RESET}`);
  const slow = snapshot.sources.slice().sort((a, b) => b.elapsed - a.elapsed).slice(0, 3);
  console.log(`  ${DIM}最慢：${slow.map((s) => s.short + ' ' + s.elapsed + 's').join(', ')}${RESET}`);

  // 字段完整性 —— 前端直接吃这个 JSON，少一个字段就白屏
  const story = snapshot.stories[0];
  const item = story.items[0];
  const storyKeys = ['id', 'title', 'lead', 'ts', 'count', 'sourceCount', 'topic', 'image', 'leads', 'items', 'rank'];
  const itemKeys = ['title', 'url', 'short', 'sourceName', 'source', 'lean', 'ts', 'topic', 'image'];
  check('story 字段齐全', storyKeys.every((k) => story[k] !== undefined), storyKeys.filter((k) => story[k] === undefined).join(',') || '');
  check('item 字段齐全', itemKeys.every((k) => item[k] !== undefined), itemKeys.filter((k) => item[k] === undefined).join(',') || '');
  check('有跳转链接', /^https?:\/\//.test(item.url), item.url.slice(0, 48));
  check('leads 是对象', story.leads && typeof story.leads === 'object');
  check('多源事件合并正确', snapshot.stories.some((x) => x.sourceCount >= 5),
    `最大 ${Math.max(...snapshot.stories.map((x) => x.sourceCount))} 家`);
  check('latest 非空', snapshot.latest.length > 100, `${snapshot.latest.length} 条`);

  console.log('\n  前 5 个事件：');
  for (const st of snapshot.stories.slice(0, 5)) {
    console.log(`  ${String(st.sourceCount).padStart(2)} 家 · ${st.title.slice(0, 64)}`);
  }

  return { snapshot, etags };
}

async function phase2(snapshot, etags) {
  console.log('\n[2] 模拟全部返回 304（内容没变）');
  const before = snapshot.stats.items;
  const notModified = async () => new Response(null, { status: 304, headers: { etag: '"x"' } });
  const { snapshot: second } = await buildSnapshot({
    fetchImpl: notModified,
    previous: snapshot,
    etags,
  });
  check('复用上一条快照', second.stats.items > before * 0.9, `${second.stats.items} vs ${before}`);
  check('没有被误标为失败', second.stats.sourcesOk >= 30, `${second.stats.sourcesOk}`);
  check('事件仍可聚类', second.stats.stories > 200, `${second.stats.stories}`);
}

async function phase3() {
  console.log('\n[3] 模拟部分源挂掉');
  let n = 0;
  const broken = async (url) => {
    if (url.includes('foxnews')) return new Response('blocked', { status: 403 });
    if (url.includes('nytimes')) throw new TypeError('network down');
    n++;
    return new Response('<rss><channel><item><title>Stub headline number ' + n + ' about a rare event</title>' +
      '<link>https://example.com/story-' + n + '</link><pubDate>' + new Date().toUTCString() + '</pubDate></item></channel></rss>',
      { status: 200 });
  };
  const { snapshot } = await buildSnapshot({ fetchImpl: broken });
  const fox = snapshot.sources.find((s) => s.id === 'fox');
  const nyt = snapshot.sources.find((s) => s.id === 'nyt');
  check('403 标记为失败', fox && fox.ok === false, fox && fox.error);
  check('网络异常标记为失败', nyt && nyt.ok === false, nyt && nyt.error);
  check('其余源照常产出', snapshot.stats.items > 10, `${snapshot.stats.items} 条`);
  check('快照结构完整', snapshot.ready === true && Array.isArray(snapshot.stories));
}

async function phase4(snapshot, etags) {
  console.log('\n[4] 退避机制（被拦过的源先别再闯）');
  const cooled = ['nyt', 'cnn', 'fox'];
  const now = Math.floor(Date.now() / 1000);
  const backoff = Object.fromEntries(cooled.map((id) => [id, { failures: 2, retryAt: now + 600 }]));

  const called = [];
  const impl = async (url) => {
    called.push(url);
    return new Response('<rss><channel><item><title>Another rare headline for backoff test</title>' +
      '<link>https://example.com/x' + called.length + '</link><pubDate>' + new Date().toUTCString() +
      '</pubDate></item></channel></rss>', { status: 200 });
  };

  const { snapshot: s2, backoff: next } = await buildSnapshot({ fetchImpl: impl, previous: snapshot, etags, backoff });

  const cooledSources = s2.sources.filter((x) => cooled.includes(x.id));
  check('退避源被标记出来', cooledSources.every((s) => /退避中/.test(s.error)), cooledSources.map((s) => s.short + ':' + s.error).join(' | '));
  const cooledFeeds = SOURCES.filter((s) => cooled.includes(s.id)).map((s) => s.feed);
  check('退避源确实没被请求', cooledFeeds.every((feed) => !called.includes(feed)) && cooledSources.length === 3,
    `跳过了 ${cooledFeeds.length} 个源`);
  check('其余源照常请求', called.length >= 30, `${called.length} 次请求`);
  check('退避状态会延续', cooled.every((id) => next[id] && next[id].retryAt > now));
  check('退避源仍保留旧条目', cooledSources.every((s) => s.ok), cooledSources.map((s) => s.short + ':' + s.ok).join(' '));
}

(async () => {
  const { snapshot, etags } = await phase1();
  await phase2(snapshot, etags);
  await phase3();
  await phase4(snapshot, etags);

  console.log('');
  if (failures) {
    console.log(`${RED}${failures} 项未通过${RESET}`);
    process.exit(1);
  }
  console.log(`${GREEN}全部通过${RESET} —— 这份代码可以直接 wrangler deploy`);
})();
