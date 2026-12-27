# 免费部署指南（$0）

照着做，大约 **15 分钟**，你会得到一个属于自己的新闻聚合站：

```
https://sortwater.你的子域.workers.dev
```

全程不花钱，**不需要服务器，本地也不用装 Node 或 Python** —— 代码推上去之后，
所有操作都在 GitHub 网页和 Cloudflare 网页上点完。（推送那一步用 git，没有 git 见步骤 1 的替代方案。）

---

## 开始前先做两个决定

### 决定一：仓库要公开还是私有？

**推荐公开。** 这个决定会直接影响刷新频率。

| | 公开仓库 ✅ 推荐 | 私有仓库 |
|---|---|---|
| 代码谁能看 | 全世界（可 clone / fork） | 只有你 |
| Actions 免费额度 | **不计分钟数** | 2,000 分钟/月 |
| 能做到的刷新 | **10 分钟** | 60 分钟（再快就超额度） |
| 60 天不提交会被停用？ | 会，但仓库里已带保活工作流，自动免疫 | 不会（这条只针对公共仓库） |
| 法律上 | 没许可证 = 保留所有权利，但技术上挡不住复制 | 别人看不到 |

> 为什么推荐公开：**网页前端代码本来就是公开的**（任何人按 F12 就能下载 `app.js`、
> `style.css`），私有仓库多保护的只是抓取逻辑、源清单、聚类参数这些「配方」——
> 而这些东西的价值远不如「有人在维护、IP 没被封、能稳定更新」。
> 换来的是 3 倍的鲜度和零成本。

真要改私有：把 `.github/workflows/cloudflare-sync.yml` 的 cron 改成 `0 * * * *`（每小时），
并删掉 `.github/workflows/keepalive.yml`。

### 决定二：刷新间隔设多少？

GitHub 计费规则是**每个 job 的时长向上取整到分钟** —— 跑 25 秒也算 1 分钟。
一次运行实际耗时 40–70 秒，所以按 **1–2 分钟**算。

| 间隔 | 次/月 | 按 1 分钟 | 按 2 分钟 | 私有仓库 2,000 额度 |
|---|---|---|---|---|
| **10 分钟** | **4,320** | **4,320** | **8,640** | ❌ 私有必超 / ✅ 公开随便跑 |
| 30 分钟 | 1,440 | 1,440 | 2,880 | ⚠️ 私有太紧 |
| 45 分钟 | 960 | 960 | 1,920 | ⚠️ 私有临界 |
| 60 分钟 | 720 | 720 | 1,440 | ✅ 私有安全 |
| 2 小时 | 360 | 360 | 720 | ✅ 私有很宽裕 |

- **公开仓库（默认）**：`*/10`，不计分钟数，随便跑
- **私有仓库**：必须改成 `0 * * * *`（每小时），否则月底额度告警

代码里已经按 **10 分钟 / 公开仓库** 配好了。

---

## 先搞懂一件事：为什么不是「让 Cloudflare 每 X 分钟构建一次」

你可能会想：把项目放上 Cloudflare Pages，设个定时器让它定时重新构建不就行了？

两个硬数字堵死了这条路：

- Pages **没有定时器**，只有 Deploy Hook（一个地址，POST 一次构建一次）
- 就算每 10 分钟一次 = **4,320 次构建/月**，Pages 免费版只给 **500 次/月**

所以免费方案是反过来的：**让 GitHub 的免费机器去抓新闻，Cloudflare 只负责发网页。**

```
┌──────────────────────────┐
│ GitHub Actions（免费）    │  按上面选的间隔
│ 跑 tools/sync-kv.py      │  → 抓 35 个 RSS + 聚类
└────────────┬─────────────┘
             │ 写入 634 KB 的 JSON
             ▼
      ┌─────────────┐
      │ Cloudflare  │
      │    KV 存储   │
      └──────┬──────┘
             │ Worker 只读一个字符串
             ▼
      ┌─────────────┐
      │   Worker    │  → 静态页面 + /api/stories
      └─────────────┘  → 你的网址
```

