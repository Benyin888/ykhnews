# Sortwater · 美国新闻聚合

把美国三十多个新闻网站的头条抓到一处：同一件事的多家报道并排展示，
点任意标题直接跳回原网站。另有 Tech、Bio、Markets、Trending、Videos、Directory、Tools 栏目。

**这个文件夹是「发布用」的那份** —— 要推到 GitHub、部署到 Cloudflare 的就是它。
部署仓库：**https://github.com/Benyin888/ykhnews**。

- 从零到上线的**详细分步教程**（GitHub + Cloudflare + 验证清单 + 排错）：
  **[DEPLOY-GITHUB-CLOUDFLARE.md](DEPLOY-GITHUB-CLOUDFLARE.md)**
- 免费额度 / 架构取舍说明：**[DEPLOY-FREE.md](DEPLOY-FREE.md)**

本地看新闻那份在隔壁 `..\news-hub`（双击桌面快捷方式用的）。

全部代码：不需要 API key、不装第三方库（只要 Python 3.8+）。

---

## 一个入口，几种跑法

所有抓取都从 `build_all.py` 进，内部调用互不干扰的几条管线：

```
build_all.py --news        # 40 多个新闻源 → 聚类 → 写 Cloudflare KV（约 30 秒）
build_all.py --markets     # 中美金融媒体 + 监管 + 期货/期权 → static/markets.html + KV markets_html
build_all.py --trending    # 微博/百度/头条/抖音/B站/Google Trends/HN 热榜 → KV（状态保留 3 天）
build_all.py --videos      # YouTube 英语 6 区热门视频 → KV（累积保留 3 天，需要 YOUTUBE_API_KEY）
build_all.py --sections    # Tech + Bio 两套管线 → 渲染 static/tech.html、bio.html（约 2 分钟）
build_all.py --directory   # Directory（静态网址导航，15 类 638 条外链）
build_all.py --tools       # Tools（12 个站内计算器 + 105 条常用工具外链，静态）
build_all.py --all         # 全都跑
```

| 内容 | 管线 | 节奏 |
|---|---|---|
| News | `aggregator.py` + `sources.py` | 每 10 分钟 |
| Markets | `pipeline/markets_build.py`（中美金融媒体 + 监管 + 期货/期权/商品 + 顶部行情条 + Google News 查询） | 每 10 分钟 |
| Trending | `pipeline/trending_build.py`（微博/百度/头条/抖音/B站/Google Trends/HN 热榜） | 每 10 分钟 |
| Videos | `pipeline/videos_build.py`（YouTube Data API 英语 6 区热门榜，过滤新闻政治 / Shorts，点卡片嵌入播放） | 每 30 分钟 |
| Tech | `pipeline/tech_build.py`（29 个 RSS + 15 个 Google News 查询 + HN 热度） | 每小时 |
| Bio | `pipeline/bio_build.py`（22 个源 + arXiv + FDA + SEC Form D） | 每小时 |
| Tools | `pipeline/tools_build.py`（12 个浏览器内计算器 + 105 条精选工具外链） | 无定时任务（纯静态） |

Tech/Bio 两个脚本是从 `D:\chuanqi\tech-front`、`D:\chuanqi\bio-tech` **原样复制**过来的，
采集和排序算法一行没改，只是换了运行目录（各自写自己的 `pipeline/work/*/out/`）。

**保留期**：News 保留 36 小时；**Tech / Bio 保留最近 7 天**；Markets / Trending / Videos 保留最近 3 天。

