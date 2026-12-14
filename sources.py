# -*- coding: utf-8 -*-
"""
新闻源清单。

lean 字段是「大致编辑倾向」，不是任何机构的正式评级，也不是精确测量结果 ——
它只是为了让用户一眼看出这篇报道来自哪种传统，页面底部会明确标注这一点。
可选值: left / lean-left / center / lean-right / right

feed 是 RSS/Atom 地址；home 是媒体主页（前端在「来源」面板里用）。
"""

SOURCES = [
    # ---- 主流大报 / 通讯社型 ----
    dict(id="nyt",          name="The New York Times", short="NYT",       lean="lean-left",
         feed="https://rss.nytimes.com/services/xml/rss/nyt/HomePage.xml",
         home="https://www.nytimes.com", topic="general"),
    dict(id="wapo",         name="The Washington Post", short="WaPo",     lean="lean-left",
         feed="https://feeds.washingtonpost.com/rss/politics",
         home="https://www.washingtonpost.com", topic="politics"),
    dict(id="wsj",          name="The Wall Street Journal", short="WSJ",  lean="lean-right",
         feed="https://feeds.a.dj.com/rss/RSSWorldNews.xml",
         home="https://www.wsj.com", topic="general"),
    dict(id="latimes",      name="Los Angeles Times", short="LA Times",   lean="lean-left",
         feed="https://www.latimes.com/local/rss2.0.xml",
         home="https://www.latimes.com", topic="general"),
    dict(id="usatoday",     name="USA Today", short="USA Today",          lean="center",
         feed="https://rssfeeds.usatoday.com/usatoday-NewsTopStories",
         home="https://www.usatoday.com", topic="general", enabled=False),

    # ---- 电视网 ----
    dict(id="cnn",          name="CNN", short="CNN",                      lean="lean-left",
         feed="http://rss.cnn.com/rss/cnn_topstories.rss",
         home="https://www.cnn.com", topic="general"),
    dict(id="fox",          name="Fox News", short="Fox",                 lean="right",
         feed="https://moxie.foxnews.com/google-publisher/latest.xml",
         home="https://www.foxnews.com", topic="general"),
    dict(id="nbc",          name="NBC News", short="NBC",                 lean="center",
         feed="https://feeds.nbcnews.com/nbcnews/public/news",
         home="https://www.nbcnews.com", topic="general"),
    dict(id="abc",          name="ABC News", short="ABC",                 lean="center",
         feed="https://abcnews.go.com/abcnews/topstories",
         home="https://abcnews.go.com", topic="general"),
    dict(id="cbs",          name="CBS News", short="CBS",                 lean="center",
         feed="https://www.cbsnews.com/latest/rss/main",
         home="https://www.cbsnews.com", topic="general"),

    # ---- 公共广播 ----
    dict(id="npr",          name="NPR", short="NPR",                      lean="lean-left",
         feed="https://feeds.npr.org/1001/rss.xml",
         home="https://www.npr.org", topic="general"),
    dict(id="npr-politics", name="NPR Politics", short="NPR",             lean="lean-left",
         feed="https://feeds.npr.org/1014/rss.xml",
         home="https://www.npr.org/sections/politics/", topic="politics"),
    dict(id="npr-world",    name="NPR World", short="NPR",                lean="lean-left",
         feed="https://feeds.npr.org/1004/rss.xml",
         home="https://www.npr.org/sections/world/", topic="world"),

    # ---- 政论 / 国会山 ----
    dict(id="politico",     name="Politico", short="Politico",            lean="center",
         feed="https://rss.politico.com/politics-news.xml",
         home="https://www.politico.com", topic="politics"),
    dict(id="thehill",      name="The Hill", short="The Hill",            lean="center",
         feed="https://thehill.com/news/feed/",
         home="https://thehill.com", topic="politics"),
    dict(id="axios",        name="Axios", short="Axios",                  lean="center",
         feed="https://api.axios.com/feed/",
         home="https://www.axios.com", topic="general"),

    # ---- 纽约小报 / 周刊 ----
    dict(id="nypost",       name="New York Post", short="NY Post",        lean="lean-right",
         feed="https://nypost.com/feed/",
         home="https://nypost.com", topic="general"),
    dict(id="newsweek",     name="Newsweek", short="Newsweek",            lean="center",
         feed="https://www.newsweek.com/rss",
         home="https://www.newsweek.com", topic="general"),
    dict(id="time",         name="TIME", short="TIME",                    lean="center",
         feed="https://time.com/feed/",
         home="https://time.com", topic="general"),

    # ---- 国际媒体里的美国报道 ----
    dict(id="guardian-us",  name="The Guardian (US)", short="Guardian",   lean="lean-left",
         feed="https://www.theguardian.com/us-news/rss",
         home="https://www.theguardian.com/us-news", topic="general"),
    dict(id="bbc-world",    name="BBC News", short="BBC",                 lean="center",
         feed="https://feeds.bbci.co.uk/news/world/rss.xml",
         home="https://www.bbc.com/news", topic="world"),
    dict(id="aljazeera",    name="Al Jazeera", short="Al Jazeera",        lean="center",
         feed="https://www.aljazeera.com/xml/rss/all.xml",
         home="https://www.aljazeera.com", topic="world"),

    # ---- 偏左 ----
    dict(id="motherjones",  name="Mother Jones", short="Mother Jones",    lean="left",
         feed="https://www.motherjones.com/feed/",
         home="https://www.motherjones.com", topic="general"),
    dict(id="salon",        name="Salon", short="Salon",                  lean="left",
         feed="https://www.salon.com/feed/",
         home="https://www.salon.com", topic="general"),
    dict(id="slate",        name="Slate", short="Slate",                  lean="left",
         feed="https://slate.com/feeds/all.rss",
         home="https://slate.com", topic="culture"),
    dict(id="atlantic",     name="The Atlantic", short="Atlantic",        lean="lean-left",
         feed="https://www.theatlantic.com/feed/all/",
         home="https://www.theatlantic.com", topic="general"),
    dict(id="vox",          name="Vox", short="Vox",                      lean="lean-left",
         feed="https://www.vox.com/rss/index.xml",
         home="https://www.vox.com", topic="general"),
    dict(id="intercept",    name="The Intercept", short="Intercept",      lean="left",
         feed="https://theintercept.com/feed/?lang=en",
         home="https://theintercept.com", topic="politics"),
    dict(id="propublica",   name="ProPublica", short="ProPublica",        lean="lean-left",
         feed="https://www.propublica.org/feeds/propublica/main",
         home="https://www.propublica.org", topic="politics"),

    # ---- 偏右 ----
    dict(id="nationalreview", name="National Review", short="NR",         lean="right",
         feed="https://www.nationalreview.com/feed/",
         home="https://www.nationalreview.com", topic="politics"),
    dict(id="blaze",        name="Blaze Media", short="Blaze",            lean="right",
         feed="https://www.theblaze.com/feeds/feed.rss",
         home="https://www.theblaze.com", topic="general"),
    dict(id="dailycaller",  name="The Daily Caller", short="Daily Caller", lean="right",
         feed="https://dailycaller.com/feed/",
         home="https://dailycaller.com", topic="politics"),
    dict(id="federalist",   name="The Federalist", short="Federalist",    lean="right",
         feed="https://thefederalist.com/feed/",
         home="https://thefederalist.com", topic="politics"),
    dict(id="reason",       name="Reason", short="Reason",                lean="lean-right",
         feed="https://reason.com/feed/",
         home="https://reason.com", topic="general"),

    # ---- 科技 ----
    dict(id="verge",        name="The Verge", short="The Verge",          lean="center",
         feed="https://www.theverge.com/rss/index.xml",
         home="https://www.theverge.com", topic="tech"),
    dict(id="wired",        name="WIRED", short="WIRED",                  lean="center",
         feed="https://www.wired.com/feed/rss",
         home="https://www.wired.com", topic="tech"),
]

# AP / 路透 / USA Today 目前没有可用公开 RSS（403 / 404 / 402 付费墙），
# 保留占位说明，方便以后换成付费 API 或自行写抓取。
UNAVAILABLE = [
    dict(id="ap", name="Associated Press", reason="已停止公开 RSS（403）"),
    dict(id="reuters", name="Reuters", reason="已停止公开 RSS（404）"),
    dict(id="usatoday", name="USA Today", reason="RSS 返回 402 付费墙"),
]

# 只保留启用中的源
SOURCES = [s for s in SOURCES if s.get("enabled", True)]
