"""What's on in Belfast, read from venues' own listings."""
import hashlib
import html
import json
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import collect

LONDON = ZoneInfo("Europe/London")
MONTHS = {m: n + 1 for n, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split())}
KINDS = [  # first match wins; looked up in the venue's own category, then in the title
    ("family", r"famil|child|kids|panto|disney|skate"), ("sport", r"sport|giants|boxing|wrestling|darts|snooker|basketball"),
    ("comedy", r"comed|stand.?up"), ("film", r"film|cinema|screening"),
    ("theatre", r"theatre|drama|on stage|musical|ballet|dance|opera|shakespeare"),
    ("club", r"club|dj\b|\bevery \w+day night"), ("arts", r"exhibit|\bart\b|arts|craft|gallery|talk|literat|poetry|workshop|tour\b|walking"),
    ("music", r"music|concert|gig|rock|pop|orchestra|band|tribute|folk|jazz|live|country"),
]


def kind_of(*hints, default="other"):
    for hint in hints:
        for kind, words in KINDS:
            if re.search(words, hint or "", re.I):
                return kind
    return default


def make(venue, title, url, start, end="", kind="other", image="", info=""):
    title = collect.clean(title, 140)
    if title.isupper() and len(title) > 6:
        title = title.title().replace("'S", "'s").replace("’S", "’s")
    url = collect.web_url(url)
    return {"id": hashlib.sha1(f"{venue}|{title}".lower().encode()).hexdigest()[:12], "title": title, "url": url,
            "start": start, "end": end if end and end[:10] > start[:10] else "", "venue": venue, "kind": kind,
            "image": collect.web_url(image), "info": "" if info == "On Sale" else collect.clean(info, 110)}


