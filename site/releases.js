"use strict";
const PAGE = 60;
let items = [], kind = "all", limit = PAGE;

function render() {
  const terms = $("q").value.toLowerCase().split(/\s+/).filter(Boolean);
  const all = withFollowed(items, (i) => !!i.date);
  // Searching looks through everything; otherwise only the popular ones show unless you ask for all.
  const found = all.filter((i) => (kind === "mine" ? follows.has(i.id) : kind === "all" ? i.kind !== "episode" : i.kind === kind) &&
    (kind === "mine" || $("every").checked || terms.length || i.big || follows.has(i.id)) &&
    terms.every((t) => `${i.title} ${i.info}`.toLowerCase().includes(t)))
    .sort((a, b) => nextDay(a).localeCompare(nextDay(b)) || a.rank - b.rank);
  $("count").textContent = `${found.length} coming up`;
  const months = new Map();
  for (const i of found.slice(0, limit)) {
    const month = nextDay(i).slice(0, 7);
    months.set(month, [...(months.get(month) || []), i]);
  }
  $("months").replaceChildren(...(found.length ? [...months].map(([month, list]) => el("section", {},
    el("h2", {}, asDate(month + "-01").toLocaleDateString("en-GB", { month: "long", year: "numeric" })),
    el("ul", { className: "posters" }, ...list.map((i) => releaseCard(i, () => { if (kind === "mine") render(); })))))
    : [el("p", { className: "empty" }, kind === "mine" && !terms.length ? "Press Follow on anything and it will show here and on Home."
      : "Nothing matches. Try another kind or clear the search.")]));
  $("more").hidden = found.length <= limit;
}
const fresh = () => { limit = PAGE; render(); };

chipRow($("kinds"), { all: "Everything", ...RELEASE_KINDS, mine: "Following" }, kind, (id) => { kind = id; fresh(); });
for (const id of ["q", "every"]) $(id).addEventListener("input", fresh);
$("more").addEventListener("click", () => { limit += PAGE; render(); });
start((data) => { items = data.items; render(); }, "data/releases.json");
