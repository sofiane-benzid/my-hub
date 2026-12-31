"""Remembers the past week's bigger stories and trends, and ranks what people kept talking about."""
from datetime import datetime, timedelta

DAYS = 7


def update_archive(archive, items, trends, sources, now):
    """Adds this run to the archive: stories several outlets ran, meme explainers, stories
    that fit the taste in config.json, and trends."""
    import collect

    keep = [i for i in items if i["coverage"] > 1 or i["source"] == "Know Your Meme" or i.get("boost", 1) >= 1.5]
    kept = collect.merge(archive.get("items", []), [dict(i) for i in keep], sources, now, DAYS)
    collect.group_stories(kept)

    hour = now.isoformat(timespec="hours")
    cutoff = (now - timedelta(days=DAYS)).isoformat(timespec="hours")
    log = {k: t for k, t in archive.get("trends", {}).items() if t["last"] >= cutoff}
    for group in trends:
        for t in group["items"]:
            key = f"{group['network']}|{group['place']}|{t['title'].lower()}"
            seen = log.get(key, {"hours": 0, "last": ""})
            log[key] = {"title": t["title"], "url": t["url"], "network": group["network"],
                        "place": group["place"], "last": hour,
                        "hours": seen["hours"] + (seen["last"] != hour)}
    return {"since": archive.get("since") or now.isoformat(timespec="seconds"),
            "items": kept, "trends": log}


def rank_week(archive, topics, now):
    from collect import outlet_of

    groups = {}
    for i in archive["items"]:
        groups.setdefault(i["story"], []).append(i)
    stories = []
    for reports in groups.values():
        reports.sort(key=lambda i: i["published"], reverse=True)
        best = next((i for i in reports if i["image"] and i["summary"]), reports[0])
        outlets = len({outlet_of(i) for i in reports})
        days = len({i["published"][:10] for i in reports})
        stories.append({**best, "images": [i["image"] for i in reports if i["image"]],
                        "coverage": outlets, "days": days,
                        "hot": round((outlets * 2 + days * 1.5 + len(reports) * 0.5)
                                     * max(i.get("boost", 1) for i in reports) ** 0.5, 3)})
    stories.sort(key=lambda s: (s["hot"], s["published"]), reverse=True)
    chosen = {s["id"]: s for s in stories[:20]}
    for t in topics:
        for s in [s for s in stories if s["topic"] == t["id"]][:8]:
            chosen[s["id"]] = s
    trends = sorted(archive["trends"].values(), key=lambda t: (t["hours"], t["last"]), reverse=True)
    lists = {}
    for t in trends:
        lists.setdefault((t["network"], t["place"]), []).append(t)
    start = max(archive["since"], (now - timedelta(days=DAYS)).isoformat(timespec="seconds"))
    return {"since": start,
            "stories": sorted(chosen.values(), key=lambda s: s["hot"], reverse=True),
            "trends": [{"network": n, "place": p, "items": ts[:10]} for (n, p), ts in lists.items()]}