为什么 Worker 不能自己抓？**免费版 Worker 每次调用只有 10ms CPU**，而解析 35 个源再聚类
要几百毫秒，差两个数量级。而「读一个 KV 键、把字符串吐回去」只要几毫秒，免费额度绰绰有余。

---

## 你需要准备的

| 需要什么 | 花钱吗 | 说明 |
|---|---|---|
| 一个 GitHub 账号 | 免费 | 仓库公开或私有都行，见上面「决定一」 |
| 一个 Cloudflare 账号 | 免费 | 不用绑卡，免费版就够 |
| 一台能打开浏览器的电脑 | — | 不需要装任何开发工具 |

---

## 全流程一览

| 步骤 | 在哪做 | 大概耗时 |
|---|---|---|
| 1. 把代码推到 GitHub | GitHub | 3 分钟 |
| 2. 建一个 KV 命名空间 | Cloudflare 网页 | 2 分钟 |
| 3. 把 KV 的 id 填进配置 | GitHub 网页 | 1 分钟 |
| 4. 建一个 API Token | Cloudflare 网页 | 2 分钟 |
| 5. 配 3 个 Secret | GitHub 网页 | 2 分钟 |
| 6. 部署 Worker | GitHub Actions | 2 分钟 |
| 7. 灌第一份数据 | GitHub Actions | 2 分钟 |

做完第 7 步，站点就有内容了；之后按你设的间隔自动更新，不用再管。

---

## 步骤 1：把代码推到 GitHub

**这个 `sortwater` 文件夹就是要推到 GitHub 的东西。** 在它这一层执行：

```bash
cd sortwater
git init
git add .
git commit -m "SORTWATER 新闻聚合"
git branch -M main
```

然后去 GitHub 点 **New repository**，名字随意（比如 `sortwater`），按「决定一」选 Public 或 Private，
**四个初始化选项全部保持关闭**（不要勾 README、不要勾 .gitignore、不要加许可证、哈希算法用默认 SHA-1）。

> 为什么要关掉：仓库一旦不是空的，你本地 `git push` 会被拒绝，还得先 `git pull --rebase`。
> 这些文件项目里本来就有，让 GitHub 再生成一份只会打架。

建好后把地址换成你自己的：

```bash
git remote add origin https://github.com/Benyin888/ykhnews.git
git push -u origin main
```

