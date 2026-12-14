# Sortwater on Cloudflare —— 定时自动刷新

两条路，同一份前端、同一个 KV、同一个 Worker，区别只在**谁干活**：

| | 免费版（$0） | 全托管版（$5/月） |
|---|---|---|
| 谁抓取 | GitHub Actions（默认每 10 分钟） | Worker 自己的 Cron Trigger（每 10 分钟） |
| 配置文件 | `wrangler.free.toml` | `wrangler.toml` |
| Worker 干什么 | 只读 KV + 发静态文件 | 抓取、聚类、写 KV、发静态文件 |
| 刷新间隔 | 每 10 分钟（公共仓库免费） | 准点 10 分钟 |
| 额外要求 | 私有仓库只能每小时（Actions 2,000 分钟/月） | 一张 $5 的卡 |

> 为什么免费版能 10 分钟：GitHub 按 job **向上取整到分钟**计费，一次运行约 1–2 分钟。
> **公共仓库的 Actions 不计分钟数**，所以 10 分钟随便跑（4,320 次/月 = 免费）。
> 私有仓库只有 2,000 分钟/月，必须改成每小时（720 次 = 720–1,440 分钟）。

```
【免费版】
GitHub Actions (cron */10) → Python 抓取+聚类 → PUT 到 KV
                                                  │
访客 → Worker → 静态资源（static/）+ /api/stories ┘（只读一个字符串）

【全托管版】
Worker (cron */10) → 抓 35 个 RSS → 解析+聚类 → KV
访客 → Worker → 静态资源 + /api/stories
```

---

## 为什么免费版不能让 Worker 自己抓

免费版 Worker **每次调用只有 10ms CPU**（付费版 30 秒）。抓 35 个源、解析 500+ 条、跑聚类，
是几百毫秒的 CPU 量，差了两个数量级 —— 不是调参能解决的。

所以免费方案把重活放到 GitHub Actions（公共仓库不计分钟数），Worker 只做两件极轻的事：
读一个 KV 键、把字符串吐回去。这个成本在 10ms 里绰绰有余。

---

## 免费部署（约 10 分钟）

### 1. 建 KV 命名空间

```bash
cd cloudflare
npm install
npx wrangler login
npx wrangler kv namespace create SORTWATER
# 输出里有 id = "xxxxxxxxxxxx"，记下来
```

把 id 填进 `wrangler.free.toml`（和 `wrangler.toml`，两个配置用同一个命名空间）：

```toml
[[kv_namespaces]]
binding = "SORTWATER"
id = "xxxxxxxxxxxx"
```

### 2. 部署 Worker（免费版配置）

```bash
npx wrangler deploy -c wrangler.free.toml
# → https://sortwater.<你的子域>.workers.dev
```

此时页面能打开，但还没有数据（KV 是空的），下一步灌进去。

### 3. 拿一个能写 KV 的 API Token

Cloudflare Dashboard → My Profile → API Tokens → Create Token →
模板选 **Edit Cloudflare Workers**，或者自定义权限：`Account → Workers KV Storage → Edit`。

同时记下 **Account ID**（Dashboard 右侧栏，或 `npx wrangler whoami`）。

### 4. 在 GitHub 仓库里配三个 Secret

Settings → Secrets and variables → Actions → New repository secret：

| 名字 | 值 |
|---|---|
| `CF_API_TOKEN` | 上一步的 token |
| `CF_ACCOUNT_ID` | 你的账号 ID |
| `CF_KV_NAMESPACE_ID` | 第 1 步的 KV 命名空间 id |

### 5. 启用工作流

`.github/workflows/cloudflare-sync.yml` 已经在仓库里，默认**每 10 分钟**跑一次
（私有仓库要把 `cron: '*/10 * * * *'` 改成 `cron: '0 * * * *'`）。
去 Actions 页点一次 **Run workflow** 验证，日志里应该看到：

```
[kv] 35/35 源 · 585 条 · 438 事件（多源 48）· 用时 24.1s
[kv] payload 634 KB
[kv] 已写入 KV 键 'snapshot'（HTTP 200）
```

刷新页面就有内容了。

### 6. （可选）关掉 Pages

静态文件由 Worker 直接托管，不需要 Pages，也不用额外配置。Worker 的 `assets` 指向
仓库里的 `../static`，改前端只改一处。

### 想手动重跑一次

```bash
export CF_API_TOKEN=... CF_ACCOUNT_ID=... CF_KV_NAMESPACE_ID=...
python tools/sync-kv.py
```

不想联网可以先干跑（只抓取 + 校验，不写 KV）：

```bash
python tools/sync-kv.py --dry-run
```

---

## 全托管部署（$5/月，准点 10 分钟）

```bash
cd cloudflare
npm install
npx wrangler login
npx wrangler kv namespace create SORTWATER     # 填进 wrangler.toml
npx wrangler deploy                           # 不带 -c，用默认 wrangler.toml
npx wrangler tail                             # 看 cron 日志
```

日志长这样：

```
[sortwater] cron 完成 */10 * * * * · 33/35 源 · 528 条 · 402 事件 · 退避 1 · 27431ms
```

两个配置的 `name` 相同，所以**切换模式就是换一份配置重新 deploy**：
用 `-c wrangler.free.toml` 会摘掉 cron，用默认的会装回 cron。

### 手动触发一次（可选）

`wrangler.toml` 里取消 `[vars]` 注释，设一个随机串，然后：

```bash
curl -X POST https://sortwater.xxx.workers.dev/api/refresh \
     -H "Authorization: Bearer 你设的随机串"
```

---

## 本地验证（两种模式都不用先花钱）

