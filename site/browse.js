"use strict";
const PAGE = 50;
const DEFAULTS = { q: "", sort: "hot", age: "0", show: "all", topics: [], sources: [] };
let data, limit = PAGE;
const state = { ...DEFAULTS, ...store.get("browse", {}) };
const fromLink = new URLSearchParams(location.search).get("topic");
if (fromLink) Object.assign(state, DEFAULTS, { sort: state.sort, topics: [fromLink] });

const SORTS = {
  hot: (a, b) => b.hot - a.hot,
  new: (a, b) => b.published.localeCompare(a.published),
  old: (a, b) => a.published.localeCompare(b.published),
  coverage: (a, b) => b.coverage - a.coverage || a.story.localeCompare(b.story) || b.hot - a.hot,
  source: (a, b) => a.source.localeCompare(b.source) || b.published.localeCompare(a.published),
};

function matches() {
  // Saved stories stay available after they drop out of the feed.
  const pool = state.show === "saved" ? [...saved.values()] : data.items.filter(notMuted());
  const since = Number(state.age) ? new Date(Date.now() - state.age * 3600e3) : null;
  const terms = state.q.toLowerCase().split(/\s+/).filter(Boolean);
  return pool.filter((i) =>
    (!state.topics.length || state.topics.includes(i.topic)) &&
    (!state.sources.length || state.sources.includes(i.source)) &&
    (!since || new Date(i.published) >= since) &&
    (state.show !== "unread" || !read.has(i.id)) &&
    terms.every((t) => `${i.title} ${i.summary} ${i.source}`.toLowerCase().includes(t))
  ).sort(SORTS[state.sort] || SORTS.hot);
}

function row(i) {
  const names = Object.fromEntries(data.topics.map((t) => [t.id, t.name]));
  const pic = i.image ? el("img", { src: i.image, alt: "", loading: "lazy" }) : null;
  if (pic) pic.addEventListener("error", () => pic.remove());
  const save = el("button", { type: "button", className: "save" });
  const label = () => {
    save.textContent = saved.has(i.id) ? "Saved" : "Save";
    save.setAttribute("aria-pressed", saved.has(i.id));
    save.setAttribute("aria-label", `${save.textContent}: ${i.title}`);
  };
  label();
  save.addEventListener("click", () => { toggleSaved(i); label(); });
  return el("li", {}, el("div", { className: "body" }, storyLink(i),
    i.summary ? el("p", { className: "blurb", dir: "auto" }, i.summary) : "",
    el("p", { className: "meta" }, el("span", { className: "tag t-" + i.topic }, names[i.topic] || i.topic),
      `${i.source} · ${ago(i.published)}`,
      i.coverage > 1 ? el("span", { className: "cover" }, ` · ${i.coverage} outlets`) : "", save)), pic);
}

function chips(box, options, key) {
  box.replaceChildren(...options.map(([id, name]) => {
    const chip = el("button", { type: "button", className: "chip", "aria-pressed": state[key].includes(id) }, name);
    chip.addEventListener("click", () => {
      const on = !state[key].includes(id);
      state[key] = on ? [...state[key], id] : state[key].filter((x) => x !== id);
      chip.setAttribute("aria-pressed", on);
      changed();
    });
    return chip;
  }));
}

function renderList() {
  const found = matches();
  $("count").textContent = `${found.length} ${found.length === 1 ? "story" : "stories"}`;
  $("list").replaceChildren(...(found.length ? found.slice(0, limit).map(row)
    : [el("li", { className: "empty" }, state.show === "saved" ? "No saved stories match. Press Save on any story to keep it here."
      : "No stories match these filters.")]));
  $("more").hidden = found.length <= limit;
  $("source-label").textContent = state.sources.length ? `Sources (${state.sources.length} selected)` : "Sources (all)";
}
function changed() {
  limit = PAGE;
  store.set("browse", state);
  renderList();
}
function renderControls() {
  for (const k of ["q", "sort", "age", "show"]) $(k).value = state[k];
  chips($("topic-chips"), data.topics.map((t) => [t.id, t.name]), "topics");
  chips($("source-chips"), [...new Set(data.items.map((i) => i.source))].sort().map((s) => [s, s]), "sources");
}

for (const k of ["q", "sort", "age", "show"]) {
  $(k).addEventListener("input", (e) => { state[k] = e.target.value; if (data) changed(); });
}
$("clear").addEventListener("click", () => {
  Object.assign(state, DEFAULTS, { sort: state.sort });
  if (data) { renderControls(); changed(); }
});
$("more").addEventListener("click", () => { limit += PAGE; renderList(); });

start((d) => { data = d; renderControls(); renderList(); });
