"""Upcoming games and films (Wikipedia's release lists) and anime (AniList), with how much interest each is getting."""
import hashlib
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser

import collect

WIKI = "https://en.wikipedia.org"
MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
          "november", "december"]
PLATFORMS = {"WIN": "PC", "NS2": "Switch 2", "NS": "Switch", "XBX/S": "Xbox Series", "XBO": "Xbox One", "DROID": "Android",
             "OSX": "Mac", "MAC": "Mac", "LIN": "Linux"}
BIG = {"game": 70, "film": 60, "anime": 60, "episode": 40}  # how many of each count as popular


class Tables(HTMLParser):
    """Reads wikitables into rows of cells, copying cells that span several rows or columns."""

    def __init__(self, page):
        super().__init__()
        self.rows, self.cell, self.spans, self.table, self.skip = [], None, {}, 0, 0
        self.feed(page)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "table":
            self.table += 1
            self.spans = {}
        elif tag == "tr" and self.table == 1:
            self.fill()
            self.rows.append([])
        elif tag in ("td", "th") and self.table == 1 and self.rows:
            self.close()
            self.fill()
            self.cell = {"text": "", "link": "", "sort": "", "label": "", "head": tag == "th"}
            size = lambda name: min(int(a[name]), 400) if (a.get(name) or "").isdigit() else 1
            for n in range(size("colspan")):
                self.rows[-1].append(self.cell)
                if size("rowspan") > 1:
                    self.spans[len(self.rows[-1]) - 1] = [size("rowspan") - 1, self.cell]
        elif tag in ("sup", "style"):
            self.skip += 1
        if self.cell is not None:
            self.cell["sort"] = self.cell["sort"] or a.get("data-sort-value") or ""
            self.cell["label"] = self.cell["label"] or a.get("aria-label") or ""
            href = a.get("href") or ""
            if tag == "a" and href.startswith("/wiki/") and ":" not in href[6:].split("_")[0] and not self.cell["link"]:
                self.cell["link"] = WIKI + href

    def fill(self):
        """Adds the cells that reach down into this row from rows above."""
        while self.rows and len(self.rows[-1]) in self.spans:
            n = len(self.rows[-1])
            left, cell = self.spans[n]
            self.rows[-1].append(cell)
            if left == 1:
                del self.spans[n]
            else:
                self.spans[n][0] -= 1

    def close(self):
        self.cell = None

    def handle_endtag(self, tag):
        if tag in ("sup", "style"):
            self.skip = max(0, self.skip - 1)
        elif tag in ("td", "th"):
            self.close()
        elif tag == "tr" and self.table == 1:
            self.close()
            self.fill()
        elif tag == "table":
            self.table = max(0, self.table - 1)

    def handle_data(self, text):
        if self.cell is not None and not self.skip:
            self.cell["text"] += text


def wiki(**ask):
    """Asks Wikipedia one thing at a time, and waits when it says to slow down."""
    url = f"{WIKI}/w/api.php?" + urllib.parse.urlencode({"format": "json", "formatversion": 2, "redirects": 1, **ask})
    for last in (False, False, True):
        time.sleep(3)  # it refuses quick bursts
        try:
            return json.loads(collect.fetch(url))
        except urllib.error.HTTPError as e:
            if e.code != 429 or last:
                raise
            wait = e.headers.get("Retry-After") or ""
            time.sleep(min(int(wait) if wait.isdigit() else 20, 60))


def wiki_page(title):
    """The page's HTML, or nothing when next year's list does not exist yet."""
    return wiki(action="parse", prop="text", page=title).get("parse", {}).get("text", "")


def tables(page):
    for html in re.findall(r"<table[^>]*wikitable.*?</table>", page, re.S):
        yield Tables(html).rows


def make(kind, title, date, url, info, **extra):
    title = collect.clean(title, 140)
    return {"id": hashlib.sha1(f"{kind}|{title}".lower().encode()).hexdigest()[:12], "kind": kind, "title": title,
            "date": date, "url": url, "info": collect.clean(info, 110), "summary": "", "image": "", "hype": 0, **extra}


def text(cell):
    return collect.clean(cell["text"], 300)


def games(year):
    out = []
    for rows in tables(wiki_page(f"List of video games released in {year}")):
        if not rows or text(rows[0][0]) != "Release date":
            continue
        for row in rows[1:]:
            day = re.search(r"(20\d\d-\d\d-\d\d)", row[0]["sort"])
            if len(row) < 5 or not day or not re.search(r"[a-z] \d", row[0]["text"]):
                continue  # only a month or a season is known
            platforms = [PLATFORMS.get(p.strip(), p.strip()) for p in text(row[2]).split(",")]
            kind = text(row[3])
            info = " · ".join(filter(None, [", ".join(platforms), text(row[4]), "" if kind == "Original" else kind]))
            out.append(make("game", text(row[1]), day.group(1), row[1]["link"], info))
    return out


def films(year):
    out = []
    for rows in tables(wiki_page(f"List of American films of {year}")):
        if not rows or not text(rows[0][0]).startswith("Opening"):
            continue
        for row in rows[1:]:
            month = row[0]["label"].lower()
            day = text(row[1]) if len(row) > 4 else ""
            if month in MONTHS and day.isdigit() and 1 <= int(day) <= 31:
                people = re.split(r"\s*[,;]\s*", re.sub(r"\s*\([^)]*\)", "", text(row[4])))
                out.append(make("film", text(row[2]), f"{year}-{MONTHS.index(month) + 1:02}-{int(day):02}",
                                row[2]["link"], ", ".join(list(dict.fromkeys(people))[:4])))
    return out


