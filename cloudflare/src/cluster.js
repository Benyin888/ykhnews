// 事件聚类 —— 与上一级目录的 aggregator.py 保持同一套参数。
// 改这里的阈值时，记得同步改 Python 版，否则两个环境会给出不一样的分组。

const STOP = new Set(`a an the and or but if then than that this these those of in on at to for from by with as
is are was were be been being it its he she they we you i not no nor so such very can could
would should may might must will just about into over after before more most other some any
what which who whom when where why how all both each few many own same too also there here
their his her your our us them him has have had do does did done gets get got says said say
new now amid via out up down off again once per one two three first last year years day days
today still yet even back top told according report reports reported news update updates
who what when where why how s t`.split(/\s+/));

// 弱信息词：政治新闻里天天出现，不能证明「同一件事」
const GENERIC = new Set(`senate house congress court supreme justice judge judicial law bill act federal government
administration president presidential official officials agency department report reports
state states national nation america american americans united washington white city
police police say week live update updates breaking new news video watch opinion analysis
people power first last next day days time times year years today tomorrow yesterday
two three four one million billion percent number best top big high low more most less
make makes made get gets got take takes taken come comes came go goes going find finds
want wants need needs use used using work works help helps keep keeps show shows
former another several many some what who why how when where which
plan plans move moves deal deals talk talks leader leaders chief official
political politics party campaign race poll polls voter voters
world international global foreign local regional
case cases matter matters issue issues problem problems question questions
new year check look looks review report reported announce announced
according told tell tells statement statements comment comments
january february march april may june july august september october november december
monday tuesday wednesday thursday friday saturday sunday morning afternoon evening night`.split(/\s+/));

// 新闻高频概念归一化
const SYNONYMS = {
  killed: 'die', kill: 'die', kills: 'die', killing: 'die', dead: 'die',
  death: 'die', deaths: 'die', fatal: 'die', dies: 'die', died: 'die',
  slain: 'die', fatalities: 'die',
  shooting: 'shoot', shot: 'shoot', shooter: 'shoot', shoots: 'shoot',
  gunman: 'shoot', gunmen: 'shoot', gunfire: 'shoot',
  injured: 'hurt', injury: 'hurt', injuries: 'hurt', wounded: 'hurt',
  wound: 'hurt', hurt: 'hurt',
  telling: 'say', said: 'say', tells: 'say', told: 'say', announces: 'say',
  announced: 'say', statement: 'say',
  passes: 'pass', passed: 'pass', passing: 'pass', approved: 'pass', approves: 'pass',
  rejects: 'reject', rejected: 'reject', blocks: 'reject', blocked: 'reject',
  averted: 'avoid', averts: 'avoid', avoids: 'avoid', avoided: 'avoid',
  prevent: 'avoid', prevents: 'avoid', prevented: 'avoid',
  votes: 'vote', voted: 'vote', voting: 'vote', ballot: 'vote',
  elections: 'election', electoral: 'election',
  resigns: 'resign', resigned: 'resign', resignation: 'resign',
  quit: 'resign', quits: 'resign', steps: 'resign',
  indicted: 'charge', indictment: 'charge', charges: 'charge', charged: 'charge',
  convicted: 'convict', conviction: 'convict', verdict: 'convict',
  ruling: 'rule', ruled: 'rule', rules: 'rule',
  shutdown: 'shutdown', shutdowns: 'shutdown', closure: 'shutdown',
  closes: 'shutdown', closed: 'shutdown',
  tariffs: 'tariff', tariff: 'tariff',
  prices: 'price', pricing: 'price',
  crash: 'crash', crashed: 'crash', crashes: 'crash', collision: 'crash',
  fire: 'fire', fires: 'fire', blaze: 'fire',
  meeting: 'meet', meets: 'meet', met: 'meet',
  leaves: 'leave', left: 'leave', departs: 'leave', exits: 'leave',
  urges: 'urge', urged: 'urge', calls: 'urge', called: 'urge',
  denies: 'deny', denied: 'deny',
};