def read_dates(text, today):
    """Turns "24 October 2026 to 27 January 2027" or "Thursday 5 November" into first and last dates."""
    found = [(int(d), MONTHS[m.lower()], int(y) if y else 0)
             for d, m, y in re.findall(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(" + "|".join(MONTHS) + r")[a-z]*,?(?:\s+(20\d\d))?", text, re.I)]
    if not found:
        return None
    try:
        d, m, y = found[-1]
        if not y:  # no year given: the next time that date comes round, allowing for one that just passed
            y = today.year
            if date(y, m, d) < today - timedelta(days=21):
                y += 1
            elif date(y, m, d) > today + timedelta(days=344):
                y -= 1
        last = date(y, m, d)
        d, m, y = found[0]
        first = date(y or last.year, m, d)
        if not y and first > last:
            first = date(last.year - 1, m, d)
        return first.isoformat(), last.isoformat()
    except ValueError:  # 31 February and the like
        return None


def get_json(url):
    return json.loads(collect.fetch(url))


def pages_of(url):
    """Every page of a listing that gives a link to the next one."""
    out = []
    for _ in range(12):
        data = get_json(url)
        out += data["data"]
        url = (data["meta"]["pagination"].get("links") or {}).get("next") if data["data"] else ""
        if not url:
            break
    return out


def o2(today):
    out = []
    for name in ("events", "giantsFixtures"):
        for e in pages_of(f"https://theo2belfast.com/{name}.json"):
            genres = " ".join(g["slug"] for g in e.get("genre") or [])
            home = e.get("homeTeam")
            image = (e.get("mainImage") or (home or {}).get("mainImage") or {}).get("url", "")
            out.append(make("The O2 Belfast", e["title"], e["url"], e["eventStartDate"]["date"][:10],
                            (e.get("eventEndDate") or e["eventStartDate"])["date"][:10],
                            "sport" if home or e["eventType"] == "belfastGiants" else kind_of(genres, e["title"], default="music"),
                            image, e.get("comingUpTitleBadge") or ""))
    return out


def opera_house(today):
    return [make("Grand Opera House", e["title"], e["url"],
                 max(e["earliestDate"], e["start"] if e["earliestDate"][:10] == e["latestDate"][:10] else "")[:16].replace(" ", "T"),
                 e["latestDate"][:10], kind_of(e["title"], default="theatre"), e["mainImage"], e.get("eventLabel") or "")
            for e in pages_of("https://www.goh.co.uk/whats-on.json") if e.get("earliestDate") and e.get("latestDate")]


def lyric(today):
    out, offset = [], 0
    while offset < 200:
        data = get_json(f"https://lyrictheatre.co.uk/whats-on.json?offset={offset}")
        for e in data["result"]:
            when = read_dates(e.get("dateRange") or "", today)
            if when:
                out.append(make("Lyric Theatre", e["title"], e["event_url"], *when, kind_of(e.get("eventType"), default="theatre"),
                                e.get("eventImageThumbnail"), "Sold out" if e.get("soldOut") else e.get("ticketRange") or ""))
        offset += len(data["result"])
        if not data["result"] or offset >= data["totalCount"]:
            break
    return out


def limelight(today):
    page = collect.fetch("https://www.limelightbelfast.com/").decode("utf-8", "replace")
    data = json.loads(re.search(r'id="__NEXT_DATA__"[^>]*>(.*?)</script>', page, re.S).group(1))
    return [make(e.get("venue") or "Limelight", e["title"], e.get("ticketsUrl") or "https://www.limelightbelfast.com/",
                 e["startDate"]["date"][:16].replace(" ", "T"), "",
                 kind_of(" ".join(e.get("categories") or []), e.get("subTitle"), default="music"),
                 info=" · ".join(filter(None, [e.get("subTitle"), e.get("doors")])))
            for e in data["props"]["pageProps"]["SSRdata"]["events"]]


def waterfront(today):
    first = collect.fetch("https://www.waterfront.co.uk/what-s-on/").decode("utf-8", "replace")
    last = max([int(n) for n in re.findall(r"/what-s-on/page/(\d+)/", first)] or [1])
    with ThreadPoolExecutor(3) as pool:
        rest = pool.map(lambda n: collect.fetch(f"https://www.waterfront.co.uk/what-s-on/page/{n}/").decode("utf-8", "replace"),
                        range(2, min(last, 20) + 1))
        pages = [first, *rest]
    out = []
    for url, body in re.findall(r'<a class="slot" href="([^"]+)">(.*?)</a>', "".join(pages), re.S):
        part = lambda pattern: (re.search(pattern, body, re.S) or [""] * 2)[1]
        when = read_dates(collect.clean(part(r'class="date">(.*?)</p>')), today)
        if when:
            out.append(make(collect.clean(part(r'class="venue[^"]*">(.*?)</span>')) or "Waterfront Hall", part(r"<h3>(.*?)</h3>"), url, *when,
                            kind_of(part(r'class="genre[^"]*">(.*?)</span>'), part(r"<h3>(.*?)</h3>")),
                            html.unescape(part(r'<img[^>]+src="([^"]+)"')),
                            collect.clean(part(r'slot__status[^>]*>(.*?)</span>'))))
    return out


def black_box(today):
    out = []
    for n in range(1, 7):
        page = collect.fetch("https://www.blackboxbelfast.com/event/" + (f"page/{n}/" if n > 1 else "")).decode("utf-8", "replace")
        found = re.findall(r"<article.*?</article>", page, re.S)
        for body in found:
            link = re.search(r'href="(https://www\.blackboxbelfast\.com/event/[^"]+)"[^>]*>\s*<p class="h4[^"]*">(.*?)</p>', body, re.S)
            notes = [collect.clean(s) for s in re.findall(r"<small[^>]*>(.*?)</small>", body, re.S)]
            when = read_dates(notes[0], today) if notes else None
            if not link or not when:
                continue
            clock = re.search(r"@\s*(\d{1,2})(?::(\d\d))?\s*([ap])m", notes[0], re.I)
            at = f"T{int(clock[1]) % 12 + (12 if clock[3].lower() == 'p' else 0):02}:{clock[2] or '00'}" if clock else ""
            kind = re.search(r'events-categories/[^"]*"[^>]*>(.*?)</a>', body, re.S)
            image = re.search(r'<img[^>]+src="([^"]+)"', body)
            out.append(make("The Black Box", link[2], link[1], when[0] + at, when[1], kind_of(kind and kind[1], link[2]),
                            image[1] if image else "", notes[1] if len(notes) > 1 else ""))
        if f"/event/page/{n + 1}/" not in page:
            break
    return out


def oh_yeah(today):
    out = []
    for e in get_json("https://www.ohyeahbelfast.com/events?format=json").get("upcoming", []):
        start = datetime.fromtimestamp(e["startDate"] / 1000, timezone.utc).astimezone(LONDON)
        out.append(make("Oh Yeah Music Centre", e["title"], "https://www.ohyeahbelfast.com" + e["fullUrl"],
                        start.strftime("%Y-%m-%dT%H:%M"), "", kind_of(" ".join(e.get("categories") or []), default="music"),
                        e.get("assetUrl"), ", ".join(e.get("tags") or [])))
    return out


def council(today):
    out, base = [], "https://www.belfastcity.gov.uk"
    for n in range(1, 9):
        page = collect.fetch(f"{base}/events?pageNumber={n}").decode("utf-8", "replace")
        cards = page.split("card-feature--event")[1:]
        for body in cards:
            link = re.search(r'<h2[^>]*><a href="([^"]+)">(.*?)</a>', body, re.S)
            when = re.search(r'class="event-date">(.*?)</span>', body, re.S)
            place = re.search(r'class="event-location">(.*?)</span>', body, re.S)
            image = re.search(r'data-src="([^"]+)"', body)
            when = read_dates(collect.clean(when[1]), today) if when else None
            if link and when:
                title = collect.clean(link[2])
                out.append(make(collect.clean(place[1], 60) if place else "Belfast", title,
                                link[1] if link[1].startswith("http") else f"{base}/{link[1].lstrip('/')}", *when,
                                kind_of(title, default="other"), base + html.unescape(image[1]) if image else ""))
        if not cards:
            break
    return out


def tidy(items, now):
    """Drops what is over or cancelled, and turns many nights of one thing into its next date plus the later ones."""
    today, groups = now.astimezone(LONDON).date(), {}
    nights = [{**i, "start": day + i["start"][10:], "end": i["end"] if day == i["start"][:10] else "", "more": []}
              for i in items for day in [i["start"][:10], *i.get("more", [])]]
    for i in nights:
        if (i["end"] or i["start"])[:10] >= today.isoformat() and i["title"] and not re.match(r"cancel", i["info"], re.I):
            groups.setdefault(i["id"], {})[i["start"][:10]] = i
    out = []
    for nights in groups.values():
        nights = [nights[k] for k in sorted(nights)]
        first = dict(nights[0])
        first["more"] = [n["start"][:10] for n in nights[1:60]]
        out.append(first)
    return sorted(out, key=lambda i: i["start"])


def collect_events(now):
    today, status, items = now.astimezone(LONDON).date(), [], []
    jobs = {"The O2 Belfast": o2, "Grand Opera House": opera_house, "Lyric Theatre": lyric, "Limelight": limelight,
            "Waterfront & Ulster Hall": waterfront, "The Black Box": black_box, "Oh Yeah": oh_yeah, "Belfast City Council": council}
    with ThreadPoolExecutor(len(jobs)) as pool:
        futures = {name: pool.submit(job, today) for name, job in jobs.items()}
    for name, future in futures.items():
        try:
            got = [{**i, "from": name} for i in future.result()]
            if not got:
                raise ValueError("found no events; the page may have changed")
            items += got
            status.append({"name": name, "ok": True, "count": len(got)})
        except Exception as e:  # one broken venue must never stop the others
            status.append({"name": name, "ok": False, "error": collect.clean(str(e), 120)})
            print(f"FAILED {name}: {e}")
    return items, status
