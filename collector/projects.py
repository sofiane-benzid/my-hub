"""Finds things people built with AI: Show HN, GitHub, Hugging Face, Product Hunt and write-ups."""
import json
import os
import re
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

import collect

KEEP_DAYS = 45
ABOUT_AI = re.compile(r"\b(AI|A\.I\.|LLMs?|GPT|ChatGPT|Claude|Codex|Cursor|Gemini|agents?|agentic|MCP|"
                      r"vibe.?cod\w*|neural|diffusion|machine learning|TTS|speech.to.text)\b", re.I)
MADE = re.compile(r"\b(I|we|he|she|built|builds?|building|made|makes|creat\w+|shipp?\w*|launch\w*|"
                  r"vibe.?cod\w*|solo|lessons?)\b", re.I)
# GitHub and Hugging Face rankings attract jailbreaks, stolen copies, and worse.
UNSAFE = re.compile(r"jailbreak|破|中转|uncensored|unfiltered|nsfw|nude|undress|face.?swap|head.?swap|swap a person|deepfake|"
                    r"adapted from|bypass|crack(ed)?\b|cheat|anti.?detect|undetect|free api|airdrop|crypto|"
                    r"token(s|ized) stock|stealer|exploit|pentest|\blora\b|license", re.I)


def make(kind, source, title, url, when, raw, **extra):
    title = collect.clean(title, 160)
    return {"id": collect.hashlib.sha1(url.encode()).hexdigest()[:12], "title": title, "url": url,
            "kind": kind, "source": source, "topic": "builds", "published": when, "raw": raw,
            "summary": "", "image": "", "coverage": 1, **extra}


def github(path):
    req = urllib.request.Request("https://api.github.com/" + path, headers={
        "User-Agent": collect.USER_AGENT, "Accept": "application/vnd.github+json"})
    if os.environ.get("GITHUB_TOKEN"):
        req.add_unredirected_header("Authorization", "Bearer " + os.environ["GITHUB_TOKEN"])
    with urllib.request.urlopen(req, timeout=20) as res:
        return json.loads(res.read(collect.MAX_BYTES))


def show_hn(now):
    """Projects people posted themselves, voted on by Hacker News readers."""
    since = int((now - timedelta(days=30)).timestamp())
    query = urllib.parse.urlencode({"tags": "show_hn", "hitsPerPage": 300,
                                    "numericFilters": f"created_at_i>{since},points>25"})
    out = []
    for h in json.loads(collect.fetch("https://hn.algolia.com/api/v1/search?" + query))["hits"]:
        text = collect.clean(h.get("story_text"), 5000)
        talk = f"https://news.ycombinator.com/item?id={h['objectID']}"
        if not ABOUT_AI.search(h["title"] + " " + text) or UNSAFE.search(h["title"]):
            continue
        title = re.sub(r"^Show HN:\s*", "", h["title"])
        out.append(make("made", "Show HN", title, collect.web_url(h.get("url")) or talk, h["created_at"][:19] + "+00:00",
                        h["points"], by=h["author"], stat=f"{h['points']} upvotes", talk=talk,
                        summary=collect.clean(text, 240)))
    return out


def github_new(now):
    """New repositories gaining stars, from accounts that look like real, established people."""
    since = (now - timedelta(days=21)).strftime("%Y-%m-%d")
    found = {}
    for words in ("AI in:description", "topic:ai", "claude in:description", "agent in:description"):
        q = urllib.parse.quote(f"{words} created:>{since} stars:>100")
        for r in github(f"search/repositories?sort=stars&per_page=30&q={q}")["items"]:
            found[r["full_name"]] = r
    good = []
    for r in found.values():
        about = r["description"] or ""
        plain = about and sum(c.isascii() for c in about) / len(about) > 0.9
        if plain and not r["fork"] and not UNSAFE.search(r["name"] + " " + about) \
                and r["forks_count"] >= r["stargazers_count"] * 0.02:
            good.append(r)
    good = sorted(good, key=lambda r: r["stargazers_count"], reverse=True)[:24]

    def real(r):
        who = github("users/" + r["owner"]["login"])
        age = now - datetime.fromisoformat(who["created_at"].replace("Z", "+00:00"))
        return age > timedelta(days=365) and (who["followers"] >= 25 or who["type"] == "Organization")

    with ThreadPoolExecutor(6) as pool:
        checked = list(zip(good, pool.map(real, good)))
    return [make("trending", "GitHub", r["name"].replace("-", " ").replace("_", " "), r["html_url"],
                 r["created_at"].replace("Z", "+00:00"), r["stargazers_count"], by=r["owner"]["login"],
                 stat=f"{r['stargazers_count']:,} stars", summary=collect.clean(r["description"]))
            for r, ok in checked if ok]


def hugging_face(now):
    """AI demos that run in the browser."""
    out = []
    for s in json.loads(collect.fetch("https://huggingface.co/api/spaces?sort=trendingScore&limit=60&full=true")):
        card = s.get("cardData") or {}
        about = card.get("short_description") or ""
        title = card.get("title") or s["id"].split("/")[1]
        when = s["createdAt"][:19] + "+00:00"
        if about and not UNSAFE.search(" ".join([s["id"], title, about])) \
                and now - datetime.fromisoformat(when) < timedelta(days=60):
            out.append(make("try", "Hugging Face", title, "https://huggingface.co/spaces/" + s["id"], when,
                            s.get("trendingScore") or 0, by=s["id"].split("/")[0],
                            stat=f"{s.get('likes', 0):,} likes", summary=collect.clean(about)))
    return out[:20]