**Markets 顶部行情条**：DJIA、S&P 500、NASDAQ、VIX、US 10-YR、OIL、GOLD、SOYBEAN、BITCOIN、
SHANGHAI、SHENZHEN、HANG SENG、USD/CNY。生成页面时随每 10 分钟任务抓一次；页面里的 quotes.js
每 60 秒调 Worker 的 /api/quotes（边缘缓存 60 秒）就地刷新，不重载整页。本地 server.py 也有 /api/quotes。
Trending 页面顶部是**微博热搜完整 50 条**（按微博自己的排名，左右两列排）；同名话题若也上了百度/头条等榜，条目上会标 lso on ...。下面依次是「其它中文热榜」（两列）和「英文热榜」（单列）。它是**有状态**的：每 10 分钟拍一次快照，把 3 天内出现过的题目合并去重（状态存 KV 的
`trending_state`），所以页面上既能看到刚爆的，也能看到还在榜上的。
X（Twitter）的趋势没有免登录接口，英文侧用 Google Trends US + Hacker News 代替。

**Videos（热门视频）**：YouTube Data API v3 的英语 6 区（US / GB / CA / AU / IE / NZ）热门榜，
过滤新闻政治类和 Shorts，按 播放量 40% + 评论数 30% + 评论率 15% + 点赞率 10% + 时效 5% 排序，
累积保留 3 天；点击卡片原地嵌入播放（youtube-nocookie）。需要 GitHub Secret `YOUTUBE_API_KEY`，
申请步骤见 [DEPLOY-GITHUB-CLOUDFLARE.md](DEPLOY-GITHUB-CLOUDFLARE.md) 3.5 节。

**Directory（网址导航）**：静态精选链接页，15 个分类、638 条链接 —— 中美大学（美国 101 含常春藤/文理学院、中国 164 含全部 985 + 各省重点）、留学与大学排名、重要期刊、论文查询入口、生命科学数据库、
重点科研机构、主要医院、数据与统计、金融数据与申报、科技与 AI 实验室、智库、法律与法院、专利与标准、政府部门、国际组织；支持页面内搜索过滤，全部外链官网。**没有任何定时任务**，
改 `pipeline/links_data.json` 后运行 `python build_all.py --directory`（或 `python pipeline/links_build.py`）重新生成。

**Tools（工具）**：纯静态页，12 个**浏览器内计算器**（BMI、BMR/每日热量、房贷/贷款、复利、单位换算、日期差、百分比、小费/AA、销售税、GPA、时薪↔年薪、工时）+ 9 个分类、105 条欧美常用工具外链（计算器、钱/税、时间、写作/学习、文件/图片、网络/安全、出行/天气/快递、参考/查证、日常/课堂）。计算器逻辑在 `pipeline/tools_calc.js`（纯函数，前端运行，不上传数据），外链在 `pipeline/tools_data.json`；改完运行 `python build_all.py --tools` 重新生成。**没有定时任务，也不用 KV**。

---

## 链接直连原站（Google News 跳转解析）

Tech / Bio / Markets 有一些条目来自 Google News。它给的 `<link>` 是 `news.google.com/rss/articles/...`
这样的**跳转链接**，用户点开会先经过 Google 中转页；短时间内点得多了，Google 还会弹
「We're sorry… automated queries」拦截页（不是站点链接写错，是 Google 的反爬机制）。

所以构建页面时用 `pipeline/gn_resolve.py` 把跳转链接解析成**发布方原始网址**（获取中转页里的
`data-n-a-sg` / `data-n-a-ts`，调 batchexecute 换取真实 URL）。结果按文章 id 缓存在
KV 的 `gn_cache`，同一篇不重复解析；解析失败就保留原链接，不影响页面生成。

---

## 统计代码

所有页面都装了 Google Tag Manager（容器 `GTM-N48QZXDL`）。ID 只写在两处：

- `static/index.html`（首页）
- `pipeline/render.py` 里的 `TEMPLATE`（Tech / Bio / Markets / Trending 都由它生成）

换 ID 改这两处，然后重跑 `build_all.py` 对应命令即可。页面 `<body>` 后也带了 GTM 的 `<noscript>` 兜底。

---

## 部署

两种部署形态（$0 或 $5/月）、以及从零到上线的每一步，都在 **[DEPLOY-FREE.md](DEPLOY-FREE.md)**。

