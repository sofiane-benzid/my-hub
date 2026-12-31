"use strict";

function renderWeek(data) {
  const week = data.week;
  const names = topicNames(data);
  const hidden = new Set(store.get("hiddenTopics", []));
  const all = week.stories.filter(notMuted()).filter((i) => !hidden.has(i.topic));
  const top = varied(all, 9, 2);
  const trends = week.trends.filter((t) => t.items.length);

  const date = (d) => new Date(d).toLocaleDateString(undefined, { month: "long", day: "numeric" });
  const partial = Date.now() - new Date(week.since) < 6.5 * 86400e3;
  $("range").textContent = partial
    ? `Still filling up. News Radar started remembering stories on ${date(week.since)}.`
    : `${date(week.since)} to ${date(data.generated)}`;

  $("overview").replaceChildren(...(data.briefing?.week ? [data.briefing.week]
    : digest(top, names, "The most talked-about story of the week", null)));
  $("top").replaceChildren(...top.map((i) => card(i, names, weekMeta(i))));

  const networks = { x: "X", google: "Google", bluesky: "Bluesky" };
  $("week-trends").replaceChildren(...trends.map((t) => el("section", { className: "trend" },
    el("h3", {}, networks[t.network] + (t.network === "bluesky" ? "" : ", " + t.place)),
    el("ol", {}, ...t.items.slice(0, 6).map((i) => el("li", { dir: "auto" }, outLink(i.url, i.title),
      i.hours > 1 ? el("span", { className: "note" }, `seen in ${i.hours} different hours`) : ""))))));

  const used = new Set(top.map((i) => i.id));
  $("topics").replaceChildren(...data.topics.filter((t) => !hidden.has(t.id)).map((t) => {
    const picks = all.filter((i) => i.topic === t.id && !used.has(i.id)).slice(0, 5);
    return picks.length ? el("section", { className: "topic t-" + t.id }, el("h2", {}, t.name),
      el("ul", {}, ...picks.map((i, n) => topicRow(i, n === 0, weekMeta(i))))) : null;
  }).filter(Boolean));
}

start(renderWeek);
