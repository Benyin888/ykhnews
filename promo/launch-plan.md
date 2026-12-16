# 投放清单与发布节奏

目标：用最小的动作，把 Sortwater 推到**真的会用它的人**面前，同时不触发各平台的 spam / 自我推广风控。

> 时区都按北京时间写，括号里是美东时间。12 月美东是 EST（UTC-5）、美西是 PST（UTC-8）；夏令时期间美东提前一小时，自己换算。

---

## 一、总节奏（假设 D0 = HN 主发布日）

HN 建议选**周二或周三**（美东工作日上午发帖，发酵最充分）。D0 当晚 = 北京 21:00–23:00。

| 时间 | 做什么 | 备注 |
|---|---|---|
| **D-2 ~ D-1** | 账号自查、截一组图、配好 SEO 收录、确认 UTM 能统计、过一遍合规检查 | 见下面第 2、4、5、6 节 |
| **D0 21:00–23:00** | 发 HN Show HN（链接帖 + 首条自评）；随后发 X 单条 | 发完守着回评论 |
| **D+1 上午** | 回复 HN / X 里的问题，记录反馈 | 24 小时内逐条回 |
| **D+1 晚 20:00–22:00** | V2EX「分享创造」；即刻 | 两个内容不同，别复制粘贴 |
| **D+1 晚 20:00–22:00** | 微博短帖 | 可和即刻同晚，但要换措辞 |
| **D+2 晚（北京 22:00 后）** | Reddit r/InternetIsBeautiful 链接帖 | 美东上午 9–12 点为佳 |
| **D+3 晚 19:00–21:00** | 小红书图文 | 先看图，再决定是否配公众号 |
| **D+3 或 D+4** | 微信公众号长文 | 阅读原文挂 UTM 链接 |
| **D+4 ~ D+5** | Reddit r/SideProject 文字帖（独立日） | 与上一个 Reddit 帖错开，且换角度 |
| **D+5 ~ D+6** | Product Hunt 预约发布（选美西周二至周四中的一天，当天北京 16:01 起） | 按 PH 规则提前建 launch |
| **D+7** | 复盘：各渠道访问、停留、跳出、评论 | 挑反馈最多的一个渠道做第二轮 |

> 节奏可以整体平移，但**别把英文和中文渠道全挤在同一天**：一是容易被识别为批量推广，二是你根本回复不过来。

---

## 二、渠道清单总表

