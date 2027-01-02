"""Collect news into site/data/news.json. Run: python collector/collect.py"""
import calendar
import hashlib
import html
import json
import math
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

import feedparser

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "site" / "data"
OUT = DATA / "news.json"
MAX_PREVIEWS = 80  # article pages opened per run to find a missing picture
USER_AGENT = "my-hub/1.0 (personal RSS reader)"
MAX_BYTES = 8_000_000
STOP = set(
    "a an and are as at be been but by for from has have he her here his how i in into is it its "
    "just like more most new not now of on or our out over says say she so than that the their them "
    "they this to up was we what when where which who why will with you your after about all best "
    "first get gets one years later times ranked remains greatest line favorite officially could can season episode trailer review news report 2026 2027 "
    "la le les un une des du de et en est au aux sur pour par dans avec qui que ce ses son plus".split()
)


google_news = threading.Lock()


def fetch(url, timeout=25):
    if url.startswith("https://news.google.com/"):  # it refuses quick bursts, so take turns
        with google_news:
            time.sleep(2)
            return download(url, timeout)
    return download(url, timeout)


def download(url, timeout):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as res:
        body = res.read(MAX_BYTES + 1)
    if len(body) > MAX_BYTES:
        raise ValueError("response too large")
    return body


def clean(text, limit=240):
    text = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", text or "")
    text = html.unescape(re.sub(r"<[^>]+>", " ", text))
    text = re.sub(r"\s+", " ", text).strip()
    text = re.sub(r"\s*The post .{0,300}? appeared first on .*$", "", text)
    if len(text) <= limit:
        return text
    return text[:limit].rsplit(" ", 1)[0].rstrip(",.;: ") + "…"


def web_url(url):
    url = (url or "").strip()
    return url if re.match(r"https?://[^/\s]", url) else ""


def find_image(entry):
    media = list(entry.get("media_content", [])) + list(entry.get("media_thumbnail", []))
    media.sort(key=lambda m: int(m["width"]) if str(m.get("width", "")).isdigit() else 0, reverse=True)
    for m in media:
        if web_url(m.get("url")) and not str(m.get("type", "")).startswith(("video", "audio")):
            # BBC feeds only list a tiny size; the same picture exists larger.
            return re.sub(r"(ichef\.bbci\.co\.uk/.*?/standard)/240/", r"\1/976/", m["url"])
    for link in entry.get("enclosures", []):
        if str(link.get("type", "")).startswith("image") and web_url(link.get("href")):
            return link["href"]
    body = entry.get("summary", "") + "".join(c.get("value", "") for c in entry.get("content", []))
    m = re.search(r'<img[^>]+src=["\'](https?://[^"\']+)', body)
    return html.unescape(m.group(1)) if m else ""


def parse_feed(body, source, now):
    parsed = feedparser.parse(body)
    if not parsed.entries:
        raise ValueError("no stories in feed")
    items = []
    for e in parsed.entries:
        url, title = web_url(e.get("link")), clean(e.get("title"), 300)
        if not url or not title:
            continue
        summary = clean(e.get("summary"))
        if source["name"].startswith("Lemmy"):
            # Lemmy links straight to the picture; its comments link is the actual post.
            url, summary = web_url(e.get("comments")) or url, ""
        elif source["name"].startswith("Google News"):
            # Its titles end in " - Outlet" and its blurb is only a list of links.
            title, summary = title.rsplit(" - ", 1)[0], ""
        outlet = clean(e.get("source", {}).get("title"), 60) if source["name"].startswith("Google News") else ""
        stamp = e.get("published_parsed") or e.get("updated_parsed")
        when = datetime.fromtimestamp(calendar.timegm(stamp), timezone.utc) if stamp else now
        items.append({
            **({"outlet": outlet} if outlet else {}),
            "id": hashlib.sha1(url.encode()).hexdigest()[:12],
            "title": title, "url": url, "source": source["name"], "topic": source["topic"],
            "published": min(when, now).isoformat(timespec="seconds"),
            "summary": summary, "image": re.sub(r"^http:", "https:", find_image(e)),
        })
    return sorted(items, key=lambda i: i["published"], reverse=True)


