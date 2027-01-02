import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "collector"))
import briefing
import collect
import events
import projects
import releases
import upcoming
import week

NOW = datetime(2026, 12, 31, 12, tzinfo=timezone.utc)
SRC = {"name": "A", "topic": "games", "url": "x"}


def item(title, source="A", hours=1, id=None):
    return {"id": id or title + source, "title": title, "url": "https://e.com", "source": source,
            "topic": "games", "summary": "", "image": "",
            "published": (NOW - timedelta(hours=hours)).isoformat(timespec="seconds")}


class CollectTests(unittest.TestCase):
    def test_clean_strips_markup(self):
        self.assertEqual(collect.clean("<p>Hi &amp; <b>bye</b></p><script>x()</script>"), "Hi & bye")

    def test_feed_rejects_script_links_and_future_dates(self):
        feed = b"""<rss version="2.0"><channel>
        <item><title>bad</title><link>javascript:alert(1)</link></item>
        <item><title>ok</title><link>https://e.com/1</link>
        <pubDate>Fri, 01 Jan 2027 12:00:00 GMT</pubDate></item></channel></rss>"""
        got = collect.parse_feed(feed, SRC, NOW)
        self.assertEqual([i["title"] for i in got], ["ok"])
        self.assertEqual(got[0]["published"], NOW.isoformat(timespec="seconds"))

    def test_google_news_titles_lose_the_outlet(self):
        feed = b"""<rss version="2.0"><channel><item><title>Big - news - BBC</title>
        <link>https://e.com/1</link><description>x</description></item></channel></rss>"""
        got = collect.parse_feed(feed, {"name": "Google News World", "topic": "politics"}, NOW)
        self.assertEqual((got[0]["title"], got[0]["summary"]), ("Big - news", ""))

    def test_same_story_is_grouped_and_ranked_first(self):
        items = [item("Nintendo delays Zelda remake to spring", "A"),
                 item("Zelda remake delayed, Nintendo confirms", "B"),
                 item("Valve ships a Steam Deck update", "C")]
        collect.group_stories(items)
        collect.score_items(items, NOW)
        self.assertEqual(items[0]["story"], items[1]["story"])
        self.assertEqual([i["coverage"] for i in items], [2, 2, 1])
        self.assertGreater(items[0]["hot"], items[2]["hot"])

    def test_merge_keeps_first_seen_and_drops_old_and_removed(self):
        old = [item("one", hours=5, id="1"), item("stale", hours=200, id="2"), item("gone", "Z", id="3")]
        got = collect.merge(old, [item("one", hours=0, id="1")], [SRC], NOW, 4)
        self.assertEqual([i["id"] for i in got], ["1"])
        self.assertEqual(got[0]["published"], old[0]["published"])

    def test_x_trends(self):
        page = (b"<ol class=trend-card__list><li><span class=trend-name><a href='x' class=trend-link>"
                b"A &amp; B</a><span class=tweet-count data-count=1>27K</span></span></li></ol>")
        with mock.patch.object(collect, "fetch", return_value=page):
            self.assertEqual(collect.x_trends("us"), [
                {"title": "A & B", "note": "27K posts", "url": "https://x.com/search?q=A%20%26%20B"}])

    def test_briefing_reuse_and_failure(self):
        cfg = {"ai": {"hours_between_briefings": 6}, "topics": [], "taste": {"more": []}}
        recent = {"written": (NOW - timedelta(hours=1)).isoformat()}
        due = {"written": (NOW - timedelta(hours=7)).isoformat()}
        with mock.patch.dict("os.environ", {"ANTHROPIC_API_KEY": "test"}), \
                mock.patch.object(briefing, "write_briefing", side_effect=RuntimeError) as write:
            self.assertIs(briefing.get_briefing(cfg, [], {}, recent, NOW), recent)
            write.assert_not_called()
            self.assertIs(briefing.get_briefing(cfg, [], {}, due, NOW), due)
            write.assert_called_once()

    def test_briefing_request_and_reply(self):
        reply = SimpleNamespace(stop_reason="end_turn", content=[SimpleNamespace(
            type="text", text='{"overview": "o", "week": "w", "topics": [{"id": "games", "summary": "s"}, {"id": "zz", "summary": "?"}]}')])
        ai = {"model": "m", "effort": "low"}
        with mock.patch("anthropic.Anthropic") as client:
            client.return_value.beta.messages.create.return_value = reply
            got = briefing.write_briefing(ai, [{"id": "games"}], [], {"stories": []}, NOW)
            self.assertEqual((got["overview"], got["topics"]), ("o", {"games": "s"}))
            reply.stop_reason = "refusal"
            with self.assertRaises(RuntimeError):
                briefing.write_briefing(ai, [{"id": "games"}], [], {"stories": []}, NOW)

    def test_preview_image(self):
        page = b"""<meta content='http://e.com/a.jpg?x=1&amp;y=2' property='og:image'>
        <meta name="twitter:description" content="It's here">"""
        with mock.patch.object(collect, "fetch", return_value=page):
            self.assertEqual(collect.link_preview("https://e.com"), ("https://e.com/a.jpg?x=1&y=2", "It's here"))

    def test_week_remembers_stories_and_counts_trend_hours_once(self):
        sources = [{"name": n, "topic": "games"} for n in "AB"]
        items = [item("Nintendo delays Zelda remake to spring", "A", 30),
                 item("Zelda remake delayed, Nintendo confirms", "B", 1), item("Lonely story", "A")]
        collect.group_stories(items)
        collect.score_items(items, NOW)
        trends = [{"network": "x", "place": "US", "items": [{"title": "T", "url": "https://e.com"}]}]
        archive = week.update_archive({}, items, trends, sources, NOW)
        for later in (timedelta(minutes=30), timedelta(days=5)):  # the feeds have since moved on
            archive = week.update_archive(archive, [], trends, sources, NOW + later)
        got = week.rank_week(archive, [{"id": "games"}], NOW + timedelta(days=5))
        self.assertEqual([(s["coverage"], s["days"]) for s in got["stories"]], [(2, 2)])
        self.assertEqual(got["trends"][0]["items"][0]["hours"], 2)
        gone = week.update_archive(archive, [], [], sources, NOW + timedelta(days=13))
        self.assertEqual((gone["items"], gone["trends"]), ([], {}))

    def test_failed_history_download_stops_the_run(self):
        with mock.patch.dict("os.environ", {"PREVIOUS_URL": "https://e.com"}), \
                mock.patch.object(collect.time, "sleep"), \
                mock.patch.object(collect, "fetch", side_effect=OSError):
            with self.assertRaises(SystemExit):
                collect.previous("archive.json")

    def test_tune_files_by_subject_and_applies_taste(self):
        cfg = {"subject_words": {"ai": ["AI", "OpenAI"]}, "sources": [{"name": "B", "weight": 0.5}],
               "taste": {"more": [{"needs": ["AI"], "words": ["fake*"]}], "less": [{"words": ["ranked"]}]}}
        items = [item("AI caught faking data"), item("I said this with aim"), item("OpenAI ships", "B"),
                 item("Every Zelda, ranked"), item("A fake Zelda")]
        collect.tune(items, cfg)
        self.assertEqual([(i["topic"], i["boost"]) for i in items],
                         [("ai", 1.0), ("games", 1), ("ai", 0.5), ("games", 0.4), ("games", 1)])
        items[0]["title"] = "AI fakes data"
        collect.tune(items[:1], cfg)
        self.assertEqual(items[0]["boost"], 1.5)

    def test_sections_of_one_outlet_count_once(self):
        items = [item("Nintendo delays Zelda remake to spring", "BBC World"),
                 item("Nintendo delays Zelda remake to spring", "BBC Business")]
        collect.group_stories(items)
        collect.score_items(items, NOW)
        self.assertEqual(items[0]["coverage"], 1)

    def test_projects_are_screened_and_ranked_within_kind(self):
        when = NOW.isoformat()
        items = [projects.make("made", "Show HN", "a", "https://e.com/a", when, 10),
                 projects.make("made", "Show HN", "b", "https://e.com/b", when, 90),
                 projects.make("trending", "GitHub", "c", "https://e.com/c", when, 5000)]
        projects.rank(items, NOW)
        self.assertEqual([i["hot"] for i in items], [round(1 / 1.12, 4), 1.0, 1.0])
        for bad in ("codex jailbreak", "firecrawl adapted from a trending project", "GPT\u7834\u7532", "Uncensored edit"):
            self.assertTrue(projects.UNSAFE.search(bad), bad)

    def test_solo_needs_one_person(self):
        said = projects.make("made", "Show HN", "I built a game with AI", "https://e.com", "", 1)
        team = projects.make("made", "Show HN", "Our tool", "https://github.com/acme/tool", "", 1)
        self.assertTrue(projects.solo(said))
        with mock.patch.object(projects, "github", return_value=[{"login": "someone"}]):
            self.assertFalse(projects.solo(team))
        with mock.patch.object(projects, "github", return_value=[{"login": "Acme"}]):
            self.assertTrue(projects.solo(team))


