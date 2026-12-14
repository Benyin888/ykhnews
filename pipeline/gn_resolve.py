# -*- coding: utf-8 -*-
"""把 Google News 跳转链接解析成发布方原始网址。

Google News RSS 的 <link> 是 news.google.com/rss/articles/<id>，点开会经过 Google
中转页；短时间内点很多次，Google 会弹 "We're sorry…" 反自动访问拦截。
所以构建页面时就把真正的发布方 URL 解出来，页面链接直接指向原站。

用到的公开信息：中转页里有 data-n-a-sg / data-n-a-ts，配合 batchexecute 接口
可换取真实 URL（googlenewsdecoder 一类工具的做法）。纯标准库。

解析失败时原样返回 Google 链接（不阻断构建）。
"""

import json
import os
import re
import time
import urllib.parse
import urllib.request

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")

_BATCHEXECUTE = "https://news.google.com/_/DotsSplashUi/data/batchexecute"


def _http(url, data=None, timeout=20):
    headers = {"User-Agent": UA, "Accept": "*/*", "Accept-Language": "en-US,en;q=0.9"}
    if data is not None:
        headers["Content-Type"] = "application/x-www-form-urlencoded;charset=UTF-8"
    req = urllib.request.Request(url, data=data, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", "replace")


def _is_google_news(link):
    return "news.google.com/rss/articles/" in (link or "")


def _resolve_one(link, timeout=20):
    art_id = link.split("/articles/")[1].split("?")[0]
    page = _http(link, timeout=timeout)
    sg = re.search(r'data-n-a-sg="([^"]+)"', page)
    ts = re.search(r'data-n-a-ts="([^"]+)"', page)
    if not (sg and ts):
        return None
    inner = ["Fbv4je", (
        '["garturlreq",[["X","X",["X","X"],null,null,1,1,"US:en",null,1,null,null,null,null,null,0,1],'
        '"X","X",1,[1,1,1],1,1,null,0,0,null,0],"%s",%s,"%s"]'
        % (art_id, ts.group(1), sg.group(1))
    )]
    data = urllib.parse.urlencode({"f.req": json.dumps([[inner]])}).encode("utf-8")
    resp = _http(_BATCHEXECUTE, data=data, timeout=timeout)
    # 响应形如 ")]}'\n\n[["wrb.fr","Fbv4je","[\"garturlres\",\"https://...\",1]",...]]"
    parts = resp.split("\n\n", 1)
    if len(parts) == 2:
        try:
            parsed = json.loads(parts[1])
            inner_json = json.loads(parsed[0][2])
            if inner_json and str(inner_json[0]).lower() == "garturlres":
                url = inner_json[1]
                if url.startswith("http"):
                    return url
        except Exception:  # noqa: BLE001
            pass
    m = re.search(r'garturlres\\",\\"(https?://[^"\\]+)', resp)
    return m.group(1) if m else None


def resolve(link, cache, timeout=20, verbose=False):
    """link 是 Google News 跳转链接则返回原始 URL（带缓存）；否则原样返回。"""
    if not _is_google_news(link):
        return link
    art_id = link.split("/articles/")[1].split("?")[0]
    if art_id in cache:
        return cache[art_id] or link
    try:
        url = _resolve_one(link, timeout=timeout)
    except Exception as e:  # noqa: BLE001
        if verbose:
            print("  [gn] 解析失败 %s: %s" % (art_id[:16], type(e).__name__), flush=True)
        url = None
    if url:
        cache[art_id] = url
        return url
    cache[art_id] = ""  # 记住失败，避免频繁重试（下次运行会复用一个空值）
    return link


def resolve_many(links, cache, workers=8, timeout=20, verbose=False):
    """并发解析一批链接，返回 {原链接: 真实链接}；命中缓存的直接跳过。"""
    from concurrent.futures import ThreadPoolExecutor

    result = {}
    pending = []
    for link in dict.fromkeys(links):
        if not link:
            continue
        if not _is_google_news(link):
            result[link] = link
            continue
        art_id = link.split("/articles/")[1].split("?")[0]
        if art_id in cache:
            result[link] = cache[art_id] or link
        else:
            pending.append(link)

    if pending:
        def work(link):
            return link, resolve(link, cache, timeout=timeout, verbose=verbose)

        with ThreadPoolExecutor(max_workers=workers) as pool:
            for link, url in pool.map(work, pending):
                result[link] = url
    return result


def load_cache(path):
    if path and os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
            if isinstance(data, dict):
                return data
        except Exception:  # noqa: BLE001
            pass
    return {}


def save_cache(path, cache):
    if not path:
        return
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(cache, fh, ensure_ascii=False, separators=(",", ":"))
