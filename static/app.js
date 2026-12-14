/* ============================================================
   Sortwater 前端：纯原生 JS，无构建步骤。
   ============================================================ */
'use strict';

/* 两种运行形态：
   - 本地服务：向 /api/stories 取数据，可实时刷新、自动轮询；
   - 静态部署：定时任务预先生成 data/stories.json，页面只读一次。
   build_static.py 会在导出的 index.html 里注入下面两个全局变量。 */
const CONFIG = {
  dataUrl: (typeof window !== 'undefined' && window.SORTWATER_DATA) || '/api/stories',
  staticMode: !!(typeof window !== 'undefined' && window.SORTWATER_STATIC),
};

const LEANS = [
  { id: 'left',       label: 'Left',   color: 'var(--left)' },
  { id: 'lean-left',  label: 'Lean left', color: 'var(--lean-left)' },
  { id: 'center',     label: 'Center', color: 'var(--center)' },
  { id: 'lean-right', label: 'Lean right', color: 'var(--lean-right)' },
  { id: 'right',      label: 'Right',   color: 'var(--right)' },
];
const LEAN_MAP = Object.fromEntries(LEANS.map(l => [l.id, l]));

const TOPICS = [
  { id: 'all',      label: 'All' },
  { id: 'politics', label: 'Politics' },
  { id: 'world',    label: 'World' },
  { id: 'business', label: 'Business' },
  { id: 'tech',     label: 'Tech' },
  { id: 'health',   label: 'Health' },
  { id: 'sports',   label: 'Sports' },
  { id: 'culture',  label: 'Culture' },
];

const state = {
  data: null,
  view: 'stories',
  topic: 'all',
  lean: 'all',
  source: null,
  query: '',
  sort: 'rank',
  limit: 40,
  expanded: new Set(),
  loading: true,
  error: null,
};

const $ = sel => document.querySelector(sel);
const feedEl = $('#feed');

/* ---------------------------------------------------------- 工具 */
const ESC_MAP = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ESC_MAP[c]);

function highlight(text) {
  const safe = esc(text);
  if (!state.query) return safe;
  const q = esc(state.query).replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  if (!q) return safe;
  return safe.replace(new RegExp('(' + q + ')', 'gi'), '<mark>$1</mark>');
}

function hash(str) {
  let h = 2166136261;
  for (let i = 0; i < str.length; i++) {
    h ^= str.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return h >>> 0;
}

function monoGradient(seed) {
  const h = hash(seed) % 360;
  return `linear-gradient(135deg, hsl(${h} 38% 34%), hsl(${(h + 34) % 360} 32% 20%))`;
}

function relTime(ts) {
  const mins = Math.floor((Date.now() / 1000 - ts) / 60);
  if (mins < 1) return 'just now';
  if (mins < 60) return mins + 'm ago';
  const hrs = Math.floor(mins / 60);
  if (hrs < 24) return hrs + 'h ago';
  return Math.floor(hrs / 24) + 'd ago';
}

function clock(ts) {
  return new Date(ts * 1000).toLocaleTimeString('en-US', {
    hour: '2-digit', minute: '2-digit', hour12: false,
  });
}

function dayLabel(ts) {
  const d = new Date(ts * 1000);
  const today = new Date();
  const same = (a, b) => a.toDateString() === b.toDateString();
  if (same(d, today)) return 'Today · ' + clock(ts);
  const yest = new Date(today.getTime() - 864e5);
  if (same(d, yest)) return 'Yesterday · ' + clock(ts);
  return d.toLocaleDateString('en-US', { month: 'long', day: 'numeric', weekday: 'short' });
}

let toastTimer = null;
function toast(msg) {
  const el = $('#toast');
  el.textContent = msg;
  el.hidden = false;
  requestAnimationFrame(() => el.classList.add('is-in'));
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => {
    el.classList.remove('is-in');
    setTimeout(() => { el.hidden = true; }, 220);
  }, 2200);
}

/* ---------------------------------------------------------- 过滤 */
function itemPasses(it) {
  if (state.lean !== 'all' && it.lean !== state.lean) return false;
  if (state.source && it.source !== state.source) return false;
  return true;
}

function visibleItems(story) {
  return story.items.filter(itemPasses);
}

function matchesQuery(text) {
  return !state.query || text.toLowerCase().includes(state.query.toLowerCase());
}

