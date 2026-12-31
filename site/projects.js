"use strict";
const PAGE = 30;
const EXPLORE = [
  ["r/SideProject", "https://www.reddit.com/r/SideProject/top/?t=week"],
  ["r/vibecoding", "https://www.reddit.com/r/vibecoding/top/?t=week"],
  ["r/ClaudeAI", "https://www.reddit.com/r/ClaudeAI/top/?t=week"],
  ["r/InternetIsBeautiful", "https://www.reddit.com/r/InternetIsBeautiful/top/?t=week"],
  ["Show HN", "https://news.ycombinator.com/show"],
  ["GitHub trending", "https://github.com/trending?since=weekly"],
  ["TikTok: built with AI", "https://www.tiktok.com/search?q=" + encodeURIComponent("I built this with AI")],
  ["YouTube: built with AI", "https://www.youtube.com/results?search_query=" + encodeURIComponent("I built this app with AI")],
];
const KINDS = [["all", "Everything"], ...Object.entries(BUILD_KINDS)];
let items = [], kind = "all", limit = PAGE;

function render() {
  const terms = $("q").value.toLowerCase().split(/\s+/).filter(Boolean);
  const found = personalize(items.filter(notMuted()).filter(disliked())).filter((i) =>
    (kind === "all" || i.kind === kind) && (!$("solo").checked || i.solo) &&
    terms.every((t) => `${i.title} ${i.summary} ${i.by || ""}`.toLowerCase().includes(t)))
    .sort($("sort").value === "new" ? (a, b) => b.published.localeCompare(a.published) : (a, b) => b.hot - a.hot);
  $("count").textContent = `${found.length} ${found.length === 1 ? "project" : "projects"}`;
  $("grid").replaceChildren(...(found.length ? found.slice(0, limit).map((i) => buildCard(i, true))
    : [el("li", { className: "empty" }, "No projects match. Try another kind or clear the search.")]));
  $("more").hidden = found.length <= limit;
}
const fresh = () => { limit = PAGE; render(); };

$("kinds").append(...KINDS.map(([id, name]) => {
  const chip = el("button", { type: "button", className: "chip", "aria-pressed": id === kind }, name);
  chip.addEventListener("click", () => {
    kind = id;
    for (const c of $("kinds").children) c.setAttribute("aria-pressed", c === chip);
    fresh();
  });
  return chip;
}));
$("explore").append(...EXPLORE.map(([name, url]) => outLink(url, name, { className: "chip" })));
for (const id of ["q", "sort", "solo"]) $(id).addEventListener("input", fresh);
$("more").addEventListener("click", () => { limit += PAGE; render(); });

start((data) => { items = data.items; render(); }, "data/projects.json");