def x_trends(region):
    page = fetch(f"https://trends24.in/{region + '/' if region else ''}").decode("utf-8", "replace")
    block = re.search(r"<ol class=[\"']?trend-card__list[\"']?>(.*?)</ol>", page, re.S)
    out = []
    for li in re.findall(r"<li\b.*?</li>", block.group(1) if block else "", re.S):
        name = re.search(r"<a [^>]*>(.*?)</a>", li, re.S)
        count = re.search(r"tweet-count[^>]*>([^<]*)<", li)
        if name:
            title = clean(name.group(1), 100)
            note = f"{count.group(1)} posts" if count and count.group(1).strip() else ""
            out.append({"title": title, "note": note,
                        "url": "https://x.com/search?q=" + urllib.parse.quote(title)})
    if not out:
        raise ValueError("no trends found on page")
    return out[:20]


def google_trends(country):
    parsed = feedparser.parse(fetch(f"https://trends.google.com/trending/rss?geo={country}"))
    out = []
    for e in parsed.entries:
        title = clean(e.get("title"), 100)
        traffic = e.get("ht_approx_traffic", "")
        out.append({
            "title": title, "note": f"{traffic} searches" if traffic else "",
            "url": web_url(e.get("ht_news_item_url"))
            or "https://www.google.com/search?q=" + urllib.parse.quote(title),
        })
    if not out:
        raise ValueError("no trends in feed")
    volume = lambda t: int(re.sub(r"\D", "", t["note"]) or 0)
    return sorted(out, key=volume, reverse=True)[:15]


def bluesky_trends():
    data = json.loads(fetch("https://public.api.bsky.app/xrpc/app.bsky.unspecced.getTrends?limit=15"))
    out = [{"title": clean(t.get("displayName"), 100), "note": clean(t.get("description"), 160),
            "url": "https://bsky.app" + t["link"]}
           for t in data["trends"] if str(t.get("link", "")).startswith("/")]
    if not out:
        raise ValueError("no trends returned")
    return out


def tokens(title):
    words = re.findall(r"[^\W_]+", re.sub(r"['’]s\b", "", title.lower()))
    return {w for w in words if w not in STOP and len(w) > 1}


def group_stories(items, threshold=0.42):
    """Give items about the same event the same 'story' id, by weighted title overlap."""
    bags = {i["id"]: tokens(i["title"]) for i in items}
    df = Counter(w for bag in bags.values() for w in bag)
    n = len(items) + 50  # the padding keeps weights sensible when there are few stories
    weight = {w: math.log(n / c) ** 2 for w, c in df.items()}
    norm = {k: math.sqrt(sum(weight[w] for w in bag)) or 1 for k, bag in bags.items()}
    placed = []
    for item in sorted(items, key=lambda i: i["published"]):
        bag, when = bags[item["id"]], datetime.fromisoformat(item["published"])
        best, best_score = None, threshold
        for other, other_when, story in placed:
            shared = bag & bags[other]
            if len(shared) < 2 or when - other_when > timedelta(hours=60):
                continue
            score = sum(weight[w] for w in shared) / (norm[item["id"]] * norm[other])
            if score >= best_score:
                best, best_score = story, score
        item["story"] = best or item["id"]
        placed.append((item["id"], when, item["story"]))


def word_pattern(words, flags=0):
    """Whole-word match for any of the words; * stands for any ending."""
    parts = [re.escape(w).replace(r"\*", r"\w*") for w in words]
    return re.compile(r"(?<!\w)(?:" + "|".join(parts) + r")(?!\w)", flags)


def tune(items, cfg):
    """Files stories by what they are about, and boosts or lowers them to match config.json's taste."""
    subjects = [(t, word_pattern(w)) for t, w in cfg["subject_words"].items()]
    weights = {s["name"]: s.get("weight", 1) for s in cfg["sources"]}
    rules = [(factor, word_pattern(r["words"], re.I), word_pattern(r["needs"]) if "needs" in r else None)
             for factor, kind in ((1.5, "more"), (0.4, "less")) for r in cfg["taste"][kind]]
    for i in items:
        for topic, pattern in subjects:
            if i["topic"] != "algeria" and pattern.search(i["title"]):
                i["topic"] = topic
        text = i["title"] + " " + i["summary"]
        boost = weights.get(i["source"], 1)
        for factor, words, needs in rules:
            if words.search(text) and (needs is None or needs.search(text)):
                boost *= factor
        i["boost"] = round(min(max(boost, 0.1), 2.25), 3)