def from_feed(kind, name, url, now, wanted):
    out = []
    for n, i in enumerate(collect.parse_feed(collect.fetch(url), {"name": name, "topic": "builds"}, now)):
        about = re.sub(r"\s*Discussion \| Link$", "", i["summary"])
        if wanted(i["title"], about) and not UNSAFE.search(i["title"] + " " + about):
            out.append(make(kind, name, i["title"], i["url"], i["published"], 50 - n, summary=about,
                            image=i["image"], **({"outlet": i["outlet"]} if "outlet" in i else {})))
    return out[:25]


ALONE = re.compile(r"\b(I built|I made|I've been (building|working)|I created|solo (founder|dev\w*|project)|one.person|"
                   r"by myself|my first (app|game|saas)|and built a)\b", re.I)


def solo(item):
    """True when someone says they made it alone, or it is a GitHub project only its owner has worked on."""
    text = item["title"] + " " + item["summary"]
    if item["kind"] in ("made", "story") and ALONE.search(text) and not re.search(r"\b(we|our)\b", text, re.I):
        return True
    m = re.match(r"https://github\.com/([\w.-]+/[\w.-]+?)(?:\.git)?/?$", item["url"])
    if not m:
        return False
    people = github(f"repos/{m.group(1)}/contributors?per_page=2&anon=1")
    return len(people) == 1 and people[0].get("login", "").lower() == m.group(1).split("/")[0].lower()


def rank(items, now):
    """Scores each project against others of its kind, so one busy site can't fill the page."""
    kinds = {}
    for i in items:
        age = max((now - datetime.fromisoformat(i["published"])).total_seconds() / 86400, 0)
        kinds.setdefault(i["kind"], []).append((i["raw"] * (1.6 if i.get("solo") else 1) / (age + 4) ** 0.7, i))
    for group in kinds.values():
        group.sort(key=lambda pair: pair[0], reverse=True)
        for n, (_, i) in enumerate(group):
            i["hot"], i["story"] = round(1 / (1 + n * 0.12), 4), i["id"]


def collect_projects(cfg, old, now):
    news = ('https://news.google.com/rss/search?q=(%22built+with+AI%22+OR+%22vibe+coded%22+OR+%22solo+founder%22'
            '+OR+%22one-person%22+OR+%22built+an+app%22)+AI+when:7d&hl=en-US&gl=US&ceid=US:en')
    made_ai = lambda title, about: MADE.search(title) and ABOUT_AI.search(title + " " + about)
    success = lambda title, about: made_ai(title, about) and not re.search(
        r"\b(CEO|boss|says|won.t|doesn.t|scraped|opinion|vs)\b", title, re.I)
    jobs = {
        "Show HN": lambda: show_hn(now),
        "GitHub projects": lambda: github_new(now),
        "Hugging Face": lambda: hugging_face(now),
        "Product Hunt": lambda: from_feed(
            "launch", "Product Hunt", "https://www.producthunt.com/feed?category=artificial-intelligence", now,
            lambda title, about: True),
        "DEV vibe coding": lambda: from_feed("story", "DEV", "https://dev.to/feed/tag/vibecoding", now, made_ai),
        "DEV projects": lambda: from_feed("story", "DEV", "https://dev.to/feed/tag/showdev", now, made_ai),
        "AI builder news": lambda: from_feed("story", "Google News Builders", news, now, success),
    }
    status, fresh = [], []
    with ThreadPoolExecutor(len(jobs)) as pool:
        futures = {name: pool.submit(job) for name, job in jobs.items()}
    for name, future in futures.items():
        try:
            got = future.result()
            fresh += got
            status.append({"name": name, "ok": True, "count": len(got)})
        except Exception as e:  # one broken site must never stop the others
            status.append({"name": name, "ok": False, "error": collect.clean(str(e), 120)})
            print(f"FAILED {name}: {e}")

    skip = collect.word_pattern(cfg["skip_titles_with"], re.I)
    items = {i["id"]: i for i in old.get("items", [])}
    for i in fresh:
        seen = items.get(i["id"], {})
        for key in ("solo", "looked"):
            if key in seen:
                i[key] = seen[key]
        for key in ("image", "summary"):
            i[key] = i[key] or seen.get(key, "")
        if seen.get("source") == "Show HN" and i["source"] == "GitHub":
            i = {**i, "kind": seen["kind"], "title": seen["title"], "talk": seen["talk"], "source": "Show HN",
                 "raw": seen["raw"], "stat": seen["stat"]}
        items[i["id"]] = i
    cutoff = (now - timedelta(days=KEEP_DAYS)).isoformat()
    items = [i for i in items.values() if i["published"] >= cutoff and not skip.search(i["title"])
             and not UNSAFE.search(i["title"]) and i.get("outlet") not in cfg["skip_outlets"]]
    rank(items, now)
    items.sort(key=lambda i: i["hot"], reverse=True)

    def details(i):
        try:
            if "solo" not in i:
                i["solo"] = solo(i)
        except Exception:  # rate limited or gone; tried again next time
            pass
        if not i["image"] and not i.get("looked") and not i["url"].startswith("https://news.google.com/"):
            i["looked"] = 1
            try:
                i["image"], about = collect.link_preview(i["url"])
                about = re.sub(r"\s*(- |Contribute to )[\w.-]+/[\w.-]+.*$", "", about)
                i["summary"] = i["summary"] or about
            except Exception:
                pass

    todo = [i for i in items if "solo" not in i or not (i["image"] or i.get("looked"))][:80]
    with ThreadPoolExecutor(10) as pool:
        list(pool.map(details, todo))
    rank(items, now)  # again, now that one-person projects are known
    items.sort(key=lambda i: i["hot"], reverse=True)
    return {"generated": now.isoformat(timespec="seconds"), "items": items}, status
