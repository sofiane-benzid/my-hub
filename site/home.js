"use strict";
// Home shows a few highlights from each tab. A new tab gets its own section here and a line in TABS (common.js).
const drawStocks = () => {
  const list = watchlist().slice(0, 4);
  $("stocks").replaceChildren(...(list.length ? list.map((s) => el("li", {}, miniChart(s, store.get("chartRange", "1M"))))
    : [el("li", { className: "meta" }, "Your watchlist is empty. Add to it on the Stocks tab.")]));
};
drawStocks(); // kept out of start(), so new stories don't reload the charts
darkMode.addEventListener("change", drawStocks);

start((news) => {
  $("today").textContent = new Date().toLocaleDateString("en", { weekday: "long", month: "long", day: "numeric" });
  const names = topicNames(news);
  const [first, ...rest] = leadStories(news).lead;
  $("top").replaceChildren(...(first ? [card(first, names, meta(first)), ...rest.slice(0, 5).map((i) => topicRow(i, false, meta(i)))]
    : [el("li", { className: "meta" }, "Nothing new right now.")]));

  const places = news.trends.filter((t) => t.network === "x");
  const trend = places.find((t) => t.place === store.get("place:x", null)) || places[0];
  $("trending").hidden = !trend;
  if (trend) $("trend-chips").replaceChildren(...trend.items.slice(0, 8).map((t) => outLink(t.url, t.title, { className: "chip", dir: "auto" })));

  const builds = personalize(news.builds.filter(notMuted()).filter(disliked())).sort((a, b) => b.hot - a.hot);
  // One of each kind first, preferring ones with a picture.
  const kinds = Object.keys(BUILD_KINDS).map((k) => builds.find((i) => i.kind === k && i.image)).filter(Boolean);
  $("builds").replaceChildren(...[...new Set([...kinds, ...builds.filter((i) => i.image), ...builds])]
    .slice(0, 4).map((i) => buildCard(i, false)));

  // What you follow comes first, then the biggest new games, movies and anime in turn.
  const coming = withFollowed(news.releases, (i) => !!i.date).filter((i) => i.kind !== "episode" || follows.has(i.id));
  const byKind = ["game", "film", "anime"].map((k) => coming.filter((i) => i.kind === k && !follows.has(i.id)).sort((a, b) => a.rank - b.rank));
  const turns = [0, 1, 2, 3, 4, 5].flatMap((n) => byKind.map((list) => list[n])).filter(Boolean);
  const picked = [...coming.filter((i) => follows.has(i.id)), ...turns].slice(0, 6);
  $("releases").replaceChildren(...picked.sort((a, b) => nextDay(a).localeCompare(nextDay(b))).map((i) => releaseCard(i)));

  const on = withFollowed(news.events, (i) => !!i.start), mine = on.filter((i) => follows.has(i.id));
  const next = on.filter((i) => !follows.has(i.id) && !onNow(i) && i.kind !== "club").sort((a, b) => nextDay(a).localeCompare(nextDay(b)));
  const shown = [...mine, ...next].slice(0, 6);
  $("events").replaceChildren(...(shown.length ? shown.map((i) => eventRow(i, true)) : [el("li", { className: "meta" }, "Nothing listed for the next few days.")]));
});