```bash
cd sortwater && npm install --prefix cloudflare   # 只有 wrangler
npx --prefix cloudflare wrangler deploy -c cloudflare/wrangler.free.toml
```

> 注意：`wrangler deploy` 会连同本地 `static/` 一起上传。如果本地 `static/tech.html` / `bio.html`
> 是很久以前提交的旧页面，这样部署会把线上刚生成的 Tech/Bio 覆盖回旧日期。
> 请先跑 `python build_all.py --sections --days 7`，或直接用 Actions 里的「部署 Worker（免费版）」（它会自动先重建）。

---

## 为什么要做「事件」而不只是标题列表

把 35 个 RSS 摆成一列，那是 RSS 阅读器，2005 年就有了。真正有用的是第二层：
同一个事件被 7 家报道时，把这 7 个标题放在一张卡片里 —— 一眼看出
**谁在怎么起标题**。这是 Techmeme、Ground News 的命门，也是这个项目的主体。

所以界面有两个视图：

- **事件**（默认）：按「几家媒体在报 + 有多新」排序，多源事件优先。
  卡片里列出各家标题、媒体倾向小圆点，以及一条左右比例条。
- **全部标题**：按时间倒序的扁平列表，就是最朴素的「把标题放一起」。

其余功能：话题筛选（政治/世界/商业/科技/健康/体育/文化）、
按媒体倾向筛选（左/偏左/中间/偏右/右）、按单个媒体筛选、标题搜索（`/` 聚焦）、
深浅色切换、桌面/手机自适应。

---

## 数据源

**在线 35 个**：NYT、WaPo、WSJ、LA Times、CNN、Fox News、NBC、ABC、CBS、NPR（含政治、国际）、
Politico、The Hill、Axios、NY Post、Newsweek、TIME、Guardian US、BBC、Al Jazeera、
Mother Jones、Salon、Slate、The Atlantic、Vox、The Intercept、ProPublica、
National Review、Blaze、Daily Caller、The Federalist、Reason、The Verge、WIRED。

**抓不到的三家**（这是现实，不是 bug）：

| 媒体 | 情况 |
|---|---|
| Associated Press | 公开 RSS 已停 |
| Reuters | 公开 RSS 已停 |
| USA Today | RSS 返回 402 付费墙 |

要补上这三家，只能写爬虫（脆弱、易被封、维护成本高）或买授权 API。
`start.cmd` 跑起来后，右栏「来源」面板会实时显示每个源的状态和条数，抓取失败的点是红的，鼠标悬停能看到原因。

倾向标签（左/偏左/中间/偏右/右）是**粗略分组**，用来快速看出报道传统，
不是任何机构的评级，页面上也这么写了。

---

## 事件是怎么聚起来的

纯本地算法，不调大模型、不发任何数据出去：

1. 抓取 RSS/Atom，抽标题、链接、时间、缩略图，同一 URL 去重；
2. 标题分词 → 新闻高频概念归一（killed/dead/dies → 同一个词；shooting/shooter/gunman 同理）→ 轻量词干还原；
3. 掉停用词和「政治口水词」黑名单（senate、court、trump、report… 这些词天天出现，不能证明是同一件事）；
4. 两两算 Dice 系数（只算有区分度的词），**要求至少共享 2 个证据词**才认作同一事件；
5. 贪心聚类：按时间倒序，逐条并入最像的已有事件；
6. 大杂烩条目（"The Week: …"、"SoundBites" 这类一条塞五六件事的）单独隔开，否则它会像枢纽一样把不相关的新闻粘在一起。

效果参考：35 个源、约 550 条标题、约 420 个事件，其中 40–50 个是多源事件。

**会出错的地方**：短标题、反讽标题、同一事件的不同阶段（"枪击发生" vs "枪手身份公布"）
可能被并到一起或拆开。页面底部有这句提醒。要更准就得上嵌入模型，那需要后端接一个模型服务。

---

## 合规边界

