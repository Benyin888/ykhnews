# Sortwater — English copy

Use these as drafts. Every claim here matches the facts in [README.md](README.md): 35 outlets, ~10-minute refresh, no LLM grouping, no article text, links go to publishers. Keep it that way.

---

## Hacker News

**Submission type:** link post → `https://sortwater.com` (or the HN UTM link from [launch-plan.md](launch-plan.md#四utm-链接表复制即用); plain link is fine too).
**Posting time:** Tuesday–Thursday, 8–10am ET (Beijing 21:00–23:00 in December).

### Title (must start with `Show HN`, keep ≤ 80 characters)

Pick one:

1. `Show HN: Sortwater – News grouped by story across 35 outlets`
2. `Show HN: Sortwater – I built a news site that groups headlines by story`
3. `Show HN: Sortwater – U.S. headlines grouped by event, no LLM`

### First comment (post right after submitting, replying to your own link)

```text
Hi HN — I built Sortwater (https://sortwater.com), a news site that groups headlines by story instead of by outlet.

It pulls RSS from 35 English-language outlets and clusters headlines about the same event into one card, so you can see how different outlets frame the same story. Clicking a headline goes to the publisher; no article text is copied, summarized, or generated.

How the grouping works: tokenize the titles, normalize common news synonyms (killed/dies/dead, gunman/shooter/shooting), drop stopwords and high-frequency political words, then score pairs with Dice similarity over the remaining terms. Two headlines join the same event only if they share at least two "evidence" terms; I cluster greedily from newest to oldest. No LLM, no external API.

It is wrong sometimes: short headlines, ironic ones, and different stages of the same event get merged or split. The site says so at the bottom of every page.

Other tabs: Tech, Bio, Markets and Trending (Weibo/Baidu/Google Trends/Hacker News hot lists). News/Markets/Trending rebuild roughly every 10 minutes on GitHub Actions; the site is a Cloudflare Worker reading KV, and the scraper is Python stdlib only.

Known gap: AP, Reuters and USA Today don't provide usable public RSS, so they aren't in the source list.

Code: https://github.com/Benyin888/ykhnews
I'd especially value feedback on the clustering rule and on what would make the event view more useful.
```

### HN comment replies

**"How is this different from Techmeme / Ground News?"**

> They're the obvious comparisons. Sortwater is a small free side project: no login, no paywall, and every outlet's headline is shown on the card with an outbound link to the publisher. I'm not claiming it's better — just a different take. The thing I'd like to get right is the grouping, so criticism there is useful.

**"Where are AP / Reuters / USA Today?"**

> Their public RSS feeds are discontinued (USA Today returns 402), so I don't have a clean way to include them without writing fragile scrapers or buying a licensed feed. Not a bug I can fix cheaply; I'd rather leave them out than half-break them.

**"Why no LLM summaries?"**

> The core value is seeing the same event through several outlets' headlines side by side. Summaries would add a layer I can't verify and would mean sending headlines to a third party. The title-based grouping is intentionally simple and debuggable; it's wrong sometimes and the page says so.

**"Do you respect RSS terms / how is this legal?"**

> I only store titles, outlet names, timestamps, outbound links and the thumbnail URL from the RSS item. No article text is fetched or cached. That said, RSS terms vary by outlet, so if this ever becomes more than a side project I'd need to revisit the source list and the hotlinked thumbnails. Good flag.

**"What's the stack?"**

> Python stdlib scraper/clustering on GitHub Actions, results in Cloudflare KV, pages served by a Worker. The 10-minute cadence is a cron workflow; no servers to maintain. Code is public in the repo linked above.

---

## X / Twitter

**Recommended:** single post + the OG image / one good screenshot, then quote-post the thread later if it gets traction.

### Single post (≤ 280 characters)

```text
Most news sites sort by outlet. Sortwater sorts by story: headlines from 35 outlets on the same event, side by side, with every link back to the publisher.

Tech, Bio, Markets & Trending too. No login, no LLM, free.
https://sortwater.com
```

### Alternative single post (shorter, more maker-voice)

```text
I built Sortwater: 35 outlets, one story per card, every click back to the publisher. No login. No LLM. Headlines, sorted.

https://sortwater.com
```

### Thread version

**1/**
```text
I built Sortwater — a news site that groups headlines by story instead of by outlet. You see how 35 outlets frame the same event, side by side, and every headline links to the publisher. No login. Free.

https://sortwater.com
```

**2/**
```text
The default Events view puts every outlet's headline for a story on one card, with a rough left/center/right lean bar. Useful for seeing what gets emphasized — not for deciding what's true.
```

**3/**
```text
Grouping is a small word-overlap algorithm (Dice similarity on titles, at least two evidence words). No LLM, no API. It gets things wrong — short or ironic headlines, different stages of a story — and the site says so on every page.
```

**4/**
```text
Five tabs: News, Tech, Bio, Markets and Trending (Weibo, Baidu, Google Trends, Hacker News). News/Markets/Trending refresh roughly every 10 minutes; Tech/Bio hourly. Dark mode, search, filters for topic, source and lean.
```

**5/**
```text
Stack: Python stdlib scraper or GitHub Actions to Cloudflare Workers + KV. Code: https://github.com/Benyin888/ykhnews

Feedback on the grouping — or what you'd add next — very welcome.
```

### Profile / bio suggestion

```text
News, sorted. Headlines from 35 outlets grouped by story. Built by @yourhandle.
```

### Image alt text

```text
Sortwater logo and the tagline "News, Sorted" on a cream background, with the words News, Videos, Tech, Markets, Trending, Bio and Directory along the bottom.
```

### Do / don't

- Do: attach the screenshot with the event card — it explains the product faster than the text.
- Do: keep an eye on replies and quote-tweets for a couple of hours; correct mistakes quickly.
- Don't: tag news outlets asking for a share, or post the same link from several accounts.

---

## Reddit

**Before anything:** open each subreddit's sidebar/extension rules on the day you post. Rules change and enforcement is subreddit-specific. Do not copy-paste the same text into several subreddits on the same day.

### r/InternetIsBeautiful

- **Format:** link post. **Title limit:** 300 chars — ours is well under.
- **Rule that matters:** the sub follows the 90/10 rule for self-promotion — most of your recent Reddit activity must be unrelated to your own site. A fresh account that has only posted its own link will be removed or banned. Read the sidebar before posting.

**Title**

```text
Sortwater – headlines from 35 outlets grouped by story, so you can see how each outlet covers the same event
```

**Body:** leave empty (link post). Add a top comment after posting:

```text
Maker here. Each card groups headlines about the same event across outlets; clicking any headline goes to the original article. No article text is copied. Happy to answer questions about how the grouping works.
```

### r/SideProject

- **Format:** text post with the link inside.
- **Tone:** personal, honest, ask for specific feedback.

**Title**

```text
I built Sortwater: headlines from 35 outlets grouped by event, no LLM, no login
```

**Body**

```text
Hi r/SideProject — I've been building Sortwater (https://sortwater.com) on and off, and it's finally at a point where I'd love feedback.

What it does: pulls RSS from 35 outlets and clusters headlines about the same event into one card. You can see how NYT, Fox, BBC, Al Jazeera and others headline the same story side by side; clicking any headline goes to the original article.

What's different / what isn't:
- Grouping is a simple word-overlap algorithm (Dice similarity, at least two shared evidence terms). No LLM, no external API.
- Every page says clustering can be wrong — it is.
- It doesn't copy article text or generate summaries. Titles, outlet, time and link only.
- Other tabs: Tech, Bio, Markets and Trending (Chinese + English hot lists).
- Free, no login.

Stack: Python (stdlib only) for scraping/clustering, GitHub Actions for the schedule, Cloudflare Workers + KV for serving. Repo: https://github.com/Benyin888/ykhnews

Known gaps: AP, Reuters and USA Today have no usable public RSS, so they're missing; the lean labels are rough groupings, not ratings.

Would love feedback on the event view, whether the grouping is useful or annoying, and what would make you come back. Happy to answer anything.
```

### Other subreddits (only after reading their rules)

- **r/webdev** — Showoff Saturday-style threads, if they still run and if your post matches that week's format. Rules vary; don't force it.
- **r/media_criticism** — good thematic fit for comparing headlines, but many subs treat links to one's own site as self-promotion. Check first.
- **Avoid r/news, r/politics, r/worldnews** for self-promotion. The post will be removed and it can hurt future posting.

### Reddit comment replies

**"Is this AI?"**

> No LLM in the loop. Headlines are tokenized, common news synonyms are normalized, and pairs are scored with Dice similarity; two headlines need at least two shared evidence words to be grouped. That's why it's occasionally wrong and why the site says so.

**"How is this better than my RSS reader / Ground News?"**

> Fair question — an RSS reader can do this manually and Ground News does it commercially. Sortwater's angle is zero setup: no login, no feed list to maintain, multi-outlet event cards by default, and every link goes to the publisher. If you already have a reader you like, you probably don't need it; feedback from people who do use readers is still useful.

**"Where do the images come from?"**

> The thumbnail URL that comes with the RSS item, loaded directly from the publisher's CDN. The site doesn't host article images. It's one of the things I'd reconsider if traffic grew — hotlinking isn't great for publishers.

**"Why should I trust the left/center/right labels?"**

> You shouldn't treat them as ratings. They're rough groupings to help scan a card, and the site says that. They're not from any rating organization.

---

## Product Hunt

**Format checks:** name ≤ 40 chars, tagline ≤ 60, description around 260 chars max. Gallery images at 1270×760 render best. Launch on a Tuesday–Thursday (PH day starts 12:01am PT).

**Name:** `Sortwater`

### Tagline (≤ 60 chars, pick one)

```text
News from 35 outlets, grouped by story — not by outlet
```

Alternatives:

```text
See how 35 outlets cover the same story
```

```text
Headlines, sorted by event instead of by outlet
```

### Description (≤ 260 chars)

```text
Sortwater groups headlines from 35 outlets by story, so you can compare how each outlet covers the same event. Every headline links to the publisher. Also: Tech, Bio, Markets, Trending. No login, no LLM summaries. Free.
```

### Topics

`News` · `Web App` · `Tech` · `Productivity` (pick the ones the form offers; News + Web App are the core).

### Maker's first comment

```text
Hi Product Hunt — I'm [name], the maker of Sortwater.

I built it because I kept opening the same story on five different sites just to see how it was being headlined. Sortwater puts those headlines on one card, with a link back to each publisher.

A few details:
- 35 outlets, RSS only. No article text is copied or summarized.
- Event grouping is a small word-overlap algorithm — no LLM. It gets things wrong sometimes, and the site says so.
- Updates run roughly every 10 minutes on GitHub Actions; the site is served by a Cloudflare Worker + KV.
- Free, no login. Sections: News, Tech, Bio, Markets, Trending.

I'd love feedback on the event cards and on which section to improve next. Thanks for taking a look!
```

### Gallery plan (1270×760, 5 images)

1. **Event card** with 4–5 outlet headlines on one story — caption: "One event, every outlet's headline, side by side."
2. **All headlines + filters** — caption: "Switch to a flat list; filter by topic, outlet or lean."
3. **Four tabs collage** (Tech / Bio / Markets / Trending) — caption: "Tech, biotech, markets and hot lists too."
4. **Mobile view** — caption: "No app, no login — works in the browser."
5. **How it works** — caption: "Grouped by a simple word-overlap algorithm. No LLM; wrong sometimes; the site says so."

### Launch day

- Schedule the launch in advance; link must be live.
- Don't ask for upvotes or run a vote swap; reply to every comment during the day.
- Share the PH page on X/LinkedIn after it's live; put the PH badge on the site after launch.
- Expect "how is this different from Google News / Ground News / Techmeme?" — answer with the facts, not defensiveness.

### Product Hunt FAQ replies

**"How is this different from Google News?"**

> Google News hides the outlets inside a story and ranks by its own logic. Sortwater shows each outlet's headline on the card, states that grouping is a simple word-overlap rule, and sends every click to the publisher. It's a small independent project, not a news algorithm.

**"Business model?"**

> None right now. It runs on free tiers (GitHub Actions + Cloudflare Workers/KV) and I'm not selling anything. If it grew, I'd need to revisit licensing and thumbnails first.

**"Can I suggest a source?"**

> Yes — the source list is in the public repo (sources.py). The main thing I check is whether the outlet offers a usable public RSS feed.