class Upcoming(unittest.TestCase):
    def test_event_dates(self):
        day = datetime(2027, 1, 2).date()
        for text, want in (("02 January 2027", ("2027-01-02", "2027-01-02")), ("05 Feb 2027 - 06 Feb 2027", ("2027-02-05", "2027-02-06")),
                           ("Saturday 24 October 2026 to Wednesday 27 January 2027", ("2026-10-24", "2027-01-27")),
                           ("16 January, 2027 @2:30pm", ("2027-01-16", "2027-01-16")), ("Thursday 5 November", ("2027-11-05", "2027-11-05")),
                           ("28 December", ("2026-12-28", "2026-12-28")), ("31 February 2027", None), ("To be announced", None)):
            self.assertEqual(events.read_dates(text, day), want, text)

    def test_nights_are_joined_and_old_or_cancelled_ones_dropped(self):
        now = datetime(2027, 1, 5, 12, tzinfo=timezone.utc)
        night = lambda day, title="Club", **k: events.make("Hall", title, "https://e.com", day, **k)
        out = events.tidy([night("2027-01-04"), night("2027-01-11"), night("2027-01-18"), night("2027-01-09", "Off", info="Cancelled"),
                           night("2026-12-01", "Panto", end="2027-01-09"), night("2026-12-01", "Gone", end="2027-01-04")], now)
        self.assertEqual([(i["title"], i["start"], i["more"]) for i in out],
                         [("Panto", "2026-12-01", []), ("Club", "2027-01-11", ["2027-01-18"])])
        again = events.tidy(out, now + timedelta(days=7))  # reusing the last result moves on to the next night
        self.assertEqual([(i["title"], i["start"], i["more"]) for i in again], [("Club", "2027-01-18", [])])

    def test_tables_with_cells_across_rows(self):
        rows = releases.Tables('''<table class="wikitable"><tr><th>Opening</th><th>Day</th><th>Title</th></tr>
            <tr><th rowspan="3" aria-label="January">J A N</th><td rowspan="2"><b>8</b></td><td><a href="/wiki/A">A</a><sup>[1]</sup></td></tr>
            <tr><td>B</td></tr><tr><td>15</td><td>C</td></tr></table>''').rows
        self.assertEqual([(r[0]["label"], releases.text(r[1]), releases.text(r[2])) for r in rows[1:]],
                         [("January", "8", "A"), ("January", "8", "B"), ("January", "15", "C")])
        self.assertEqual(rows[1][2]["link"], "https://en.wikipedia.org/wiki/A")

    def test_releases_keep_the_first_date_and_drop_past_ones(self):
        make = lambda title, date, hype: {**releases.make("game", title, date, "", ""), "hype": hype}
        out = releases.rank([make("A", "2027-03-01", 5), make("A", "2027-02-01", 5), make("B", "2027-02-02", 0),
                             make("Old", "2026-12-01", 9)], datetime(2027, 1, 2, tzinfo=timezone.utc))
        self.assertEqual([(i["title"], i["date"], i["rank"], i["big"]) for i in out], [("A", "2027-02-01", 1, True), ("B", "2027-02-02", 2, False)])

    def test_sources_are_reused_for_hours_and_survive_failures(self):
        now = datetime(2027, 1, 2, tzinfo=timezone.utc)
        old = {"version": upcoming.VERSION, "read": now.isoformat(), "status": [{"name": "X", "ok": True}], "items": [{"from": "X"}, {"from": "Y"}]}
        job = mock.Mock(return_value=([], [{"name": "X", "ok": False}, {"name": "Y", "ok": True}]))
        self.assertEqual(len(upcoming.refresh(old, job, now + timedelta(hours=5))[0]), 2)
        job.assert_not_called()
        self.assertEqual(upcoming.refresh(old, job, now + timedelta(hours=7))[0], [{"from": "X"}])


if __name__ == "__main__":
    unittest.main()