- 只存**标题、媒体名、时间、原文链接**和 RSS 里自带的缩略图；
- **不抓正文、不缓存全文、不做摘要搬运** —— 这是刻意设计，也是法律上最稳的做法；
- 点击永远跳原站，`rel="noopener noreferrer"`；
- 缩略图直连原站 CDN，加载失败自动退化成色块；
- 服务端每 5 分钟才刷新一次，请求带独立标识头（`X-Client`），不并发轰炸任何站点；
- 自己在本机看没问题。**要公开部署**，请先逐个站点确认 RSS 的使用条款，
  并考虑换成官方 API 或商业授权 —— 别把这一步省掉。

---

## 部署到服务器：每天定时自动聚合

有两种形态，**推荐第一种**。

| | 静态站 + 定时构建 | 常驻服务 |
|---|---|---|
| 架构 | cron 抓一次 → 生成 `site/` → nginx 托管 | `server.py` 常驻，请求时读内存快照 |
| 资源 | 每 6 小时占用 20 秒 CPU，平时零 | 一个 Python 进程常驻 |
| 适用 | 公开访问、日常看 | 随时手动刷新、内网 |
| 免费托管 | GitHub Pages / Cloudflare Pages 都行 | 需要一台机器 |

### A. 静态站 + systemd timer（Linux VPS，推荐）

```bash
# 1. 装 Python3 和 nginx
sudo apt update && sudo apt install -y python3 nginx

# 2. 把项目传到 /srv/sortwater（scp / rsync / git clone 都行）
sudo mkdir -p /srv/sortwater && sudo chown -R $USER /srv/sortwater
rsync -av sortwater/ server:/srv/sortwater/

# 3. 建好输出目录，并交给 nginx 用户（构建和托管都用 www-data）
sudo mkdir -p /srv/sortwater/site
sudo chown -R www-data:www-data /srv/sortwater/site

# 4. 先以同一个用户手动跑一次，确认能抓通
sudo -u www-data python3 /srv/sortwater/build_static.py --out /srv/sortwater/site
# 看到 "[build] 35/35 源 · 592 条 · 448 事件" 就对了

# 5. 装定时器（每 6 小时一次）
sudo cp deploy/systemd/sortwater-build.* /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now sortwater-build.timer
systemctl list-timers sortwater-build.timer     # 看下次触发时间

# 6. nginx
sudo cp deploy/nginx.conf /etc/nginx/sites-available/sortwater
sudo ln -s /etc/nginx/sites-available/sortwater /etc/nginx/sites-enabled/
sudo nginx -t && sudo systemctl reload nginx
```

**改成每天一次**：编辑 `deploy/systemd/sortwater-build.timer`，把
`OnCalendar=*-*-* 01,07,13,19:10:00` 改成 `OnCalendar=*-*-* 07:10:00`，然后
`sudo systemctl daemon-reload && sudo systemctl restart sortwater-build.timer`。

不想用 systemd 就 `sudo crontab -u www-data -e`，把 `deploy/crontab.example` 里的行粘进去。

```bash
# 手动触发一次、看日志
sudo systemctl start sortwater-build.service
journalctl -u sortwater-build.service -n 30 --no-pager
```

### B. 常驻服务（要随时手动刷新时用）

```bash
# 直接用
python3 server.py 8765

# 或者交给 systemd（文件写在 deploy/systemd/sortwater-live.service）
sudo cp deploy/systemd/sortwater-live.service /etc/systemd/system/
sudo systemctl enable --now sortwater-live
```

对外暴露的话，前面套一层 nginx 反代到 `127.0.0.1:8765`，别把裸端口开到公网。

### C. 没有服务器：Cloudflare Workers（推荐，免费）

现在仓库的正式部署方式就是 Cloudflare Workers + KV，已配好工作流，**不需要再开 GitHub Pages**：