```bash
node cloudflare/tools/test-local.mjs     # Worker 侧算法，四阶段
python tools/sync-kv.py --dry-run        # Python 侧抓取 + payload 校验
```

`test-local.mjs` 跑真实源，检查四件事：

1. **真实抓取**：抓通源数、条目数、事件数，以及前端依赖的字段是否齐全
2. **模拟全部 304**：ETag 复用不会把数据弄丢、不会误标失败
3. **模拟部分源挂掉**：403 / 网络异常正确降级，其余源照常出稿
4. **退避机制**：被标记退避的源确认不再发请求，且沿用上次条目

---

## 抓取频率的真实代价（实测）

全托管版和免费版都是 10 分钟一次，每个源每天被请求 **144 次**。这是我今天实际撞到的
（当时按 10–20 分钟在抓）：

| 站点 | 现象 | 原因 |
|---|---|---|
| Newsweek | 偶发 406 | 请求里带了自定义 `x-client` 头，去掉就 200 |
| Guardian | 早先 200，反复抓取后 403 | IP 级限流 |
| Federalist | 先 200，几十次后 403 | 同上 |

所以代码里有三道防护（全托管版生效；免费版跑的是 Python 侧，行为一致）：

- **ETag / If-None-Match**：内容没变回 304，不重新下载整份 XML（省流量，但不减少请求次数）
- **指数退避**：失败的源 10 分钟 → 20 → 40 → … 最长 2 小时不再请求，页面显示「退避中」
- **不加任何自定义请求头**：实测加什么头都会让某些站直接拒

**两个环境都有同一个问题**：Cloudflare Worker 和 GitHub Actions 的出站 IP 都是数据中心的
共享地址，部分站点的 WAF 会直接挑战或拒绝。所以上线后**某个源常年 403 是常态，不是配置错了**。
页面会如实显示红色的失败源，不会假装成功。

---

## 配额（免费版够不够用）

**Cloudflare 那边怎么都用不完**，真正要算的是 GitHub Actions 分钟数 ——
GitHub 按 job 时长**向上取整到分钟**计费，一次运行 40–70 秒 = 1–2 分钟。

| 间隔 | 次/月 | 私有仓库消耗 | 2,000 分钟额度 |
|---|---|---|---|
| **10 分钟（默认，公共仓库）** | **4,320** | 4,320–8,640 | 公开不限 / ❌ 私有超 |
| 30 分钟 | 1,440 | 1,440–2,880 | ⚠️ 私有太紧 |
| 60 分钟 | 720 | 720–1,440 | ✅ 私有安全 |

按默认每 10 分钟（公共仓库）算，Cloudflare 侧的用量：

| 项目 | 用量 | 免费额度 | 余量 |
|---|---|---|---|
| KV 写入（不同键） | 72/天 | 1,000/天 | 充足 |
| KV 读取 | 每次页面访问 1 次 | 100,000/天 | 充足 |
| KV 存储 | 0.63 MB | 1 GB | 充足 |
| Worker 请求 | 访客数 + 0 | 100,000/天 | 充足 |
| 静态资源 | 34 KB | 不计量 | — |
| GitHub Actions（**公共仓库**） | 4,320 次/月 | 不计分钟数 | — |
| GitHub Actions（私有仓库） | 4,320–8,640 分钟/月 | 2,000 分钟/月 | ❌ 私有必须降到每小时 |

**GitHub 定时任务不准**：官方文档明确说「高负载时可能延迟，甚至丢弃」，
整点前后尤其明显。所以设 10 分钟，实际往往 10–25 分钟一次。
公共仓库连续 60 天没有提交，GitHub 还会自动停掉定时工作流 ——
仓库里已经带了 `keepalive.yml`（每天提交一次），正常情况下不会触发这条规则。

---

## 和 Python 版的关系

同一套算法，两套实现：

| | Python（本机 / 服务器 / Actions） | JavaScript（Worker） |
|---|---|---|
| 抓取 | `aggregator.py` | `src/aggregate.js` |
| 解析 | `xml.etree` | `src/feed.js`（正则切块，无依赖） |
| 聚类 | 同上 | `src/cluster.js` |
| 源清单 | `sources.py`（权威） | `src/sources.js`（生成） |

改完 `sources.py` 跑一次：

```bash
python cloudflare/tools/export-sources.py
```

否则两边源清单会漂移。改聚类阈值（`GENERIC`、`threshold`、0.7/0.3 权重）要两个文件一起改。

**免费版只用 Python 那一套**（GitHub Actions 里跑），Worker 侧的 JS 算法是不执行的，
但会打进 bundle（34 KB，不影响额度）。

---

## 文件说明

```
cloudflare/
├── wrangler.toml           全托管版：assets + cron */10 + KV
├── wrangler.free.toml      免费版：assets + KV（没有 cron）
├── package.json            只有 wrangler 一个开发依赖
├── src/
│   ├── index.js            Worker 入口：scheduled + fetch
│   ├── aggregate.js        抓取编排、ETag、退避、快照组装
│   ├── feed.js             RSS/Atom 解析（实体、CDATA、媒体图）
│   ├── cluster.js          IDF 加权 Dice 聚类（移植自 Python）
│   └── sources.js          由 tools/export-sources.py 生成
├── tools/
│   ├── export-sources.py   从 sources.py 导出源清单
│   └── test-local.mjs      四阶段本地验证

sortwater/
├── tools/sync-kv.py         抓取 + 写 KV（免费方案的执行体）
└── .github/workflows/cloudflare-sync.yml   默认每 10 分钟跑上面那个脚本
```