def anime(now):
    query = """query($s:MediaStatus,$p:Int){Page(page:$p,perPage:50){media(type:ANIME,status:$s,sort:POPULARITY_DESC,isAdult:false){
      id siteUrl popularity format genres episodes title{romaji english} coverImage{large} description(asHtml:false)
      startDate{year month day} nextAiringEpisode{airingAt episode}}}}"""
    out = []
    for status, pages in (("NOT_YET_RELEASED", 3), ("RELEASING", 2)):
        for page in range(1, pages + 1):
            body = json.dumps({"query": query, "variables": {"s": status, "p": page}}).encode()
            req = urllib.request.Request("https://graphql.anilist.co", body, {
                "Content-Type": "application/json", "Accept": "application/json", "User-Agent": collect.USER_AGENT})
            with urllib.request.urlopen(req, timeout=20) as res:
                found = json.loads(res.read(collect.MAX_BYTES))["data"]["Page"]["media"]
            for m in found:
                title, start, coming = m["title"]["english"] or m["title"]["romaji"], m["startDate"], m["nextAiringEpisode"]
                first = status == "NOT_YET_RELEASED" or (coming and coming["episode"] == 1)
                if coming:
                    at = datetime.fromtimestamp(coming["airingAt"], timezone.utc)
                    date = at.date().isoformat()
                elif first and start["year"] and start["month"] and start["day"]:
                    at, date = None, f"{start['year']}-{start['month']:02}-{start['day']:02}"
                else:
                    continue
                label = {"MOVIE": "Film", "OVA": "OVA", "ONA": "Web series"}.get(m["format"], "Series")
                info = " · ".join([label if first else f"Episode {coming['episode']}"
                                   + (f" of {m['episodes']}" if m["episodes"] else "")] + [", ".join(m["genres"][:3])])
                out.append(make("anime" if first else "episode", title, date, m["siteUrl"], info.strip(" ·"),
                                image=collect.web_url(m["coverImage"]["large"]), hype=m["popularity"] or 0,
                                summary=collect.clean(m["description"], 220),
                                **({"at": at.isoformat(timespec="seconds")} if at else {})))
    return out


def add_details(items):
    """Picture, first sentences and recent page views for everything that has its own Wikipedia article."""
    pages = {}
    for i in items:
        if i["url"].startswith(WIKI) and "#" not in i["url"]:
            name = urllib.parse.unquote(i["url"].split("/wiki/")[1]).replace("_", " ")
            pages.setdefault(name, []).append(i)
    names = list(pages)
    for n in range(0, len(names), 20):
        ask = {"action": "query", "titles": "|".join(names[n:n + 20]),
               "prop": "pageimages|pageviews|extracts", "pilicense": "any", "piprop": "thumbnail", "pithumbsize": 500,
               "pilimit": 50, "pvipdays": 14, "exintro": 1, "explaintext": 1, "exsentences": 2, "exlimit": 20}
        more = {}
        for _ in range(6):
            data = wiki(**{**ask, **more})
            query = data.get("query", {})
            back = {r["to"]: r["from"] for key in ("redirects", "normalized") for r in query.get(key, [])}
            for page in query.get("pages", []):
                name = page["title"]
                while name not in pages and name in back:
                    name = back.pop(name)
                for i in pages.get(name, []):
                    i["image"] = i["image"] or collect.web_url(page.get("thumbnail", {}).get("source", "")).split("?")[0]
                    i["summary"] = i["summary"] or collect.clean(page.get("extract"), 220)
                    i["hype"] = i["hype"] or sum(v or 0 for v in page.get("pageviews", {}).values())
            more = data.get("continue")
            if not more:
                break


def first_day(now):
    return (now - timedelta(days=1)).date().isoformat()  # a day's grace, as the reader may be in another time zone


def collect_releases(now):
    """Everything with a known date from today on."""
    today, status, items = first_day(now), [], []
    years = [now.year] + ([now.year + 1] if now.month > 6 else [])
    jobs = {"Game releases": lambda: [g for y in years for g in games(y)],
            "Film releases": lambda: [f for y in years for f in films(y)], "Anime releases": lambda: anime(now)}
    for name, job in jobs.items():
        try:
            got = [{**i, "from": name} for i in job() if i["date"] >= today]
            if not got:
                raise ValueError("found no dates; the page may have changed")
            items += got
            status.append({"name": name, "ok": True, "count": len(got)})
        except Exception as e:  # one broken list must never stop the others
            status.append({"name": name, "ok": False, "error": collect.clean(str(e), 120)})
            print(f"FAILED {name}: {e}")
    try:
        add_details(items)
        status.append({"name": "Release pictures and interest", "ok": True, "count": sum(bool(i["image"]) for i in items)})
    except Exception as e:  # the dates still stand; earlier details are kept by upcoming.py
        status.append({"name": "Release pictures and interest", "ok": False, "error": collect.clean(str(e), 120)})
        print(f"FAILED release details: {e}")
    return items, status


def rank(items, now):
    """One entry per title, in date order, with the most looked-at of each kind marked as big."""
    unique, today = {}, first_day(now)
    for i in items:
        if i["date"] < today:
            continue
        # A game can be listed again for a later port; keep the first date.
        if i["id"] not in unique or i["date"] < unique[i["id"]]["date"]:
            unique[i["id"]] = i
    items = sorted(unique.values(), key=lambda i: (i["date"], -i["hype"]))
    for kind, most in BIG.items():
        for n, i in enumerate(sorted((i for i in items if i["kind"] == kind), key=lambda i: -i["hype"])):
            i["rank"] = n + 1
            i["big"] = n < most and i["hype"] > 0
    return items