- 每 10 分钟：`cloudflare-sync.yml` → 新闻 + Markets + Trending 写 KV
- 每小时：`sections-sync.yml` → Tech/Bio 重建并部署
- 部署说明见 **[DEPLOY-GITHUB-CLOUDFLARE.md](DEPLOY-GITHUB-CLOUDFLARE.md)**

> 想用纯静态托管（Cloudflare Pages / Vercel / Netlify）也可以：构建命令
> `python build_static.py --out site`，输出目录 `site`。
> 原来那份 GitHub Pages 的定时工作流（`sortwater.yml`）因为用不上已经删掉，
> 需要的话可以从 git 历史里找回，或照 `build_static.py` 自己写一个。

### D. Docker

```bash
cd deploy && docker compose up -d --build
# 打开 http://服务器IP:8080
```

`builder` 容器每 6 小时构建一次（`BUILD_INTERVAL` 秒，改成 `86400` 就是每天），
产物写到共享 volume，`web` 容器里的 nginx 直接托管。

### E. Cloudflare Workers：定时自动刷新

一个 Worker 同时托管静态前端、提供 `/api/stories`、定时刷新数据。有两种玩法：

| | 免费版（$0） | 全托管版（$5/月） |
|---|---|---|
| 谁抓取 | GitHub Actions | Worker 自己的 cron |
| 配置 | `wrangler.free.toml` | `wrangler.toml` |
| Worker 的活 | 只读 KV + 发静态文件 | 抓取、聚类、写 KV |
| 默认间隔 | **10 分钟**（公共仓库免费；私有须改每小时） | 10 分钟 |
| 实际间隔 | 会比设定晚几分钟（GitHub 调度） | 准点 |
| 前提 | 公共仓库免费；私有仓库只能每小时 | 一张 $5 的卡 |

```bash
cd cloudflare && npm install && npx wrangler login
npx wrangler kv namespace create SORTWATER   # 把 id 填进两份 toml
npx wrangler deploy -c wrangler.free.toml   # 免费版
# 或者 npx wrangler deploy                    # 全托管版（含 cron）
```

免费版的抓取由 `.github/workflows/cloudflare-sync.yml` 驱动（读三个 GitHub Secret），
跑的是 `tools/sync-kv.py` —— 也就是本仓库那套 Python 聚合器，一行没改。

完整步骤、配额、以及实测到的坑都在 **[cloudflare/README.md](cloudflare/README.md)**，
手把手版本在 **[DEPLOY-FREE.md](DEPLOY-FREE.md)**。

为什么免费版不能让 Worker 自己抓：**免费 Worker 每次只有 10ms CPU**（付费 30s），
而解析 35 个源 + 聚类要几百毫秒，差两个数量级，调参救不回来。

配额：Cloudflare 那边怎么都用不完（KV 写 1,000/天、读 10 万/天、Worker 10 万请求/天）。
**真正要算的是 GitHub Actions 分钟数**，因为计费按 job 向上取整到分钟：

| 间隔 | 次/月 | 私有仓库消耗 | 2,000 分钟额度 |
|---|---|---|---|
| **10 分钟（默认）** | 4,320 | 4,320–8,640 | 公开不限 / ❌ 私有超 |
| 60 分钟 | 720 | 720–1,440 | ✅ 私有安全 |

公共仓库的 Actions 不计分钟数，所以默认的 `*/10` 对公开仓库是免费的。

### 关于「每天」这个频率

新闻不会等你。一天构建一次的话，早上 7 点看到的可能是前一天中午的现场。
（这一段针对 VPS 静态构建那条路）建议 **6 小时一次**（systemd timer 的默认值），
或者干脆每小时——反正每次只花 20 秒、600KB 流量。

真要一天一次，那它就是个「每日简报」，建议顺手把 `MAX_AGE_HOURS` 从 36 调到 30 左右，
免得列表里混进两天前的东西。

构建脚本自带保险：**抓通的源少于 3 个就放弃本次构建**，保留上一次的静态文件，
不会因为一次网络抽风把站点清空。日志里会写清楚是哪几个源失败了。