FAMILIES = ("BBC", "The Guardian", "Rolling Stone", "NPR", "Sky ", "TechCrunch", "STAT", "Dexerto", "IGN")


def outlet_of(item):
    """The publisher, so two sections of one outlet don't count as two outlets."""
    name = item.get("outlet") or item["source"]
    return next((f for f in FAMILIES if name.startswith(f)), name).lower().removesuffix(".com")


def score_items(items, now):
    outlets = {}
    for i in items:
        outlets.setdefault(i["story"], set()).add(outlet_of(i))
    for i in items:
        age = max((now - datetime.fromisoformat(i["published"])).total_seconds() / 3600, 0)
        i["coverage"] = len(outlets[i["story"]])
        i["hot"] = round((1 + 1.6 * (i["coverage"] - 1)) / (1 + age / 10) ** 1.2 * i.get("boost", 1), 4)


def merge(old, fresh, sources, now, keep_days):
    """Fresh copies win. Keeps the original date of undated items; drops removed sources."""
    topics = {s["name"]: s["topic"] for s in sources}
    by_id = {i["id"]: i for i in old if i.get("source") in topics}
    for i in fresh:
        seen = by_id.get(i["id"])
        if seen:
            i["published"] = min(seen["published"], i["published"])
            i["image"] = i["image"] or seen.get("image", "")
            if seen.get("looked"):
                i["looked"] = 1
        by_id[i["id"]] = i
    cutoff = (now - timedelta(days=keep_days)).isoformat(timespec="seconds")
    kept = {}
    for i in by_id.values():
        i["topic"] = topics[i["source"]]
        key = (i["source"], i["title"].lower())
        if i["published"] >= cutoff and (key not in kept or kept[key]["published"] < i["published"]):
            kept[key] = i
    return sorted(kept.values(), key=lambda i: i["published"], reverse=True)


def link_preview(url):
    """The picture and description a page offers for link previews."""
    page = fetch(url, timeout=8)[:400_000].decode("utf-8", "replace")
    found = {}
    for tag in re.findall(r"<meta\b[^>]*>", page, re.I):
        name = re.search(r"""(?:property|name)=["']?(?:og|twitter):(image|description)["'\s>]""", tag, re.I)
        value = re.search(r"""content=(?:"([^"]*)"|'([^']*)')""", tag, re.I)
        if name and value and (value.group(1) or value.group(2)):
            found.setdefault(name.group(1).lower(), html.unescape(value.group(1) or value.group(2)))
    return (re.sub(r"^http:", "https:", web_url(found.get("image"))), clean(found.get("description")))


def add_missing_images(items, topics):
    """Looks up pictures for the top stories that came without one. Each page is tried once."""
    pictured = {i["story"] for i in items if i["image"]}
    ranked = sorted(items, key=lambda i: i["hot"], reverse=True)
    wanted = []
    for t in topics:
        top, seen = [], set()
        for i in ranked:
            if i["topic"] == t["id"] and i["story"] not in seen:
                seen.add(i["story"])
                top.append(i)
        wanted += [i for i in top[:12] if i["story"] not in pictured and not i.get("looked")
                   and not i["source"].startswith("Google News")]
    wanted = wanted[:MAX_PREVIEWS]

    def look(item):
        item["looked"] = 1
        try:
            item["image"] = link_preview(item["url"])[0]
        except Exception:  # plenty of sites refuse; the story just stays without a picture
            pass

    with ThreadPoolExecutor(12) as pool:
        list(pool.map(look, wanted))
    print(f"found {sum(bool(i['image']) for i in wanted)} of {len(wanted)} missing pictures")


def previous(name):
    """Last published data: the live site when running on GitHub, else the local file."""
    base = os.environ.get("PREVIOUS_URL")
    if not base:
        path = DATA / name
        return json.loads(path.read_text("utf-8")) if path.exists() else {}
    for attempt in range(3):
        try:
            return json.loads(fetch(f"{base}/{name}?t={int(time.time())}"))
        except urllib.error.HTTPError as e:
            if e.code == 404:  # first run
                return {}
            error = e
        except (OSError, ValueError) as e:
            error = e
        time.sleep(3 * (attempt + 1))
    # Publishing now would wipe the week's history, so leave the site as it is until the next run.
    sys.exit(f"Could not load earlier {name}: {error}")