export const TOPICS = {
  politics: `election elections vote voter voters senate congress house democrat democrats
    republican republicans gop trump biden harris white house governor campaign ballot
    supreme court ruling law bill legislation immigration border cabinet impeachment
    primary poll polls politics policy shutdown spending federal`,
  world: `ukraine russia china israel gaza hamas iran iranian nato europe european war
    military strike missile troops ceasefire peace summit venezuela taiwan north korea
    afghanistan syria lebanon hong kong india pakistan embassy kyiv`,
  business: `stock stocks market markets economy economic inflation fed reserve
    interest rate earnings revenue profit company companies jobs layoffs unemployment
    tariff tariffs trade oil prices gas banks bank mortgage housing crypto bitcoin
    wall street nasdaq dow billion million business`,
  tech: `ai artificial intelligence openai chatgpt google apple meta microsoft amazon
    nvidia chip chips semiconductor robot robots tesla spacex nasa space launch iphone
    android software cyber hack hacker data breach algorithm internet social media tech`,
  sports: `nfl nba mlb nhl soccer fifa cup olympics olympic game games coach season
    playoff playoffs touchdown quarterback team teams player players league championship
    tournament match score striker boxing tennis golf jets yankees`,
  culture: `film movie movies hollywood album song singer actor actress director netflix
    streaming tv show series broadway museum art artist book books novel author fashion
    celebrity grammy oscar emmy`,
  health: `health disease virus vaccine outbreak cancer hospital doctor doctors patients
    cdc fda drug drugs study research scientists science climate weather hurricane fire
    wildfire earthquake epidemic mental measles flu`,
};

const TOPIC_WORDS = Object.fromEntries(
  Object.entries(TOPICS).map(([k, v]) => [k, new Set(v.split(/\s+/))])
);