### 公开部署前，这四件事别省

1. **逐个确认 RSS 条款**。很多站写着 “for personal use only”（NPR 的 RSS 里就有这句）。
   自己看没问题，公开挂出去要重新判断。
2. **缩略图是直连别人 CDN 的**。本机随便用；公开站点建议去掉图片，或自己转存，
   别把别人的图当成自己的 CDN 流量消耗。
3. **加来源标注**（页面上已经有了），不要转载正文，不要做全文聚合。
4. **商业用途要买授权**。AP、路透、USA Today 宁愿不给 RSS，也是这个逻辑。

---

## 文件结构

```
sortwater/                       ← 推到 GitHub 的就是这个文件夹
├── build_static.py    一次性构建，导出纯静态站（VPS / Pages 用）
├── aggregator.py      抓取、解析、去重、聚类（与 news-hub 那份一致）
├── sources.py         新闻源清单（加源改这里，然后同步给 news-hub）
├── static/            前端源文件
│   ├── index.html
│   ├── style.css
│   └── app.js
├── tools/sync-kv.py   抓取 + 写 Cloudflare KV（免费方案用）
├── site/              构建产物（不提交，gitignore 已排除）
├── deploy/
│   ├── systemd/       sortwater-build.service/.timer、sortwater-live.service
│   ├── nginx.conf     宿主机 nginx 站点配置
│   ├── nginx-docker.conf
│   ├── crontab.example
│   ├── Dockerfile / docker-compose.yml / loop.sh
│   └── windows-task.ps1   Windows 计划任务
├── cloudflare/        Workers 版：静态资源 + /api + cron + KV
│   ├── wrangler.toml / wrangler.free.toml
│   ├── src/           index.js / aggregate.js / feed.js / cluster.js
│   └── tools/         export-sources.py、test-local.mjs
└── .github/workflows/
    ├── cloudflare-sync.yml    每 10 分钟：新闻 + Markets + Trending → KV
    ├── sections-sync.yml      每小时：Tech / Bio 重建 + 部署
    ├── deploy-worker.yml      手动部署 Worker（先重建 Tech/Bio）
    └── keepalive.yml          每日保活提交（防 60 天停用定时任务）
```

> 本地自用那份在 `..\news-hub\`（server.py、start.cmd、桌面快捷方式都在那）。
> `aggregator.py`、`sources.py`、`static/` 两个文件夹各有一份 ——
> 改了本地那份后，双击 `news-hub\同步到 sortwater.cmd` 同步过来。

接口（仅常驻服务模式）：

- `GET /api/stories` → 整份快照（事件、全部标题、各源状态、统计）
- `GET /api/refresh` → 立刻重抓一次，返回耗时和统计
- `GET /api/health` → 存活检查

静态模式没有接口，页面直接读 `site/data/stories.json`，所以也能放在任意纯静态托管上。

---

## 加一个源

在 `sources.py` 的 `SOURCES` 里加一条：

```python
dict(id="example", name="Example News", short="Example", lean="center",
     feed="https://example.com/rss", home="https://example.com", topic="general"),
```

重启服务即可。`lean` 取 `left / lean-left / center / lean-right / right`，
`topic` 取 `general / politics / world / business / tech / health / sports / culture`。

---

## 常见问题

**端口被占**：`python server.py 9000`，或直接双击 `start.cmd`，它会自动往后找空端口。

**某个源一直红**：RSS 地址变了或被反爬挡了。看「来源」面板的悬停提示，或者删掉那一条。

**想定时刷新**：服务本身就是每 5 分钟自动刷新的，开着窗口不用管。

**想让 AI 写摘要**：现在是刻意没接。要接的话在 `aggregator.py` 的 `collapse()`
里对每个事件的多条标题调一次模型，结果塞进 `story["aiSummary"]`，
前端加一行带「AI 生成」标注的文字即可。注意那意味着把新闻标题发给第三方 API。