function storyPasses(story) {
  if (state.topic !== 'all' && story.topic !== state.topic) return false;
  const items = visibleItems(story);
  if (!items.length) return false;
  if (!state.query) return true;
  if (matchesQuery(story.title)) return true;
  return items.some(it => matchesQuery(it.title));
}

function storyView(story) {
  const items = visibleItems(story);
  const leadItem = items[0] || story.items[0];
  const base = Object.assign({}, story, { items, short: leadItem ? leadItem.short : '' });
  if (state.lean === 'all' && !state.source) return base;

  const leads = {};
  for (const it of items) leads[it.lean] = (leads[it.lean] || 0) + 1;
  const withImage = items.find(it => it.image);
  return Object.assign(base, {
    title: leadItem ? leadItem.title : story.title,
    lead: leadItem ? leadItem.url : story.lead,
    sourceCount: items.length,
    leads,
    image: withImage ? withImage.image : '',
  });
}

function filteredStories() {
  const list = (state.data.stories || []).filter(storyPasses).map(storyView);
  if (state.sort === 'new') list.sort((a, b) => b.ts - a.ts);
  return list;
}

function filteredLatest() {
  return (state.data.latest || []).filter(it => {
    if (!itemPasses(it)) return false;
    if (state.topic !== 'all' && it.topic !== state.topic) return false;
    return matchesQuery(it.title);
  });
}

/* ---------------------------------------------------------- 渲染：骨架 / 空态 */
function renderSkeleton() {
  feedEl.innerHTML = Array.from({ length: 6 }).map(() => `
    <div class="skeleton">
      <div class="sk sk--title"></div>
      <div class="sk sk--title2"></div>
      <div class="sk sk--line"></div>
      <div class="sk sk--line" style="width:52%"></div>
    </div>`).join('');
}

function renderEmpty(title, note) {
  feedEl.innerHTML = `<div class="empty"><strong>${esc(title)}</strong><p>${esc(note)}</p></div>`;
}

/* ---------------------------------------------------------- 渲染：左侧栏 */
function renderTopics() {
  const counts = { all: (state.data.stories || []).length };
  for (const s of state.data.stories || []) counts[s.topic] = (counts[s.topic] || 0) + 1;

  const html = TOPICS.map(t => {
    const n = t.id === 'all' ? counts.all : (counts[t.id] || 0);
    const on = state.topic === t.id ? ' is-active' : '';
    return `<button class="chip${on}" data-act="topic" data-val="${t.id}" type="button">${t.label}<b>${n}</b></button>`;
  }).join('');
  $('#topics').innerHTML = html;

  const mob = $('#mobilebar');
  if (mob) mob.innerHTML = html;
}

function renderLeans() {
  const counts = {};
  for (const s of state.data.stories || []) {
    for (const it of s.items) counts[it.lean] = (counts[it.lean] || 0) + 1;
  }
  const html = LEANS.map(l => {
    const on = state.lean === l.id ? ' is-active' : '';
    return `<button class="chip chip--lean${on}" data-act="lean" data-val="${l.id}" type="button">
      <i style="--c:${l.color}"></i>${l.label}<b>${counts[l.id] || 0}</b></button>`;
  }).join('');
  $('#leans').innerHTML = html;
}

function renderSources() {
  const srcs = (state.data.sources || []).slice()
    .sort((a, b) => (b.ok - a.ok) || (b.count - a.count));
  const okCount = srcs.filter(s => s.ok).length;
  $('#srcStat').textContent = `${okCount}/${srcs.length} online`;

  $('#sources').innerHTML = srcs.map(s => {
    const on = state.source === s.id ? ' is-active' : '';
    const cls = s.ok ? '' : ' is-err';
    const dot = s.ok ? '' : ' is-err';
    const tip = s.ok ? `${s.name} · ${s.count} items · ${s.elapsed}s` : `${s.name} failed: ${s.error}`;
    return `<li class="src${on}${cls}" data-act="source" data-val="${s.id}" title="${esc(tip)}">
      <span class="src__pulse${dot}"></span>
      <span class="src__nm">${esc(s.short || s.name)}</span>
      <span class="src__cnt">${s.ok ? s.count : '×'}</span>
    </li>`;
  }).join('');
}

