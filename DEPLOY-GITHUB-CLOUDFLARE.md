# Sortwater 部署指南（GitHub + Cloudflare 免费版）

> 目标：把 `D:\chuanqi\sortwater` 推到 GitHub 仓库
> **https://github.com/Benyin888/ykhnews**，用 Cloudflare Workers + KV
> 免费跑起来，每 10 分钟自动更新一次。
>
> 全程不需要自己的服务器、不需要付费。**仓库必须保持 Public**（Public 仓库的
> GitHub Actions 不计分钟数；Private 的 2,000 分钟/月不够每 10 分钟跑一次）。

---

## 0. 最终形态

```
GitHub 仓库 Benyin888/ykhnews（Public）
├── .github/workflows/
│   ├── deploy-worker.yml        手动：先重建 Tech/Bio，再部署 Worker + 全部静态文件
│   ├── cloudflare-sync.yml      每 10 分钟：新闻 + Markets + Trending → 写 KV
│   ├── sections-sync.yml        每小时：Tech + Bio → 重建页面并部署
│   ├── videos-sync.yml          每 30 分钟：YouTube 热门视频 → KV
│   └── keepalive.yml            每天：提交一个时间戳，防止 60 天无活动被停掉定时任务
├── cloudflare/                  Worker 代码 + wrangler 配置
├── pipeline/                    Tech / Bio / Markets / Trending / Videos 的管线
├── static/                      站点页面、CSS、JS、图标、og-image、ads.txt
├── tools/sync-kv.py             抓取结果写 Cloudflare KV
├── build_all.py                 唯一入口
├── aggregator.py / sources.py   新闻抓取 + 聚类
└── DEPLOY-FREE.md …             其他文档
        │
        ▼
GitHub Actions ──抓取/渲染──▶ Cloudflare KV
                                    │
浏览器 ──▶ Cloudflare Worker「sortwater」──▶ 静态资源 + KV 数据
```

**Worker 名字**是 `sortwater`，所以第一次部署后的网址是：

```
https://sortwater.<你的 Cloudflare 子域>.workers.dev
```

（子域在 Cloudflare 控制台 Workers & Pages 里能看到；仓库叫 ykhnews 不影响 Worker 名，想改的话见 8.2。）

---

## 1. 前置条件

