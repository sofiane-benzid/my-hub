"""Keeps the release calendar and Belfast events, reading their sources only every few hours."""
from datetime import datetime, timedelta

import events
import releases

VERSION = 1  # raise this when the collectors change, so the next run reads everything again


def refresh(old, job, now):
    """Reuses the last result for 6 hours (2 if a source failed), and keeps a failed source's old entries."""
    if old.get("version") == VERSION:
        wait = 6 if all(s["ok"] for s in old["status"]) else 2
        if now - datetime.fromisoformat(old["read"]) < timedelta(hours=wait):
            return old["items"], old["status"], old["read"]
    items, status = job(now)
    failed = {s["name"] for s in status if not s["ok"]}
    known = {i["id"]: i for i in old.get("items", []) if "id" in i}
    for i in items:
        for field in ("image", "summary", "hype"):
            if field in i and not i[field] and i["id"] in known:
                i[field] = known[i["id"]].get(field) or i[field]
    items += [i for i in old.get("items", []) if i.get("from") in failed]
    return items, status, now.isoformat(timespec="seconds")


def collect_upcoming(old_releases, old_events, now):
    out = []
    for old, job, arrange in ((old_releases, releases.collect_releases, releases.rank),
                              (old_events, events.collect_events, events.tidy)):
        items, status, read = refresh(old, job, now)
        out.append({"generated": now.isoformat(timespec="seconds"), "version": VERSION, "read": read,
                    "status": status, "items": arrange(items, now)})
    return out


def highlights(calendar, listings, now):
    """The few that Home needs: big releases in the next 45 days and events in the next 10."""
    soon = lambda days: (now + timedelta(days=days)).date().isoformat()
    big = [i for i in calendar["items"] if i["big"] and i["date"] <= soon(45)]
    return sorted(big, key=lambda i: i["rank"])[:40], [i for i in listings["items"] if i["start"][:10] <= soon(10)][:60]