def main():
    cfg = json.loads((ROOT / "config.json").read_text("utf-8"))
    now = datetime.now(timezone.utc)
    old, archive, built = (previous(f"{name}.json") for name in ("news", "archive", "projects"))
    calendar_before, events_before = previous("releases.json"), previous("events.json")
    status, fresh, trends = [], [], []
    from upcoming import collect_upcoming, highlights
    aside = ThreadPoolExecutor(1)  # Wikipedia needs slow, spaced requests, so this runs alongside the news
    upcoming = aside.submit(collect_upcoming, calendar_before, events_before, now)

    def feed_job(s):
        return parse_feed(fetch(s["url"]), s, now)[: s.get("max", cfg["max_per_source"])]

    jobs = [(s["name"], None, lambda s=s: feed_job(s)) for s in cfg["sources"]]
    jobs += [
        (f"X trends, {p['name']}", ("x", p["name"]), lambda p=p: x_trends(p["region"]))
        for p in cfg["x_trends"]
    ]
    jobs += [
        (f"Google Trends, {p['name']}", ("google", p["name"]), lambda p=p: google_trends(p["country"]))
        for p in cfg["google_trends"]
    ]
    jobs.append(("Bluesky trends", ("bluesky", "Everywhere"), bluesky_trends))
    with ThreadPoolExecutor(12) as pool:
        futures = [(name, key, pool.submit(job)) for name, key, job in jobs]
        for name, key, future in futures:
            try:
                result = future.result()
                if key:
                    trends.append({"network": key[0], "place": key[1], "items": result})
                else:
                    fresh += result
                status.append({"name": name, "ok": True, "count": len(result)})
            except Exception as e:  # one broken site must never stop the others
                status.append({"name": name, "ok": False, "error": clean(str(e), 120)})
                print(f"FAILED {name}: {e}")
    if not fresh:
        sys.exit("Every news feed failed; keeping the site as it was.")

    skip = word_pattern(cfg["skip_titles_with"], re.I)
    fresh = [i for i in fresh if not skip.search(i["title"]) and i["title"].count("#") < 3
             and i.get("outlet") not in cfg["skip_outlets"]]
    # Feeds often reach back further than the main page does; the week page uses all of it.
    recent = merge([], [dict(i) for i in fresh], cfg["sources"], now, 7)
    tune(recent, cfg)
    group_stories(recent)
    score_items(recent, now)
    items = merge(old.get("items", []), fresh, cfg["sources"], now, cfg["keep_days"])
    tune(items, cfg)
    group_stories(items)
    score_items(items, now)
    add_missing_images(items, cfg["topics"])
    from briefing import get_briefing
    from projects import collect_projects
    from week import rank_week, update_archive
    archive = update_archive(archive, recent, trends, cfg["sources"], now)
    tune(archive["items"], cfg)
    week = rank_week(archive, cfg["topics"], now)
    built, built_status = collect_projects(cfg, built, now)
    status += built_status
    releases, events = upcoming.result()
    status += releases["status"] + events["status"]
    soon_releases, soon_events = highlights(releases, events, now)
    data = {
        "generated": now.isoformat(timespec="seconds"), "topics": cfg["topics"],
        "subreddits": cfg["subreddits"], "status": status, "trends": trends,
        "briefing": get_briefing(cfg, items, week, old.get("briefing"), now),
        "week": week, "builds": built["items"][:24],
        "releases": soon_releases, "events": soon_events, "items": items,
    }
    DATA.mkdir(parents=True, exist_ok=True)
    for path, content in ((OUT, data), (DATA / "archive.json", archive), (DATA / "projects.json", built),
                          (DATA / "releases.json", releases), (DATA / "events.json", events)):
        path.write_text(json.dumps(content, ensure_ascii=False, separators=(",", ":")), "utf-8")
    good = sum(s["ok"] for s in status)
    print(f"{len(items)} stories; {good}/{len(status)} sources ok; "
          f"AI briefing: {'yes' if data['briefing'] else 'no'}")


if __name__ == "__main__":
    main()