| 需要 | 说明 |
|---|---|
| GitHub 账号 | 已有：`Benyin888` |
| Cloudflare 账号 | 免费注册即可（不需要买域名） |
| Git（本机） | 已安装；没有的话装 [Git](https://git-scm.com/download/win) |
| Node / Python | **本机不用装**，全部在 GitHub Actions 里运行 |

> 本机只用来 `git push`；抓取、渲染、部署都由 Actions 完成。

---

## 2. 把代码推到 GitHub 仓库

仓库：**https://github.com/Benyin888/ykhnews**（已确认目前是空仓库）

### 2.1 本机第一次推送

在 PowerShell 里：

```powershell
cd D:\chuanqi\sortwater

git init
git branch -M main
git add -A
git commit -m "Sortwater initial deploy"
git remote add origin https://github.com/Benyin888/ykhnews.git
git push -u origin main
```

如果提示要用户名/密码：

- **用户名**：`Benyin888` 或你的 GitHub 邮箱
- **密码**：不能用登录密码，要用 **Personal Access Token**：
  GitHub → 右上角头像 → Settings → Developer settings → Personal access tokens →
  Tokens (classic) → Generate new token → 勾 `repo` → 复制 → 粘贴到密码处。
  （或者用 GitHub Desktop：File → Add local repository → 选 `D:\chuanqi\sortwater` → Publish。）

### 2.2 推完检查

打开 https://github.com/Benyin888/ykhnews ，确认：

- [ ] 根目录能看到 `build_all.py`、`static/`、`cloudflare/`、`pipeline/`
- [ ] `.github/workflows/` 下有 5 个 `.yml` 文件
- [ ] 仓库是 **Public**（Settings → General → 最下面 Visibility → Change → Public）

> ⚠️ 如果仓库里已经有文件（比如建仓库时勾了 README），不要直接 force push。
> 最省事：先 clone 下来，把本目录的文件复制进去，再 commit/push。

---

## 3. Cloudflare 配置（顺序很重要）

### 3.1 记下 Account ID

Cloudflare 控制台 → 左侧 **Workers & Pages** → Overview →
右侧 **Account ID**（一串 32 位字符）→ 复制。

### 3.2 创建 API Token

Cloudflare 控制台 → 右上角头像 → **My Profile** → **API Tokens** → **Create Token**：

- 模板选 **“Edit Cloudflare Workers”**（最省事，已含 Workers Scripts + KV 权限）；
- 也可以自定义：
  - Account → Workers Scripts → **Edit**
  - Account → Workers KV Storage → **Edit**
  - Account → Account Settings → **Read**
  - （以后绑自定义域名时再加 Zone → Workers Routes → Edit）
- 创建后 **立刻复制** Token（只显示一次）。

### 3.3 创建 KV 命名空间

Cloudflare 控制台 → 左侧 **Storage & Databases** → **Workers KV** → **Create a namespace**：

- 名字填 `SORTWATER`（名字随意，重要的是 ID）
- 创建后复制 **Namespace ID**（32 位字符）

### 3.4 把 KV ID 填进配置（必须！）

打开 `cloudflare/wrangler.free.toml`，找到：

```toml
[[kv_namespaces]]
binding = "SORTWATER"
id = "REPLACE_WITH_YOUR_KV_ID"
```

把 `REPLACE_WITH_YOUR_KV_ID` 换成 3.3 里复制的 Namespace ID，commit 并 push。

> 不填的话 Worker 部署后读写 KV 会报错，页面会一直显示「首次抓取还没完成」。
> 如果想用付费版 Worker 自带 cron（$5/月），把同一个 ID 也填进 `wrangler.toml`，
> 之后「部署 Worker」选 `wrangler.toml` 即可。

### 3.5 在 GitHub 仓库添加 4 个 Secret

GitHub 仓库 → **Settings** → 左侧 **Secrets and variables** → **Actions** →
**New repository secret**，依次添加：

| Name | Value |
|---|---|
| `CF_API_TOKEN` | 3.2 复制的 API Token |
| `CF_ACCOUNT_ID` | 3.1 复制的 Account ID |
| `CF_KV_NAMESPACE_ID` | 3.3 复制的 KV Namespace ID |
| `YOUTUBE_API_KEY` | YouTube Data API v3 的 API Key（见下） |

> 四个都要加。`CF_KV_NAMESPACE_ID` 是给 Python 写 KV 用的；
> wrangler 部署只用前两个。

**YOUTUBE_API_KEY 怎么申请**（Videos 栏目用，免费）：

1. 打开 https://console.cloud.google.com → 新建或选一个项目；
2. APIs & Services → Library → 搜 **YouTube Data API v3** → Enable；
3. APIs & Services → Credentials → Create credentials → API key → 复制；
4. （建议）点 Restrict key，API restrictions 只勾 YouTube Data API v3；
   不要限制 HTTP referrer，因为调用来自 GitHub Actions；
5. 把 Key 加成 GitHub Secret：`YOUTUBE_API_KEY`。

免费配额 10,000 units/天；本栏目 6 个地区 × 每 30 分钟一次 ≈ 288 units/天，够用。

### 3.6 Actions 权限

仓库 → **Settings** → **Actions** → **General**：

- Actions permissions 选 **Allow all actions and reusable workflows**
- Workflow permissions 建议 **Read and write permissions**
  （`keepalive.yml` 会提交一个时间戳文件，需要写权限）

---

## 4. 第一次部署（按顺序做，每步都能单独验证）

进仓库的 **Actions** 页，左侧会看到 5 个工作流。

### 第 1 步：部署 Worker

Actions → 左侧 **「部署 Worker（免费版）」** → 右上 **Run workflow**：
- `config` 选 `wrangler.free.toml`（默认就是）
- 点绿色 **Run workflow**

等 1–2 分钟变绿。日志最后应显示类似：

> 这个 workflow 会先跑一次 `python3 build_all.py --sections --days 7`，再执行 `wrangler deploy`。
> 因为手动部署会把仓库里的 `static/tech.html` / `bio.html` 一起上传，而仓库里这两页可能很旧；
> 不先重建的话，`/tech`、`/bio` 会被覆盖回旧日期，直到下一次定时 Tech/Bio 任务跑完才恢复。

```
Published sortwater (…)
  https://sortwater.<你的子域>.workers.dev
```

### 第 2 步：灌入第一份数据

Actions → 左侧 **「Sortwater · News + Markets + Trending」** → **Run workflow**。

这一步会：
- 抓约 40 个新闻源并聚类 → KV 键 `snapshot`
- 抓约 51 个证券/期货/期权源 + 行情 → KV 键 `markets_html`
- 抓 8 个热榜并合并 → KV 键 `trending_state` / `trending_html`
- 解析 Google News 跳转链接 → KV 键 `gn_cache`

等 2–4 分钟变绿（首次解析链接会慢一点，之后有缓存会快）。

### 第 3 步：生成 Tech / Bio

Actions → 左侧 **「Sortwater · Tech / Bio」** → **Run workflow**。
（约 2 分钟：抓 Tech + Bio 两套管线 → 渲染 `tech.html` / `bio.html` → 部署到 Worker。）

### 第 4 步：Videos（热门视频，需要 YOUTUBE_API_KEY）

Actions → 左侧 **「Sortwater · Videos」** → **Run workflow**。
（约 1 分钟：抓 6 个英语区的 YouTube 热门榜 → 写 KV 的 `videos_state` / `videos_html`。
如果还没加 `YOUTUBE_API_KEY`，这一步会跳过抓取，页面只显示占位内容。）

### 第 5 步：打开站点验收

打开：

```
https://sortwater.<你的子域>.workers.dev
```

---

## 5. 验收清单

| 检查 | 方法 | 预期 |
|---|---|---|
| 首页 | 打开 `/` | 新闻卡片出来，每条标题点开是原站（不是 Google 中转） |
| 八个栏目 | 点导航 | News · Videos · Tech · Markets · Trending · Bio · Directory · Tools 都正常 |
| 行情条 | Markets 页顶部 | 13 项行情（DJIA / S&P 500 / NASDAQ / VIX / US 10-YR / OIL / GOLD / SOYBEAN / BITCOIN / SHANGHAI / SHENZHEN / HANG SENG / USD/CNY） |
| 行情自动刷新 | F12 → Network | 每 60 秒请求一次 `/api/quotes`，页面数值原地变化 |
| Videos | 点导航 Videos | 卡片有缩略图、播放量、评论数、地区；点卡片原地播放 |
| Directory | 点导航 Directory | 15 个分类、638 条外链；搜索框能过滤；点开是各官网 |
| 健康检查 | 打开 `/api/health` | `{"ok":true,"ready":true}` |
| sitemap | 打开 `/sitemap.xml` | 5 个 URL，绝对地址 |
| robots | 打开 `/robots.txt` | 有 `Sitemap: https://…/sitemap.xml` |
| RSS | 打开 `/feed.xml` | 最新头条的 RSS |
| ads.txt | 打开 `/ads.txt` | `google.com, pub-8359167345183690, DIRECT, …` |
| GTM | 查看源码 | 含 `GTM-N48QZXDL`；GTM 后台「预览」能连上 |
| KV | Cloudflare → Workers KV → 你的命名空间 | 看到 `snapshot`、`markets_html`、`trending_html`、`trending_state`、`gn_cache` 等键 |
| 定时 | Actions 页 | 四个带定时的都显示 Scheduled（部署 Worker 是手动的） |

> 打开页面右上角有「刷新」按钮；首次打开如果提示「首次抓取还没完成」，说明第 2 步
> 还没跑或 KV 配置不对，回到 3.4 / 第 2 步。

---

## 6. 自动运行时间表（部署完就不用管）

| 工作流 | 触发 | 做什么 | 写什么 |
|---|---|---|---|
| **Sortwater · News + Markets + Trending** | `*/10 * * * *`（每 10 分钟） | `build_all.py --news --markets --trending` | KV：`snapshot`、`markets_html`、`trending_state`、`trending_html`、`gn_cache` |
| **Sortwater · Tech / Bio** | `17 * * * *`（每小时第 17 分） | `build_all.py --sections --days 7` + `wrangler deploy` | 静态页 `tech.html` / `bio.html` + 部署整个 Worker 资源 |
| **Sortwater · Videos** | `13,43 * * * *`（每 30 分钟） | `build_all.py --videos` | KV：`videos_state`、`videos_html` |
| **保活** | `17 3 * * *`（每天 UTC 03:17） | 提交 `.keepalive` 时间戳 | 防公共仓库 60 天无活动被停用定时任务 |

说明：

- GitHub 的定时任务会**延迟几分钟**（高负载时甚至跳过一轮），属于正常；
- 每 10 分钟一次 = 4,320 次/月；公共仓库的 Actions **不计分钟数**，免费；
- 每小时部署一次 Worker：免费版**不限制部署次数**；
- KV 用量：News+Markets+Trending 每轮约 5 个键（≈720 次/天）+ Tech/Bio 每小时 1 次缓存（≈24 次/天）
  + Videos 每 30 分钟 2 个键（≈96 次/天）→ 合计约 **840 次/天 < 1,000 次/天免费额度**；
- 60 天无提交会被 GitHub 停掉定时任务 —— 所以 `keepalive.yml` 必须保留。

---

## 7. 可选：自定义域名 + 上线后要做的事

### 7.1 绑定自己的域名

Cloudflare 控制台 → **Workers & Pages** → `sortwater` → **Settings** →
**Domains & Routes** → **Add custom domain**（域名要已经托管在同一个 Cloudflare 账号）。

绑定后：
- canonical / og:url / og:image / sitemap / robots / feed 里的地址**会自动变成你的域名**，不用改代码；
- 页面里的对外链接不受影响。

### 7.2 Google Search Console

1. 打开 https://search.google.com/search-console → Add property → 填你的域名；
2. 验证方式：Cloudflare 的域名做 DNS TXT 验证最方便；
3. Sitemaps → 提交 `https://你的域名/sitemap.xml`；
4. URL Inspection → 请求索引首页。

### 7.3 AdSense / ads.txt

- `static/ads.txt` 里是 `google.com, pub-8359167345183690, DIRECT, f08c47fec0942fa0`；
- AdSense 只校验你申请时填的**那个域名根目录**下的 `/ads.txt`；
- 所以先绑自定义域名，再确认 `https://你的域名/ads.txt` 能打开；
- 换发布商 ID 就改 `static/ads.txt`（本地预览那份 `news-hub/static/ads.txt` 也同步改）。

### 7.4 GTM

- 容器 ID 只写在两处：`static/index.html` 和 `pipeline/render.py` 的 `TEMPLATE`；
- 页面已带 GTM 标准嵌入和 `<noscript>`；
- 在 GTM 后台里添加 GA4 配置标签，发布容器。

---

## 8. 日常维护

### 8.1 改了东西之后怎么生效

| 改了什么 | 怎么生效 |
|---|---|
| 新闻源 `sources.py` / Markets 源 `pipeline/markets_build.py` / Trending 源 `pipeline/trending_build.py` | push 后等下一次 10 分钟任务，或手动跑一次该工作流 |
| Videos 源 / 过滤 / 权重 `pipeline/videos_build.py`（保留天数 `KEEP_DAYS`） | push 后等下一次 30 分钟任务，或手动跑「Sortwater · Videos」 |
| Directory 链接 `pipeline/links_data.json` | `python build_all.py --directory`（或 `pipeline/links_build.py`）→ 再跑「部署 Worker（免费版）」 |
| Tools 外链 `pipeline/tools_data.json` / 计算器 `pipeline/tools_calc.js`、`tools_calc.html` | `python build_all.py --tools` → 再跑「部署 Worker（免费版）」 |
| Tech/Bio 算法（在 `pipeline/tech_build.py`、`bio_build.py`） | 等每小时任务，或手动跑「Sortwater · Tech / Bio」 |
| 样式 `static/style.css`、图片、`static/index.html`、`pipeline/render.py` | 「部署 Worker（免费版）」手动跑一次，或等每小时 Tech/Bio 部署 |
| Worker 代码 `cloudflare/src/*` | 「部署 Worker（免费版）」或等每小时部署（里面会 `wrangler deploy`） |
| 只改 `static/markets.html` / `trending.html` / `videos.html` 模板 | 会由各自管线重新生成，旧页面不能只手改 |

### 8.2 想改 Worker 名称（URL）

`wrangler.free.toml` 和 `wrangler.toml` 里的 `name = "sortwater"` 改成你想要的，
重新部署即可。改完网址会变成 `https://<新名字>.<子域>.workers.dev`。

### 8.3 换 GTM / KV / 域名

- GTM ID：见 7.4；
- KV namespace：改 `wrangler.free.toml`（和 `wrangler.toml`）里的 `id`；
- API Token 轮换：Cloudflare 建新 token → 改 GitHub Secret `CF_API_TOKEN` → 作废旧 token。

### 8.4 关于「每 20 分钟 / 每小时」这些频率

- 新闻 + Markets + Trending：`cloudflare-sync.yml` 的 `cron: '*/10 * * * *'`；
- Tech/Bio：`sections-sync.yml` 的 `cron: '17 * * * *'`；
- 改 cron 之前看一眼免费额度（KV 写 ≈ 每轮 5 个键；Actions 公共仓库不计分钟）。

---

## 9. 常见问题排查

| 现象 | 原因 | 解决 |
|---|---|---|
| 工作流报 `missing env` / `401` / `10000 Authentication error` | Secret 未加或填错 | 检查 `CF_API_TOKEN`、`CF_ACCOUNT_ID`、`CF_KV_NAMESPACE_ID` |
| Worker 部署报 KV id 非法 | `wrangler.free.toml` 还是占位符 | 改成 3.3 的 Namespace ID 再 push |
| 页面一直「首次抓取还没完成」 | KV 为空（第 2 步没跑）或 id 不对 | 手动跑一次 News + Markets + Trending；检查 KV 里的 `snapshot` |
| Tech/Bio 一直是旧的 | 每小时工作流还没跑，或只改了静态文件 | 手动跑「Sortwater · Tech / Bio」 |
| 改样式后线上没变 | 样式是静态资源，需要部署 | 手动跑「部署 Worker（免费版）」 |
| 定时任务 60 天后不跑了 | 公共仓库长期无提交 | 确认 `keepalive.yml` 还在、Actions 权限是 Read and write |
| 某源一直失败 | 对方网站反爬 / 拦截数据中心 IP | 正常现象，看 Actions 日志里的失败源；可在 `sources.py` 里换掉 |
| 页面偶尔 500 / 空数据 | KV 读取失败或上游超时 | 重跑一次工作流；看 Worker Logs（Cloudflare → Workers → sortwater → Logs） |
| 行情条不动 | `/api/quotes` 被拦或部署没更新 | 打开 `/api/quotes` 看是否返回 JSON；确认 Worker 已重新部署 |
| 点链接回到 Google 报错 | 该条目的 GN 链接解析失败，保留了原链接 | 删掉 KV 里 `gn_cache` 对应项（或整键）后重跑 10 分钟任务 |
| 私有仓库跑不起来 | 免费 2,000 分钟/月不够 | 改回 Public；或把频率降到每小时（`0 * * * *`） |

---

## 10. 免费额度一览（照现在的配置）

| 项目 | 用量 | 免费额度 | 结论 |
|---|---|---|---|
| GitHub Actions（公共仓库） | 每 10 分钟一轮 + 每小时一次 Tech/Bio | **不计分钟数** | ✅ |
| Cloudflare Worker 请求 | 访客 × 页面/接口 | 10 万次/天 | ✅ |
| Cloudflare KV 写入 | 约 840 次/天 | 1,000 次/天 | ✅（接近但够用） |
| Cloudflare KV 读取 | 每次刷新 1 次 | 10 万次/天 | ✅ |
| Worker 部署次数 | 每小时 1 次 | 免费版不限 | ✅ |

> 如果以后把 Markets/Trending 也放进每 10 分钟以外的任务，KV 写入可能超过
> 1,000 次/天，到时候把某个 KV 写入改成「变化时才写」即可。

---

## 11. 回滚 / 更新

- 所有改动都在 Git 里：GitHub 仓库 → Commits → 找到之前的提交 → 回退（Revert）再 push；
- Worker 代码和静态资源：回退后再跑一次「部署 Worker（免费版）」；
- 数据（KV）不会被代码回退影响；要清空就删对应的 KV 键。

---

## 12. 安全

- **不要把 API Token 写进代码/文档**，只放 GitHub Secrets；
- Token 用最小权限；泄露后立刻在 Cloudflare 作废重建；
- KV Namespace ID 不是密钥，可以公开；
- 仓库 Public 时，抓取用的是 GitHub Actions 的 IP；`/api/refresh` 默认关闭（需要 `REFRESH_TOKEN` 才启用）。

---

## 13. 附：这个仓库里跟部署有关的文件

```
.github/workflows/cloudflare-sync.yml   新闻 + Markets + Trending → KV
.github/workflows/sections-sync.yml     Tech/Bio 每小时构建 + 部署
.github/workflows/deploy-worker.yml     手动部署 Worker
.github/workflows/keepalive.yml         每日保活提交
.cloudflare 配置：
  cloudflare/wrangler.free.toml         免费版（没有 cron）
  cloudflare/wrangler.toml              付费版（Worker 自带 cron，$5/月）
  cloudflare/src/index.js               Worker 入口（/api/stories、/api/quotes、/sitemap.xml…）
  cloudflare/src/aggregate.js           付费版用的抓取/聚类
工具：
  tools/sync-kv.py                      写 KV / 读 KV
  build_all.py                          --news / --markets / --trending / --sections / --all
```