> `.gitignore` 已经排除了 `site/`、`node_modules/` 这些构建产物，不用担心推上去一堆垃圾。
>
> **没有 git？** 打开刚建好的仓库页面 → **Add file** → **Upload files**，
> 把整个 `sortwater` 文件夹拖进浏览器（网页会保留目录结构），下面填一句 commit 说明，点提交。
> 或者装一个 [GitHub Desktop](https://desktop.github.com/)，图形界面点点就行。

> **`sortwater` 和 `news-hub` 是什么关系？**
> `news-hub` 是本地自用那份（双击桌面快捷方式看新闻），不推到 GitHub；
> `sortwater` 是发布用这份（含 GitHub Actions、Cloudflare Worker、部署配置）。
> 两边各有 `aggregator.py`、`sources.py`、`static/` 三份重复的代码 ——
> 改了本地那三样东西之后，双击 `news-hub\同步到 sortwater.cmd` 复制过来即可。

---

## 步骤 2：建一个 KV 命名空间

登录 [dash.cloudflare.com](https://dash.cloudflare.com)，左侧找 **Workers & Pages**（新版可能叫
**Storage & Databases**）→ **KV** → **Create instance**（或 Create a namespace）。

- 名字填 `SORTWATER`（这只是个显示名，叫什么都行）
- 点创建
- 创建完点进去，页面上的 **Namespace ID** 就是你要的那串（形如 `a1b2c3d4e5f6...`），复制下来

> 真正重要的是那串 **ID**，不是名字。配置里 `binding = "SORTWATER"` 是代码里的变量名，
> 那个别改；命名空间叫什么不影响。

---

## 步骤 3：把 KV 的 id 填进配置

在 GitHub 仓库里打开 `cloudflare/wrangler.free.toml`，点右上角铅笔图标编辑，
把这一行：

```toml
id = "REPLACE_WITH_YOUR_KV_ID"
```

换成你刚复制的 id：

```toml
id = "a1b2c3d4e5f6..."
```

拉到下面点 **Commit changes**。

> 只用免费版的话，`wrangler.toml`（付费版配置）**不用改**。

---

## 步骤 4：建一个 API Token

Cloudflare 右上角头像 → **My Profile** → **API Tokens** → **Create Token**。

选模板 **Edit Cloudflare Workers**（这个模板同时给了部署和写 KV 的权限），
然后 Create Token。

**这串 token 只显示一次，立刻复制保存。**

> 如果你自己拼权限，最少需要两项：
> `Account → Workers Scripts → Edit` 和 `Account → Workers KV Storage → Edit`。
> 少了 Workers Scripts 就没法部署，少了 KV Storage 就没法写数据。

**同时记下 Account ID**：回到 Workers & Pages 首页，右侧栏有 **Account ID**；
或者看浏览器地址栏 `dash.cloudflare.com/后面那串` 就是。

---

## 步骤 5：配 3 个 Secret

GitHub 仓库 → **Settings** → 左栏 **Secrets and variables** → **Actions** →
**New repository secret**，加三个：

| Name | Secret 填什么 |
|---|---|
| `CF_API_TOKEN` | 步骤 4 复制的 token |
| `CF_ACCOUNT_ID` | 你的 Account ID |
| `CF_KV_NAMESPACE_ID` | 步骤 2 的 Namespace ID |

名字必须一模一样（大小写敏感），代码里就是按这三个名字读的。

---

## 步骤 6：部署 Worker

GitHub 仓库 → **Actions** 标签页 → 左栏点 **部署 Worker（免费版）** →
右边 **Run workflow** → 下拉框保持默认 `wrangler.free.toml` → 绿色 **Run workflow**。

等 2–3 分钟（它会先重建 Tech/Bio 再部署）刷新页面，会出现一条运行记录。点进去看 **wrangler deploy** 这一步的日志，
成功的话末尾会有类似：

```
Total Upload: 34.72 KiB / gzip: 11.12 KiB
Uploaded sortwater (1.23 sec)
Deployed sortwater
  https://sortwater.你的子域.workers.dev
```

**把这个网址记下来，就是你的站点。**

> 如果日志里报错说没有 `workers.dev` 子域（You need to register a workers.dev subdomain），
> 回 Dashboard 首页按提示起个名字（比如 `yourname`），再跑一次 workflow 就行。
>
> 如果你之前部署过付费版（带 cron）的配置，这次用免费版配置部署会把 cron 一起摘掉，
> 这是预期的 —— 抓取改由 GitHub Actions 负责。

---

## 步骤 7：灌第一份数据

Actions 页 → 左栏 **Sortwater · News + Markets + Trending** → **Run workflow** → 绿色按钮。

这次会跑 1 分钟左右（要真的去抓 35 个网站）。日志里应该看到：

```
[kv] 开始抓取…
[kv] 35/35 源 · 585 条 · 438 事件（多源 48）· 用时 24.1s
[kv] payload 634 KB
[kv] 已写入 KV 键 'snapshot'（HTTP 200）
本次耗时 41s（GitHub 按分钟向上取整计费）
```

刷新你的网址 —— 内容出来了。

---

## 验证清单

按顺序确认，全绿就说明部署成功：

- [ ] 打开 `https://sortwater.xxx.workers.dev`，能看到新闻卡片
- [ ] 顶部显示「35/35 源在线 · 585 条 · 438 事件」
- [ ] 点任意标题，跳转到该媒体的原网站（新标签页）
- [ ] 打开 `/api/health`，返回 `{"ok":true,"ready":true}`
- [ ] Actions 里「Sortwater · News + Markets + Trending」的**下一次运行时间**符合你设的间隔
- [ ] 过一个间隔后再刷新页面，顶部「抓取」时间变了

---

## SEO：已经内置了什么

部署完不用再做配置，下面这些 URL 都是 **Worker 按请求地址动态生成**的，所以换成任何自定义域名都自动生效：

| URL | 内容 |
|---|---|
| /robots.txt | Allow: /，禁止 /api/，并指向 sitemap |
| /sitemap.xml | 八个页面（/、/tech、/bio、/markets、/trending、/videos、/directory、/tools），首页带 lastmod（新闻快照时间） |
| /feed.xml | 最新 40 条头条的 RSS（浏览器里可以直接订阅） |
| /markets.html | 证券栏目（KV markets_html 优先，静态文件兜底） |
| /trending.html | 热搜栏目（KV `trending_html` 优先，静态文件兜底） |
| /videos | 热门视频栏目（KV `videos_html` 优先，静态文件兜底；需要 YOUTUBE_API_KEY） |
| /directory | 网址导航（纯静态，无定时任务；`pipeline/links_build.py` 生成） |
| /tools | 工具（站内计算器 + 常用工具外链，纯静态，无定时任务；`pipeline/tools_build.py` 生成） |

八个页面的 <head> 里也都补齐了：description、canonical、Open Graph、Twitter Card、JSON-LD
（首页是 WebSite，Tech/Bio 是 ItemList，列出该页条目）、以及 <link rel="alternate" type="application/rss+xml">。
Tech/Bio 是服务端渲染的，爬虫能直接读到 25 条 / 20 条标题；首页的新闻列表是前端 JS 拉取渲染的
（Google 会执行 JS，Bing 的支持弱一些）。

**部署后要做的**：去 [Google Search Console](https://search.google.com/search-console) 添加你的域名
（workers.dev 的地址也可以，但自定义域名效果最好），提交 https://你的域名/sitemap.xml。
Bing 的 Webmaster Tools 同理。

---

## 之后的自动运行（三个定时任务，一个入口）

所有抓取都从同一个脚本进：`build_all.py`。两个工作流按不同节奏调用它。

| 工作流 | 节奏 | 跑什么 | 产出 |
|---|---|---|---|
| **Sortwater · News + Markets + Trending** | 每 10 分钟 | `build_all.py --news --markets --trending` | 新闻快照、Markets 页、Trending 页写进 KV |
| **Sortwater · Tech / Bio** | 每小时 | `build_all.py --sections --days 7` | 抓 Tech + Bio（7 天窗口）→ 渲染 `static/tech.html`、`bio.html` → 部署 Worker |
| **Sortwater · Videos** | 每 30 分钟 | `build_all.py --videos` | YouTube 英语 6 区热门视频 → KV（`videos_state` / `videos_html`，保留 3 天） |

**为什么一个走 KV、一个走部署**

- 新闻 + Markets 每 10 分钟一次 = 一天 144 轮。**KV 写入每天 1,000 次**，随便写；但如果每次都部署，
  会撞 Cloudflare 的脚本上传配额。所以新闻只写数据，不碰部署。
- Markets / Trending 也是渲染好的整页 HTML，写进 KV（键 `markets_html`、`trending_html`），
  Worker 的 `/markets.html`、`/trending.html` 优先读它。每 10 分钟变一次，不能走部署。
- Trending 是有状态的：每次运行读 KV 的 `trending_state`（上次见过的题目）→ 合并本次抓到的 →
  丢掉 3 天前的 → 写回。这样页面能看到「3 天内出现过的热搜」，而不只是这一刻。
- Tech/Bio 每小时一次，一天部署 24 次 = 720 次/月。Cloudflare 免费版**不限制部署次数**
  （限制的是 10 万次访客请求、100 个 Worker 脚本），所以这部分也不用花钱。

两个跑完你都不用管。你打开网页时，Worker 从 KV 读最新快照（2 分钟边缘缓存）。

**实际触发时间会比设定晚几分钟**，GitHub 官方明确说定时任务「高负载时可能延迟，甚至丢弃」，
整点前后最明显。所以设 10 分钟，实际往往是 10–25 分钟一次。
这是 GitHub 的调度决定的，与代码无关。

---

## 日常维护

| 想做的事 | 怎么做 |
|---|---|
| 改新闻频率 | 编辑 `.github/workflows/cloudflare-sync.yml` 里的 `cron:`；**改之前先看额度表** |
| 改 Tech/Bio 频率 | 编辑 `.github/workflows/sections-sync.yml` 里的 `cron:`（UTC，北京 = UTC+8） |
| 加/删新闻源 | 改 `sources.py`，提交即可，下次 10 分钟那轮自动生效 |
| 改 Markets 源 | 改 `pipeline/markets_build.py` 的 `DIRECT` / `QUERIES` |
| 改前端样式 | 改 `static/style.css`，然后跑一次「部署 Worker」或等第二天日报 |
| 改 Tech/Bio 的采集或排序 | 在 `D:\chuanqi\tech-front`、`D:\chuanqi\bio-tech` 里改，然后双击 `news-hub\同步到 sortwater.cmd`，提交 |
| 看抓取有没有出错 | Actions 里对应运行记录的日志 |
| 手动抓一次新闻 + Markets + Trending | Actions → Sortwater · News + Markets + Trending → Run workflow |
| 手动生成一次 Tech/Bio | Actions → Sortwater · Tech / Bio → Run workflow |
| 查本月用了多少分钟 | Settings → Billing → Actions（私有仓库才有意义） |
| 绑自己的域名 | Cloudflare → Workers & Pages → sortwater → Settings → Domains & Routes → Add custom domain |

### 本地想跑一次全套

```bash
cd sortwater
python build_all.py --news        # 新闻（约 30 秒），会写 KV，需要三个环境变量
python build_all.py --sections    # Tech/Bio（约 1–6 分钟），只写 static/，不需要网络凭据
python build_all.py --all         # 两个都来

python tools/sync-kv.py --dry-run # 只想看看抓到了什么、不写云端
```

---

## 常见问题

| 现象 | 原因 / 怎么办 |
|---|---|
| Actions 报 `Authentication error [code: 10000]` | token 不对或权限不够。重新建 token，确保含 `Workers Scripts:Edit` 和 `Workers KV Storage:Edit` |
| Actions 报 `Couldn't find a KV namespace with id ...` | 步骤 3 的 id 没填、填错，或者填进了 `wrangler.toml` 而不是 `wrangler.free.toml` |
| Actions 报 `Missing CF_API_TOKEN` | Secret 名字拼错（大小写敏感），或者加在了 Variables 而不是 Secrets |
| 页面能打开，但一直「首次抓取还没完成」 | KV 还是空的。跑一次「Sortwater · News + Markets + Trending」workflow |
| 页面打开了，`/api/stories` 返回 HTML | Worker 没部署成功，或者部署的是旧版本。重跑「部署 Worker」 |
| 某些源是红点 / 显示「退避中」 | **正常**。这些站的 WAF 会拒绝数据中心 IP（GitHub 和 Cloudflare 的出口都是机房地址）。源码没坏，页面会如实显示 |
| 顶部「快照 N 小时前」 | 定时任务没跑或一直失败。去 Actions 看最近一次运行为什么红 |
| 私有仓库，月底额度告警 | 间隔设太密了。改成 `0 * * * *`（每小时），或把仓库设为 Public |
| 公共仓库连续 60 天没动，突然不更新 | GitHub 会自动停用公共仓库的定时工作流。仓库里已经带了 `keepalive.yml`（每天提交一次时间戳），正常情况下不会发生；如果发生，手动跑一次即可恢复 |
| 想改端口 / 本地预览 | 见 `README.md` 的「本地跑」一节，和云端部署互不影响 |

---

## 免费额度够不够

按**公开仓库 + 10 分钟一次**（默认配置）= **4,320 次/月**：

| 项目 | 用量 | 免费额度 | 余量 |
|---|---|---|---|
| KV 写入（不同键） | 72/天 | 1,000/天 | 充足 |
| KV 读取 | 每次页面访问 1 次 | 100,000/天 | 充足 |
| KV 存储 | 0.63 MB | 1 GB | 充足 |
| Worker 请求 | 访客数 | 100,000/天 | 充足 |
| 静态资源 | 34 KB | 不计量 | — |
| GitHub Actions（**公开仓库**） | 4,320 次/月 | **不计分钟数** | 充足 |
| GitHub Actions（私有仓库） | 4,320–8,640 分钟/月 | 2,000 分钟 | ❌ 超（私有要改成每小时） |
| Tech/Bio（每小时，另加） | 约 1,800 分钟/月 | 同上 | 公开仓库不计 |

**一句话：仓库公开，这套方案永远不花钱，而且 10 分钟就更新一次。**
改成私有的话，必须把频率降到每小时，否则月底额度告警。

---

## 附录 A：本地装了 Node 的话，更快的路

如果你本地有 Node 18+，可以跳过步骤 6，直接：

```bash
cd cloudflare
npm install
npx wrangler login
npx wrangler kv namespace create SORTWATER   # 也可以这条命令建 KV，省掉步骤 2
npx wrangler deploy -c wrangler.free.toml
```

后续更新也一样：`npx wrangler deploy -c wrangler.free.toml`。

---

## 附录 B：什么时候值得花那 $5

免费版的代价是**不准时**（会晚几分钟到十几分钟）和**依赖 GitHub**。如果你：

- 需要准点刷新（Cloudflare 的 cron 是准的，GitHub 的不是）
- 不想让抓取依赖 GitHub Actions
- 想让私有仓库也能 10 分钟一次（私有仓库 + 每小时是免费的，但再快就要么公开要么付费）

那可以升级到全托管版：Workers Paid $5/月，Worker 自己的 cron 定时抓一次，不经过 GitHub。
切换方法：

1. 把 KV id 也填进 `cloudflare/wrangler.toml`
2. Actions 里跑「部署 Worker（免费版）」，配置选 `wrangler.toml`
3. 去 Actions 把「Sortwater · News + Markets + Trending」工作流停掉（Settings → Actions → 该工作流 → Disable）

细节见 `cloudflare/README.md`。

---

## 附：仓库里跟部署有关的东西

```
sortwater/                                    ← 推到 GitHub 的就是这个文件夹
├── build_all.py                            唯一入口：--news / --sections / --all
├── pipeline/                               Tech + Bio 采集与渲染（原样复制的两套管钱）
├── aggregator.py / sources.py              聚合核心 + 源清单
├── static/                                 前端（Worker 直接托管）
├── cloudflare/
│   ├── wrangler.free.toml                  ← 你只改这一个文件（填 KV id）
│   ├── wrangler.toml                       付费版配置，免费版忽略
│   └── tools/export-sources.py             改完 sources.py 后跑一次
└── .github/workflows/
    ├── cloudflare-sync.yml                 新闻 + Markets：每 10 分钟写 KV
    ├── sections-sync.yml                   Tech/Bio：每小时抓取 + 部署静态页
    ├── deploy-worker.yml                   手动：重建 Tech/Bio 后部署 Worker
    └── keepalive.yml                       每天提交一次，防止公共仓库被停用
```

本地自用的那份在隔壁 `news-hub\`，双击桌面「聚合新闻」用的就是它，和部署互不影响。

还有一份通用部署说明（VPS / Docker / Pages / 付费版 Cloudflare）在 `README.md`，
这份文件只看免费版就够。
