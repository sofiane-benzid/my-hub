"use strict";
// Shared by Releases, Events and Home: dates, countdowns and the things you follow.
const isoDay = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
const asDate = (day) => { const [y, m, d] = day.split("-").map(Number); return new Date(y, m - 1, d); };
const addDays = (day, n) => { const d = asDate(day); d.setDate(d.getDate() + n); return isoDay(d); };
const today = () => isoDay(new Date());

// The day something next happens: an episode's local day, or an event's next night.
function nextDay(i, from = today()) {
  if (i.at) return isoDay(new Date(i.at));
  if (i.date) return i.date;
  const start = i.start.slice(0, 10);
  return start >= from ? start : (i.more || []).find((d) => d >= from) || (i.end && i.end >= from ? from : start);
}
const isOver = (i) => i.at ? new Date(i.at) < Date.now() - 3600e3 : nextDay(i) < today();
const onNow = (i) => !!i.end && i.start.slice(0, 10) < today() && i.end >= today();
// Whether any of its dates fall between two days.
const happens = (i, from, to) => i.end && i.start.slice(0, 10) <= to && i.end >= from ||
  [i.start.slice(0, 10), ...(i.more || [])].some((d) => d >= from && d <= to);

const longDay = (day) => asDate(day).toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long",
  ...(day.slice(0, 4) !== today().slice(0, 4) && { year: "numeric" }) });
const shortDay = (day) => asDate(day).toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short",
  ...(day.slice(0, 4) !== today().slice(0, 4) && { year: "numeric" }) });
function countdown(day) {
  const n = Math.round((asDate(day) - asDate(today())) / 864e5);
  return n <= 0 ? "Today" : n === 1 ? "Tomorrow" : n < 60 ? `in ${n} days` : `in ${Math.round(n / 30.4)} months`;
}
const clock = (i) => i.at ? new Date(i.at).toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" }) : (i.start || "").slice(11, 16);

const follows = new Map(store.get("follow", []).map((i) => [i.id, i]));
function followButton(item, off, on, changed) {
  const b = el("button", { type: "button", className: "follow" });
  const paint = () => {
    const yes = follows.has(item.id);
    b.textContent = yes ? on : off;
    b.setAttribute("aria-pressed", yes);
    b.setAttribute("aria-label", `${b.textContent}: ${item.title}`);
  };
  b.addEventListener("click", () => {
    if (!follows.delete(item.id)) follows.set(item.id, item);
    store.set("follow", [...follows.values()]);
    paint();
    changed?.();
  });
  paint();
  return b;
}
// The latest copy of everything, with followed things first. Follows that left the lists keep their saved copy.
function withFollowed(items, mine) {
  const fresh = new Map(items.map((i) => [i.id, i]));
  const kept = [...follows.values()].filter(mine).map((i) => fresh.get(i.id) || i).filter((i) => !isOver(i));
  return [...new Set([...kept.sort((a, b) => nextDay(a).localeCompare(nextDay(b))), ...items.filter((i) => !isOver(i))])];
}

const RELEASE_KINDS = { game: "Games", film: "Movies", anime: "New anime", episode: "Anime episodes" };
const RELEASE_ONE = { game: "Game", film: "Movie", anime: "New anime", episode: "Episode" };
const RELEASE_TOPIC = { game: "games", film: "movies", anime: "anime", episode: "anime" };
function releaseCard(i, changed) {
  const day = nextDay(i);
  const trailer = "https://www.youtube.com/results?search_query=" + encodeURIComponent(
    `${i.title} ${i.kind === "film" ? "movie" : i.kind === "game" ? "game" : "anime"} trailer`);
  return el("li", {}, el("div", { className: "poster" }, el("span", { className: "hint" }, RELEASE_ONE[i.kind]), picture(i, "")),
    el("p", { className: "when" }, shortDay(day), el("span", { className: "soon" }, countdown(day))),
    outLink(i.url || trailer, i.title, { className: "story", title: i.summary }),
    el("p", { className: "meta" }, el("span", { className: "tag t-" + RELEASE_TOPIC[i.kind] }, RELEASE_ONE[i.kind]), " ", i.info),
    el("p", { className: "act" }, followButton(i, "Follow", "Following", changed), outLink(trailer, "Trailer", { className: "videos" })));
}

const EVENT_KINDS = { music: "Music", comedy: "Comedy", theatre: "Theatre", sport: "Sport", family: "Family", arts: "Arts & talks",
  club: "Club nights", film: "Film", other: "Other" };
const EVENT_TOPIC = { music: "music", comedy: "culture", theatre: "politics", sport: "sports", family: "games", arts: "tech",
  club: "viral", film: "movies", other: "other" };
function eventRow(i, showDay, changed) {
  const later = (i.more || []).filter((d) => d > nextDay(i));
  const when = [showDay ? shortDay(nextDay(i)) : "", clock(i), i.end && i.end > today() ? `until ${shortDay(i.end)}` : ""].filter(Boolean).join(", ");
  return el("li", {}, el("div", { className: "body" }, outLink(i.url, i.title, { className: "story" }),
    el("p", { className: "meta" }, el("span", { className: "tag t-" + EVENT_TOPIC[i.kind] }, EVENT_KINDS[i.kind]),
      [i.venue, when, i.info].filter(Boolean).join(" · "),
      later.length ? el("span", { className: "cover" }, ` · ${later.length} more date${later.length > 1 ? "s" : ""}, next ${shortDay(later[0])}`) : ""),
    followButton(i, "Interested", "On my list", changed)), picture(i, ""));
}

// Draws a row of filter buttons where one is always on.
function chipRow(box, options, picked, choose) {
  box.append(...Object.entries(options).map(([id, name]) => {
    const chip = el("button", { type: "button", className: "chip", "aria-pressed": id === picked }, name);
    chip.addEventListener("click", () => {
      for (const c of box.children) c.setAttribute("aria-pressed", c === chip);
      choose(id);
    });
    return chip;
  }));
}