/* ---------------------------------------------------------- 渲染：事件 */
function leanBar(story) {
  if (story.sourceCount < 3) return '';
  const total = Object.values(story.leads).reduce((a, b) => a + b, 0);
  if (!total) return '';
  const segs = LEANS.map(l => {
    const n = story.leads[l.id] || 0;
    if (!n) return '';
    const w = (100 * n / total).toFixed(2);
    return `<i style="width:${w}%;background:${l.color}" title="${l.label} · ${n}"></i>`;
  }).join('');
  return `<span class="leanbar" aria-hidden="true">${segs}</span>`;
}

function storyCard(view, rank) {
  const shown = state.expanded.has(view.id);
  const multi = view.sourceCount > 1;
  const topicLabel = (TOPICS.find(t => t.id === view.topic) || { label: 'General' }).label;

  // 单一来源的事件不再重复列一遍标题，标题本身就是那条新闻
  const pool = multi ? view.items.filter(it => it.url !== view.lead) : [];
  const items = shown ? pool : pool.slice(0, 3);
  const hidden = pool.length - items.length;

  const rows = items.map(it => {
    const lean = LEAN_MAP[it.lean] || LEAN_MAP.center;
    return `<a class="item" href="${esc(it.url)}" target="_blank" rel="noopener noreferrer">
      <span class="item__lean" style="--c:${lean.color}"></span>
      <span class="item__src" title="${esc(it.sourceName)}">${esc(it.short)}</span>
      <span class="item__ttl">${highlight(it.title)}</span>
      <span class="item__time">${clock(it.ts)}</span>
    </a>`;
  }).join('');

  const thumb = view.image
    ? `<img src="${esc(view.image)}" alt="" loading="lazy" referrerpolicy="no-referrer"
            onerror="this.classList.add('is-bad');this.parentNode.querySelector('.thumb__mono').style.opacity=1">
       <span class="thumb__mono" style="opacity:0;background:${monoGradient(view.short || view.title)}">${esc(view.short || '·')}</span>`
    : `<span class="thumb__mono" style="background:${monoGradient(view.id + view.title)}">${esc(multi ? view.sourceCount + ' sources' : (view.short || '1'))}</span>`;

  const sourceBadge = multi
    ? `<span class="badge badge--multi">${view.sourceCount} sources</span>`
    : `<span class="badge badge--single">${esc(view.short || 'Single source')}</span>`;

  return `<article class="story" data-id="${view.id}">
    <div class="story__rank${rank <= 3 ? ' is-hot' : ''}">${String(rank).padStart(2, '0')}</div>
    <div class="story__body">
      <h3 class="story__title"><a href="${esc(view.lead)}" target="_blank" rel="noopener noreferrer">${highlight(view.title)}</a></h3>
      <div class="story__meta">
        ${sourceBadge}
        <span class="badge badge--topic">${topicLabel}</span>
        <span>${relTime(view.ts)}</span>
        ${leanBar(view)}
      </div>
      ${rows ? `<div class="story__items">${rows}</div>` : ''}
      ${hidden > 0 || (shown && pool.length > 3)
        ? `<button class="expand" data-act="expand" data-id="${view.id}" type="button">${shown ? 'Collapse' : `${hidden} more`}</button>`
        : ''}
    </div>
    <div class="story__thumb">${thumb}</div>
  </article>`;
}

/* ---------------------------------------------------------- 渲染：全部标题 */
function allRow(it) {
  const lean = LEAN_MAP[it.lean] || LEAN_MAP.center;
  return `<a class="row" href="${esc(it.url)}" target="_blank" rel="noopener noreferrer">
    <span class="row__time">${clock(it.ts)}</span>
    <span class="row__lean" style="--c:${lean.color}"></span>
    <span class="row__ttl"><strong>${esc(it.short)}</strong>${highlight(it.title)}</span>
  </a>`;
}

function renderAllView(list) {
  const page = list.slice(0, state.limit);
  let html = '';
  let lastDay = '';
  for (const it of page) {
    const key = new Date(it.ts * 1000).toDateString();
    if (key !== lastDay) {
      lastDay = key;
      html += `<div class="daymark">${dayLabel(it.ts)}</div>`;
    }
    html += allRow(it);
  }
  feedEl.innerHTML = html || '';
  if (!list.length) renderEmpty('No matching headlines', 'Try another topic or lean, or clear the search.');
}