const TOKEN_RE = /[a-z0-9']+/g;
const WORD_RE = /[a-z']+/g;

export function stem(word) {
  if (word.length <= 4) return word;
  const rules = [["'s", ''], ['ies', 'y'], ['ied', 'y'], ['ing', ''], ['ers', 'er'], ['ed', ''], ['es', ''], ['s', '']];
  for (const [suffix, repl] of rules) {
    if (word.endsWith(suffix) && word.length - suffix.length >= 4) {
      const candidate = word.slice(0, word.length - suffix.length) + repl;
      if (candidate.length >= 4) return candidate;
    }
  }
  return word;
}

export function tokenize(title) {
  const out = [];
  const raw = String(title).toLowerCase().replace(/\u2019/g, "'");
  const words = raw.match(TOKEN_RE) || [];
  for (let w of words) {
    w = w.replace(/^'+|'+$/g, '');
    if (w.length < 3 || STOP.has(w) || /^\d+$/.test(w)) continue;
    let t = SYNONYMS[w] || w;
    t = SYNONYMS[stem(t)] || stem(t);
    if (t.length >= 3 && !STOP.has(t)) out.push(t);
  }
  return out;
}

export function classifyTopic(title, summary) {
  const words = new Set(((title || '') + ' ' + (summary || '')).toLowerCase().match(WORD_RE) || []);
  let best = 'general';
  let bestHits = 0;
  for (const [topic, vocab] of Object.entries(TOPIC_WORDS)) {
    let hits = 0;
    for (const w of words) if (vocab.has(w)) hits++;
    if (hits > bestHits) { best = topic; bestHits = hits; }
  }
  return bestHits >= 1 ? best : 'general';
}

export function isDigest(title) {
  if (title.length > 105) return true;
  const seps = (title.split(',').length - 1) + (title.split(' |').length - 1) + (title.split(' /').length - 1);
  return seps >= 2 && title.split(/\s+/).length > 8;
}

function containment(a, b) {
  if (!a.size || !b.size) return 0;
  let shared = 0;
  for (const t of a) if (b.has(t)) shared++;
  return shared / Math.min(a.size, b.size);
}

function dice(a, b) {
  if (!a.size || !b.size) return 0;
  let shared = 0;
  for (const t of a) if (b.has(t)) shared++;
  return (2 * shared) / (a.size + b.size);
}

/** 给每条算「全部词」和「证据词」两个集合，并标记大杂烩条目。 */
export function prepare(items) {
  const docs = items.map((it) => tokenize(it.title));
  const df = new Map();
  for (const toks of docs) {
    for (const t of new Set(toks)) df.set(t, (df.get(t) || 0) + 1);
  }
  const total = Math.max(docs.length, 1);
  const commonCut = Math.max(9, Math.floor(total * 0.06));

  items.forEach((item, i) => {
    const uniq = new Set(docs[i]);
    const key = new Set();
    for (const t of uniq) {
      if (!GENERIC.has(t) && (df.get(t) || 0) <= commonCut) key.add(t);
    }
    item._all = uniq;
    item._key = key;
    item._digest = isDigest(item.title);
  });
  return items;
}

export function pairScore(a, b) {
  let shared = 0;
  for (const t of a._key) if (b._key.has(t)) shared++;
  if (!shared) return 0;
  const small = Math.min(a._key.size, b._key.size);
  if (shared < 2 && small > 2) return 0;
  const diceKey = (2 * shared) / (a._key.size + b._key.size);
  const diceAll = dice(a._all, b._all);
  return 0.7 * diceKey + 0.3 * diceAll;
}

export function clusterItems(items, threshold = 0.3, windowHours = 30) {
  const windowSec = windowHours * 3600;
  const ordered = items.slice().sort((x, y) => y.ts - x.ts);
  const clusters = [];

  for (const item of ordered) {
    if (item._digest) {
      clusters.push({ items: [item], digest: true });
      continue;
    }
    let best = null;
    let bestScore = 0;
    for (const c of clusters) {
      if (c.digest) continue;
      const newest = c.items[0];
      if (Math.abs(newest.ts - item.ts) > windowSec) continue;
      let peak = 0;
      const limit = Math.min(c.items.length, 8);
      for (let i = 0; i < limit; i++) {
        const member = c.items[i];
        if (Math.abs(member.ts - item.ts) > windowSec) continue;
        const score = pairScore(item, member);
        if (score > peak) peak = score;
      }
      if (peak > bestScore) { best = c; bestScore = peak; }
    }
    if (best && bestScore >= threshold) best.items.push(item);
    else clusters.push({ items: [item] });
  }
  return clusters;
}

export function collapse(clusters) {
  return clusters.map((c, idx) => {
    const items = c.items.slice().sort((x, y) => y.ts - x.ts);
    const srcs = [];
    const seen = new Set();
    for (const it of items) {
      if (seen.has(it.source)) continue;
      seen.add(it.source);
      srcs.push(it);
    }
    const rankLead = (it) => {
      const caps = it.title.split(/\s+/).filter((w) => w.length > 3 && w === w.toUpperCase()).length;
      return [caps, it.title.length];
    };
    const leadPool = srcs.length ? srcs : items;
    const lead = leadPool.slice().sort((a, b) => {
      const ra = rankLead(a); const rb = rankLead(b);
      return ra[0] - rb[0] || ra[1] - rb[1];
    })[0];

    const leads = {};
    for (const it of srcs) leads[it.lean] = (leads[it.lean] || 0) + 1;

    const topicCount = {};
    for (const it of items) topicCount[it.topic] = (topicCount[it.topic] || 0) + 1;
    let topic = 'general';
    let bestCount = -1;
    for (const [k, v] of Object.entries(topicCount)) {
      if (v > bestCount) { topic = k; bestCount = v; }
    }

    return {
      id: 's' + idx,
      title: lead.title,
      lead: lead.url,
      ts: items[0].ts,
      count: items.length,
      sourceCount: srcs.length,
      topic,
      image: (srcs.find((it) => it.image) || {}).image || '',
      leads,
      items: srcs,
    };
  });
}

export function storyRank(story, nowTs, maxAgeHours = 36) {
  const hours = Math.max(0, (nowTs - story.ts) / 3600);
  const freshness = Math.max(0, 1 - hours / maxAgeHours);
  const spread = Math.log2(1 + story.sourceCount);
  return 2.6 * spread + 3.0 * freshness;
}

export { containment };
