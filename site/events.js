"use strict";
const PAGE = 60;
const MORE = [
  ["Visit Belfast", "https://visitbelfast.com/whats-on/"], ["Songkick", "https://www.songkick.com/metro-areas/24523-uk-belfast"],
  ["Skiddle", "https://www.skiddle.com/whats-on/Belfast/"], ["Eventbrite", "https://www.eventbrite.co.uk/d/united-kingdom--belfast/events/"],
  ["Resident Advisor", "https://ra.co/events/uk/belfast"], ["Queen’s Film Theatre", "https://queensfilmtheatre.com/whats-on"],
  ["The MAC", "https://themaclive.com/whats-on"], ["r/Belfast", "https://www.reddit.com/r/Belfast/"],
];
let items = [], when = "all", kind = "all", limit = PAGE;

// First and last day of a "when" choice. The weekend is Friday to Sunday.
function range() {
  const now = today(), weekday = (asDate(now).getDay() + 6) % 7; // Monday is 0
  return { all: [now, "9999"], today: [now, now], weekend: [weekday > 4 ? now : addDays(now, 4 - weekday), addDays(now, 6 - weekday)],
    week: [now, addDays(now, 6)], month: [now, addDays(now, 30)], mine: [now, "9999"] }[when];
}

function render() {
  const terms = $("q").value.toLowerCase().split(/\s+/).filter(Boolean), venue = $("venue").value, [from, to] = range();
  const found = withFollowed(items, (i) => !!i.start)
    .filter((i) => (when !== "mine" || follows.has(i.id)) && (kind === "all" || i.kind === kind) && (!venue || i.from === venue) &&
      happens(i, from, to) && terms.every((t) => `${i.title} ${i.venue} ${i.info}`.toLowerCase().includes(t)))
    .map((i) => [onNow(i) ? today() + "~" : nextDay(i, from), i])
    .sort(([a, x], [b, y]) => a.localeCompare(b) || clock(x).localeCompare(clock(y)));
  $("count").textContent = `${found.length} event${found.length === 1 ? "" : "s"}`;
  const days = new Map();
  for (const [day, i] of found.slice(0, limit)) days.set(day, [...(days.get(day) || []), i]);
  const redraw = () => { if (when === "mine") render(); };
  $("days").replaceChildren(...(found.length ? [...days].map(([day, list]) => el("section", {},
    el("h2", {}, ...(day.endsWith("~") ? ["Running now"] : [longDay(day), el("span", { className: "soon" }, countdown(day))])),
    el("ul", { className: "list" }, ...list.map((i) => eventRow(i, false, redraw)))))
    : [el("p", { className: "empty" }, when === "mine" && !terms.length ? "Press Interested on an event and it will show here and on Home."
      : "Nothing matches. Try another day or clear the search.")]));
  $("more").hidden = found.length <= limit;
}
const fresh = () => { limit = PAGE; render(); };

chipRow($("whens"), { all: "Any time", today: "Today", weekend: "This weekend", week: "Next 7 days", month: "Next 30 days", mine: "My list" },
  when, (id) => { when = id; fresh(); });
chipRow($("kinds"), { all: "Everything", ...EVENT_KINDS }, kind, (id) => { kind = id; fresh(); });
for (const id of ["q", "venue"]) $(id).addEventListener("input", fresh);
$("more").addEventListener("click", () => { limit += PAGE; render(); });
$("links").append(...MORE.map(([name, url]) => outLink(url, name, { className: "chip" })));
start((data) => {
  items = data.items;
  const picked = $("venue").value;
  $("venue").replaceChildren(el("option", { value: "" }, "All venues"),
    ...[...new Set(items.map((i) => i.from))].sort().map((v) => el("option", { value: v }, v)));
  $("venue").value = picked;
  render();
}, "data/events.json");