/* ---------------------------------------------------------- 渲染：主流程 */
function renderFeed() {
  if (!state.data) return;
  const stories = filteredStories();
  const latest = filteredLatest();

  $('#cntStories').textContent = stories.length;
  $('#cntAll').textContent = latest.length;

  const metaEl = $('#resultMeta');
  if (state.query) {
    metaEl.textContent = `“${state.query}” · ${state.view === 'all' ? latest.length + ' headlines' : stories.length + ' stories'}`;
  } else {
    metaEl.textContent = `${state.view === 'all' ? latest.length + ' headlines' : stories.length + ' stories'}`;
  }

  $('#moreWrap').hidden = true;

  if (state.view === 'all') {
    renderAllView(latest);
    if (latest.length > state.limit) {
      $('#moreWrap').hidden = false;
      $('#more').textContent = `Show more (${latest.length - state.limit} left)`;
    }
    return;
  }

  if (!stories.length) {
    renderEmpty('No stories match', 'Nothing fits these filters. Try another topic or clear the search.');
    return;
  }

  const page = stories.slice(0, state.limit);
  feedEl.innerHTML = page.map((s, i) => storyCard(s, i + 1)).join('');

  if (stories.length > state.limit) {
    $('#moreWrap').hidden = false;
    $('#more').textContent = `Show more (${stories.length - state.limit} left)`;
  }
}

function renderHeader() {
  const d = state.data;
  const now = new Date();
  $('#dateline').textContent = now.toLocaleDateString('en-US', {
    year: 'numeric', month: 'long', day: 'numeric', weekday: 'long',
  });
  const t = new Date(d.generatedTs * 1000);
  const ageHours = (Date.now() / 1000 - d.generatedTs) / 3600;
  const stale = ageHours > 12
    ? ` <span class="stale" title="Age of the static snapshot">Snapshot ${Math.round(ageHours)}h old</span>`
    : '';
  $('#datestat').innerHTML =
    `<b>${d.stats.sourcesOk}</b>/${d.stats.sourcesTotal} sources · ` +
    `<b>${d.stats.items}</b> headlines · <b>${d.stats.stories}</b> stories · ` +
    `${t.toLocaleTimeString('en-US', { hour: '2-digit', minute: '2-digit', hour12: false })} update${stale}`;
  $('#footmeta').textContent =
    `Generated ${t.toLocaleString('en-US', { dateStyle: 'medium', timeStyle: 'short' })} · crawled in ${(d.tookMs / 1000).toFixed(1)}s · ` +
    `${d.windowHours}h window · no build step · stdlib only · ${CONFIG.staticMode ? 'static snapshot' : 'live service'}`;
}

function renderLatest() {
  const list = filteredLatest().slice(0, 26);
  $('#latest').innerHTML = list.map(it => {
    const lean = LEAN_MAP[it.lean] || LEAN_MAP.center;
    return `<li><a href="${esc(it.url)}" target="_blank" rel="noopener noreferrer">
      <time>${clock(it.ts)}</time>
      <span><span class="l__ttl">${highlight(it.title)}</span>
      <span class="l__src" style="color:${lean.color}">${esc(it.short)}</span></span>
    </a></li>`;
  }).join('');
}

function renderAll() {
  renderHeader();
  renderTopics();
  renderLeans();
  renderSources();
  renderFeed();
  renderLatest();
}

/* ---------------------------------------------------------- 数据 */
async function fetchStories() {
  const res = await fetch(CONFIG.dataUrl, { cache: 'no-store' });
  return res.json();
}

async function boot() {
  renderSkeleton();
  if (CONFIG.staticMode) {
    const btn = $('#refresh');
    if (btn) {
      btn.hidden = true;
      btn.setAttribute('aria-hidden', 'true');
    }
  }
  try {
    let data = await fetchStories();
    let guard = 0;
    while (!data.ready && ++guard < 400) {
      await new Promise(r => setTimeout(r, 1500));
      data = await fetchStories();
    }
    state.data = data;
    state.loading = false;
    renderAll();
    if (!CONFIG.staticMode) setTimeout(pollUpdates, 60000);
  } catch (err) {
    renderEmpty('Can’t reach the data source',
      CONFIG.staticMode ? 'data/stories.json is missing — the first build probably has not run yet.' : 'Check that server.py is still running, then reload.');
    if (!CONFIG.staticMode) setTimeout(boot, 4000);
  }
}