| 渠道 | 形式 | 建议时间（北京） | 账号前提 | 关键规则 | 文案位置 |
|---|---|---|---|---|---|
| Google Search Console | 验证 + 提交 sitemap | 随时，D-1 前 | Google 账号 | 无需发帖 | 本文件第 3 节 |
| Bing Webmaster Tools | 导入 + 提交 sitemap；IndexNow | 随时，D-1 前 | Microsoft 账号 | 无需发帖 | 本文件第 3 节 |
| Hacker News | Show HN 链接帖 + 首评 | 周二/周三 21:00–23:00 | HN 账号 | 标题必须以 `Show HN` 开头；不许求赞、不许找人顶帖 | [copy-en.md](copy-en.md#hacker-news) |
| X / Twitter | 单条 + 图片；晚上跟一条线程 | D0 当晚 | X 账号 | 单条 280 字符内；URL 按 23 字符计 | [copy-en.md](copy-en.md#x--twitter) |
| Reddit | r/InternetIsBeautiful 链接帖；r/SideProject 文字帖 | 北京 22:00–次日 01:00 | 有正常发帖历史的 Reddit 账号 | r/InternetIsBeautiful 执行 90/10 规则；**先读当天 sidebar** | [copy-en.md](copy-en.md#reddit) |
| Product Hunt | 预约 launch + 首评 | 周二至周四 16:01 起 | 可用的个人 maker 账号 | name ≤ 40、tagline ≤ 60、description 约 260 字符；图片 1270×760 可读 | [copy-en.md](copy-en.md#product-hunt) |
| V2EX | 「分享创造」节点帖 | D+1 晚 20:00–22:00 | 账号；新号在分享创造可能受注册时长限制 | 开发者口吻、不标题党、不求 star | [copy-zh.md](copy-zh.md#v2ex分享创造) |
| 即刻 | 短动态 + 图 | D+1 中午或晚 21:00 | 即刻账号 | 真人分享语气，别像广告 | [copy-zh.md](copy-zh.md#即刻) |
| 微博 | 短帖 + 话题 + 图 | D+1 晚 20:00–22:00 | 微博账号 | 外链可放，但别配"互赞/转发抽奖"套路 | [copy-zh.md](copy-zh.md#微博) |
| 小红书 | 图文笔记 | D+2 晚 19:00–21:00 | 小红书账号 | 外链管控严；正文放站名，网址放主页/置顶评论 | [copy-zh.md](copy-zh.md#小红书) |
| 微信公众号 | 长文 + 阅读原文链接 | D+3 晚 | 公众号 | 正文不能直接跳外链，用「阅读原文」 | [copy-zh.md](copy-zh.md#微信公众号) |

---

## 三、搜索引擎收录（先做，不需要社交账号）

站上**已经有**：`https://sortwater.com/robots.txt`（带 Sitemap 声明）、`https://sortwater.com/sitemap.xml`、`https://sortwater.com/feed.xml`、各页 canonical / OG / Twitter Card / JSON-LD。所以这一步不需要改代码，只需要去各站长平台报到。

### 1) Google Search Console（最重要）

1. 打开 <https://search.google.com/search-console>，添加资源 → 选 **域名** `sortwater.com`。
2. 按提示到 Cloudflare DNS 加一条 TXT 验证记录（根域名验证最省事）；或改用「网址前缀」`https://sortwater.com/` 验证。
3. 验证后在「Sitemaps」提交 `sitemap.xml`。
4. 用「网址检查」分别检查 `/`、`/tech.html`、`/bio.html`、`/markets.html`、`/trending.html`，对没收录的请求编入索引。
5. 新站通常要几天到几周才会有稳定收录；不要反复提交同一 URL。

### 2) Bing Webmaster Tools

1. 打开 <https://www.bing.com/webmasters>，登录后选择「从 Google Search Console 导入」最省事，或手动验证并提交 `sitemap.xml`。
2. 在「URL Submission」里提交首页和几个栏目页（有配额限制，别批量刷）。
3. 可以顺手开启 **IndexNow**（见下）。Bing 收录通常比 Google 快。

### 3) IndexNow（可选，代码改动很小）

IndexNow 会被 Bing、Yandex、Seznam 等共享使用，**不包含 Google**。

1. 生成一个随机 key（UUID 即可），例如 `a1b2c3...`。
2. 在站点根目录放 `https://sortwater.com/<key>.txt`，文件内容就是这串 key；落地方式：把 `<key>.txt` 放进 `static/`，然后推仓库、等下一轮 `sections-sync` 部署，或在 GitHub Actions 手动运行 `deploy-worker.yml`。
3. 提交 URL（无需登录）：

```bash
curl -s "https://api.indexnow.org/indexnow" \
  -H "Content-Type: application/json" \
  -d '{
    "host": "sortwater.com",
    "key": "<你的 key>",
    "keyLocation": "https://sortwater.com/<key>.txt",
    "urlList": [
      "https://sortwater.com/",
      "https://sortwater.com/tech.html",
      "https://sortwater.com/bio.html",
      "https://sortwater.com/markets.html",
      "https://sortwater.com/trending.html"
    ]
  }'
```

> 需要我直接把这步做了的话，说一声：我可以生成 key 文件、提交并验证（部署走仓库）。

### 4) 其他可选项

- **百度搜索资源平台**（<https://ziyuan.baidu.com>）：如果主要受众在国内，可以提交；英文站优先级低，先把上面两步做完。
- **RSS 目录**：`https://sortwater.com/feed.xml` 可以丢进 Feedly / RSS 聚合站，属于分发，不是 SEO。
- Google 的 sitemap ping 接口已经下线，**不用**再试 `/ping?sitemap=`，用 Search Console 提交即可。

---

## 四、UTM 链接表（复制即用）

站点已装 GTM（容器 `GTM-N48QZXDL`）。**发之前确认 GTM 里真的配了 GA4 或有能把 URL 参数记下来的工具**，否则这些 UTM 只是白带。不确定的话先补一个 GA4 标签。

| 渠道 | 链接 |
|---|---|
| HN | `https://sortwater.com/?utm_source=hackernews&utm_medium=community&utm_campaign=launch` |
| X | `https://sortwater.com/?utm_source=x&utm_medium=social&utm_campaign=launch` |
| Reddit（InternetIsBeautiful） | `https://sortwater.com/?utm_source=reddit&utm_medium=community&utm_campaign=launch&utm_content=internetisbeautiful` |
| Reddit（SideProject） | `https://sortwater.com/?utm_source=reddit&utm_medium=community&utm_campaign=launch&utm_content=sideproject` |
| Product Hunt | `https://sortwater.com/?utm_source=producthunt&utm_medium=launch&utm_campaign=launch` |
| V2EX | `https://sortwater.com/?utm_source=v2ex&utm_medium=forum&utm_campaign=launch` |
| 即刻 | `https://sortwater.com/?utm_source=jike&utm_medium=social&utm_campaign=launch` |
| 小红书 | `https://sortwater.com/?utm_source=xiaohongshu&utm_medium=social&utm_campaign=launch` |
| 微博 | `https://sortwater.com/?utm_source=weibo&utm_medium=social&utm_campaign=launch` |
| 公众号 | `https://sortwater.com/?utm_source=wechat&utm_medium=article&utm_campaign=launch` |

说明：

- HN 对带跟踪参数的链接通常不敏感，但如果你想保持链接干净，HN 用裸链接 `<https://sortwater.com>` 也可以，只是少一路数据。
- 小红书正文不要出现长链接，UTM 链接放主页/评论也不一定变得可点，**这条渠道以品牌搜索为主**。
- 站点内部跳转（栏目标签）不会丢 UTM 之外的来源归因，按平台看「首次访问」即可。

---

## 五、看什么数据、怎么复盘

发布后 7 天看这几个数（GA4 / GTM 或 Cloudflare 控制台）：

1. **各渠道访问量**：UTM 来源分布。
2. **留存/深度**：平均参与时长、事件卡片点击、跳出率——聚合站最怕「看一眼就走」。
3. **站外点击**：点标题跳原站的比例（能配 GTM 出站点击事件最好）。
4. **回访**：一周内二次访问比例。
5. **评论里的原话**：比数字值钱。把「聚类不准」「页面太满」「移动端慢」「缺 AP/路透」这类反馈各自记下来，按出现频率修。

不建议看的：只看 PV 总数。推广帖带来的围观流量如果不能形成回访，说明产品定位或落地页需要改，不是文案问题。

---

## 六、避坑与合规

### 平台规则（别踩）

- **HN**：`Show HN` 必须是能上手玩的东西（本站符合）；标题以 `Show HN` 开头；**不要请朋友 upvote 或评论**（HN 明文禁止）；不要重复提交同一 URL；发完自己在帖子里答疑。
- **Reddit**：先读目标 subreddit 当天的规则和置顶。r/InternetIsBeautiful 明确执行 **90/10 规则**——你近期参与的内容里至少 90% 不能是推广自己的东西；纯推广号会被 ban。普通 Reddit 垃圾内容政策也禁止「为曝光大量重复发帖」。一个站先发一个合适的 subreddit，隔几天再换另一个，且换文案角度。
- **Product Hunt**：不许用激励换 upvote；不要请朋友集中点赞；launch 当天用 maker 评论介绍背景、回答提问。
- **V2EX**：发「分享创造」而不是把广告塞进无关节点；有用户反馈新注册账号发分享创造有 30 天限制，先确认自己账号能不能发，别为了发帖临时注册账号。
- **小红书 / 微博**：不要用抽奖、互赞、诱导评论的方式推外链；小红书外链检测严，正文放「Sortwater」站名，链接放个人主页或置顶评论，并接受这条渠道无法直接统计转化。
- **公众号**：原文只在「阅读原文」里放外链，正文提到站名即可。

### 内容红线

- 不写「实时」（实际约 10 分钟一刷且可能延迟）、不写「最全」、不写「客观中立」。
- 不假装普通用户（「我发现一个网站……」）——**明确说自己是作者**，反而更安全。
- 不承诺「永久免费」。
- 不把「35 家」写成「全网媒体」；AP / Reuters / USA Today 不在源里，被问到就照实说。
- 不刷数据、不买评论、不建小号互推。

### 版权与来源（推大流量前建议过一遍）

项目 README 里写得很清楚，这里再提醒一次：

1. **逐个确认来源的 RSS 使用条款**——NPR 等站点的 RSS 写有 "for personal use only" 之类的限制；公开聚合再用作宣传，最好问自己一句：这真的符合对方的条款吗？
2. **缩略图是直连原站 CDN 的**。流量变大时等于在消耗别人的带宽；对版权和稳定性都不是好事。更稳的做法是去掉缩略图，或只保留少量缩略图并改为自己转存（转存也要看授权）。
3. 站内**不要**出现正文、摘要搬运——当前设计是对的，保持住。
4. 页面上已有来源标注、跳转原站、算法说明和局限声明，这些不用改；如果在 Reddit / HN 发帖，帖子正文里也把「不搬正文」讲清楚，能减少误伤。
5. 如果未来考虑挂广告或收费，这属于商业使用，授权问题要重新评估；在此之前，宣传口径不要暗示这是商业产品。

---

## 七、发布前勾选表（逐项打勾）

- [ ] 确认主要平台账号状态：HN、Reddit、PH、V2EX、即刻、小红书、微博、公众号
- [ ] 截图 6 张（桌面事件视图、全部标题、Tech/Bio、Markets、Trending、手机首页）
- [ ] `og-image.png` 正常显示（发 X / Reddit / PH 时用）
- [ ] 用手机 + 国内网络各打开一次 `sortwater.com`，确认速度和版式
- [ ] 提交 Google Search Console 与 Bing Webmaster Tools 的 sitemap
- [ ] 检查 GTM/GA4 能区分 UTM 来源
- [ ] 把 [copy-en.md](copy-en.md)、[copy-zh.md](copy-zh.md) 复制到发帖草稿，逐个核对平台字数/格式
- [ ] 确认没有「求赞 / 求转发 / 帮我顶一下」这类句子
- [ ] 合规检查一遍：RSS 条款、缩略图直连、不搬正文
- [ ] 定好 D0 与各渠道时间，写进日历；发完当天守着回评论
