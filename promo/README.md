# Sortwater 宣传物料包

给 **https://sortwater.com** 做第一波外推用。所有文案都按一个原则写：**说清楚它是什么、不是什么，不吹、不刷、不装**。开发者社区对坦率的产品介绍反馈最好，夸大反而容易被追着打。

## 文件导航

| 文件 | 内容 |
|---|---|
| [launch-plan.md](launch-plan.md) | 投放清单、发布节奏、各平台规则、SEO 收录步骤、UTM 表、避坑清单 |
| [copy-en.md](copy-en.md) | X / Reddit / Hacker News / Product Hunt 英文文案 + 评论区回复模板 |
| [copy-zh.md](copy-zh.md) | V2EX / 即刻 / 小红书 / 微博 / 公众号 中文文案 + 回复模板 |

## 统一说法（所有渠道保持一致）

**英文一句话**

> Sortwater — News, Sorted. Headlines from 35 outlets, grouped by story instead of by outlet. Every link goes to the publisher.

**中文一句话**

> Sortwater 把 35 家媒体的头条按「同一件事」聚在一起，一眼看各家怎么报道同一件事，点标题直达原站。

**30 秒介绍（中文）**

> Sortwater 是一个不用登录的新闻聚合站。它抓取 35 家媒体的 RSS，把报道同一事件的标题放进同一张卡片并排展示，你能直接看到不同媒体对同一个新闻事件各自怎么起标题。点击标题会跳到原始媒体网站，站点本身不转载正文、不做摘要。除了新闻，还有 Tech、Bio、Markets、Trending 四个栏目。事件聚类用的是本地词重合算法，不是大模型，所以偶尔会分错，页面上也如实写了。

**30 秒介绍（英文）**

> Sortwater is a free, no-login news site that pulls headlines from 35 outlets and groups them by story. Each event card shows how different outlets headline the same story, side by side. Every headline links to the original publisher — no article text is copied or summarized. It also has Tech, Bio, Markets and Trending tabs. Grouping uses a small word-overlap algorithm, not an LLM, so it is sometimes wrong and the site says so.

**推荐用词 / 避免用词**

| 推荐 | 避免 |
|---|---|
| 约每 10 分钟更新、每小时更新 | 实时、秒级 |
| 35 家在线媒体 | 全网、所有媒体、最全 |
| 按标题词重合度聚类 | AI 智能聚类、大模型总结 |
| 站内只放标题和链接 | 全文、摘要、搬运 |
| 倾向标签是粗略分组 | 客观评级、中立认证 |
| 免费、免登录 | 永久免费（不做承诺） |

## 事实清单（写文案时只引用这些）

- **媒体**：35 家在线英文媒体——NYT、WaPo、WSJ、LA Times、CNN、Fox News、NBC、ABC、CBS、NPR、Politico、The Hill、Axios、NY Post、Newsweek、TIME、Guardian US、BBC、Al Jazeera、Mother Jones、Salon、Slate、The Atlantic、Vox、The Intercept、ProPublica、National Review、Blaze、Daily Caller、The Federalist、Reason、The Verge、WIRED 等。
- **栏目**：News / Tech / Bio / Markets / Trending 共 5 个。
- **更新节奏**：News、Markets、Trending 约每 10 分钟一次（GitHub Actions 调度，可能晚几分钟）；Tech、Bio 每小时一次。
- **事件聚类**：纯本地算法——标题分词 → 概念归一 → 去停用词 → Dice 相似度，**至少共享 2 个证据词**才算同一事件。不调用大模型，不需要 API key。
- **版权边界**：只保存标题、媒体名、时间、原文链接、RSS 自带缩略图；不抓正文、不做摘要；点击跳原站。
- **其他功能**：深浅色、标题搜索（`/` 聚焦）、按话题 / 媒体 / 倾向筛选、`事件` 与 `全部标题` 两种视图、移动端适配。
- **技术栈**：Python 标准库抓取与聚类 + GitHub Actions 定时任务 + Cloudflare Workers + KV；代码仓库公开：<https://github.com/Benyin888/ykhnews>。
- **RSS 订阅**：站点自带 feed：<https://sortwater.com/feed.xml>。
- **已知局限**：聚类是启发式的，短标题、反讽标题、同一事件的不同阶段可能分错或拆开；**AP、Reuters、USA Today 没有可用公开 RSS，不在其中**；左/中/右倾向标签只是粗略分组，不是任何机构的评级。
- **数据参考**（来自项目 README）：35 个源、约 550 条标题、约 420 个事件，其中 40–50 个是多源事件——可作为"多源聚合"的直观说明，但不同时间数字会变，公开文案里不要当固定指标。

## 现有可复用素材

- 分享图 / OG 图：`static/og-image.png`（1200×630，浅米色底，站点名 + NEWS, SORTED + 五个栏目）
- 站点：<https://sortwater.com>
- RSS：<https://sortwater.com/feed.xml>
- 代码：<https://github.com/Benyin888/ykhnews>

**建议补拍一组截图**（发帖前做，手机 + 桌面都要）：

1. 首页「事件」视图，找一张有多家媒体的卡片（3 家以上最好）
2. 「全部标题」/话题筛选展开的状态
3. Tech 或 Bio 页面
4. Markets 页顶部行情条
5. Trending 页（微博热搜 + 英文热榜）
6. 手机竖屏首页一张

> 截图里不要露出你的浏览器书签、插件或 GTM 调试面板。

## 开始前提醒

- 每个平台**都要先确认自己账号能发**：注册时长、节点限制、subreddit 的自我推广规则都不一样（详见 [launch-plan.md](launch-plan.md)）。
- **不要**买赞、刷评论、找朋友去 HN / Reddit 顶帖，平台会反噬；**不要**同一天把同一段文字复制到多个社区。
- 这个站是公开的新闻聚合站。推 Reddit / HN 之前，建议顺手做一次合规检查：核对主要来源的 RSS 条款、明确缩略图是直连原站 CDN 的。项目 README 里「公开部署前，这四件事别省」就是清单，别因为要做宣传就跳过。