async function pollUpdates() {
  try {
    const data = await fetchStories();
    if (data.ready && state.data && data.generatedTs !== state.data.generatedTs) {
      state.data = data;
      renderAll();
      toast('Loaded a new snapshot');
    }
  } catch (_) { /* 忽略，下次再试 */ }
  setTimeout(pollUpdates, 90000);
}

async function refreshNow() {
  if (CONFIG.staticMode) {
    toast('Static build: the snapshot is rebuilt by a scheduled job');
    return;
  }
  const btn = $('#refresh');
  btn.disabled = true;
  btn.classList.add('is-busy');
  const t0 = Date.now();
  try {
    const res = await fetch('/api/refresh', { cache: 'no-store' });
    if (!res.ok) {
      // 免费版 Worker 会把手动刷新关掉（403），别假装刷新成功
      toast('This deployment refreshes on a schedule — manual refresh is off');
      return;
    }
    const data = await fetchStories();
    state.data = data;
    state.expanded.clear();
    renderAll();
    toast(`Refreshed · ${data.stats.sourcesOk}/${data.stats.sourcesTotal} sources · ${((Date.now() - t0) / 1000).toFixed(1)}s`);
  } catch (e) {
    toast('Refresh failed — check the server log');
  } finally {
    btn.disabled = false;
    btn.classList.remove('is-busy');
  }
}

/* ---------------------------------------------------------- 交互 */
function setFilter(patch) {
  Object.assign(state, patch);
  if (patch.topic || patch.lean || patch.source !== undefined || patch.view) state.limit = 40;
  renderFeed();
  renderTopics();
  renderLeans();
  renderSources();
  renderLatest();
}

document.addEventListener('click', ev => {
  const tab = ev.target.closest('[data-view]');
  if (tab) {
    document.querySelectorAll('.tab').forEach(t => t.classList.toggle('is-active', t === tab));
    setFilter({ view: tab.dataset.view });
    return;
  }

  const sortBtn = ev.target.closest('[data-sort]');
  if (sortBtn) {
    document.querySelectorAll('#sortswitch button').forEach(b => b.classList.toggle('is-active', b === sortBtn));
    state.sort = sortBtn.dataset.sort;
    renderFeed();
    return;
  }

  const act = ev.target.closest('[data-act]');
  if (!act) return;
  const kind = act.dataset.act;
  const val = act.dataset.val;

  if (kind === 'topic') {
    setFilter({ topic: state.topic === val ? 'all' : val });
  } else if (kind === 'lean') {
    setFilter({ lean: state.lean === val ? 'all' : val });
  } else if (kind === 'source') {
    setFilter({ source: state.source === val ? null : val });
  } else if (kind === 'expand') {
    const id = act.dataset.id;
    if (state.expanded.has(id)) state.expanded.delete(id);
    else state.expanded.add(id);
    renderFeed();
  }
});

$('#more').addEventListener('click', () => {
  state.limit += 40;
  renderFeed();
});

$('#refresh').addEventListener('click', refreshNow);

$('#theme').addEventListener('click', () => {
  const next = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark';
  document.documentElement.dataset.theme = next;
  try { localStorage.setItem('sortwater-theme', next); } catch (_) {}
});

const searchEl = $('#search');
let searchTimer = null;
searchEl.addEventListener('input', () => {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(() => {
    state.query = searchEl.value.trim();
    state.limit = 40;
    renderFeed();
    renderLatest();
  }, 140);
});

document.addEventListener('keydown', ev => {
  const typing = /^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement.tagName);
  if (ev.key === '/' && !typing) {
    ev.preventDefault();
    searchEl.focus();
    searchEl.select();
  } else if (ev.key === 'Escape') {
    if (searchEl.value) {
      searchEl.value = '';
      state.query = '';
      renderFeed();
      renderLatest();
    }
    searchEl.blur();
  }
});

/* ---------------------------------------------------------- 启动 */
(function initTheme() {
  let saved = null;
  try { saved = localStorage.getItem('sortwater-theme'); } catch (_) {}
  const prefersDark = window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches;
  document.documentElement.dataset.theme = saved || (prefersDark ? 'dark' : 'light');
})();

boot();
