import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "collector"))
import briefing
import collect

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
        cfg = {"ai": {"hours_between_briefings": 6}, "topics": []}
        recent = {"written": (NOW - timedelta(hours=1)).isoformat()}
        due = {"written": (NOW - timedelta(hours=7)).isoformat()}
        with mock.patch.dict("os.environ", {"ANTHROPIC_API_KEY": "test"}), \
                mock.patch.object(briefing, "write_briefing", side_effect=RuntimeError) as write:
            self.assertIs(briefing.get_briefing(cfg, [], recent, NOW), recent)
            write.assert_not_called()
            self.assertIs(briefing.get_briefing(cfg, [], due, NOW), due)
            write.assert_called_once()

    def test_briefing_request_and_reply(self):
        reply = SimpleNamespace(stop_reason="end_turn", content=[SimpleNamespace(
            type="text", text='{"overview": "o", "topics": [{"id": "games", "summary": "s"}, {"id": "zz", "summary": "?"}]}')])
        ai = {"model": "m", "effort": "low"}
        with mock.patch("anthropic.Anthropic") as client:
            client.return_value.beta.messages.create.return_value = reply
            got = briefing.write_briefing(ai, [{"id": "games"}], [], NOW)
            self.assertEqual((got["overview"], got["topics"]), ("o", {"games": "s"}))
            reply.stop_reason = "refusal"
            with self.assertRaises(RuntimeError):
                briefing.write_briefing(ai, [{"id": "games"}], [], NOW)


if __name__ == "__main__":
    unittest.main()
