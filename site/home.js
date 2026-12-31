"use strict";
let news;

// One entry per event, however many outlets ran it.
function stories(items) {
  const groups = new Map();
  for (const i of [...items].sort((a, b) => b.hot - a.hot)) {
    // Ranked by its hottest report, but shown using one that has a picture and a blurb.
    const shown = groups.get(i.story);
    const full = (x) => Boolean(x.image && x.summary);
    if (!shown || (!full(shown) && full(i))) groups.set(i.story, i);
  }
  return [...groups.values()];
}
function meta(i) {
  const others = i.coverage - 1;
  return el("p", { className: "meta" }, `${i.source} · ${ago(i.published)}`,
    others ? el("span", { className: "cover" }, ` · +${others} more outlet${others > 1 ? "s" : ""}`) : "");
}

function topicPrefs() {
  const hidden = new Set(store.get("hiddenTopics", []));
  const order = store.get("topicOrder", []);
  const rank = (t) => { const n = order.indexOf(t.id); return n < 0 ? 99 : n; };
  return { hidden, list: [...news.topics].sort((a, b) => rank(a) - rank(b)) };
}

function renderTrends() {
  const box = $("trends");
  box.replaceChildren(el("h2", {}, "Trending now"));
  const names = { x: "X (Twitter)", google: "Google searches", bluesky: "Bluesky" };
  for (const [key, name] of Object.entries(names)) {
    const places = news.trends.filter((t) => t.network === key);
    if (!places.length) continue;
    const picked = store.get("place:" + key, null);
    const list = el("ol");
    const buttons = places.map((p) => el("button", { type: "button", className: "chip" }, p.place));
    const show = (n) => {
      buttons.forEach((b, i) => b.setAttribute("aria-pressed", i === n));
      list.replaceChildren(...places[n].items.slice(0, 8).map((t) => el("li", { dir: "auto" }, outLink(t.url, t.title),
        t.note ? el("span", { className: "note" }, t.note) : "")));
    };
    buttons.forEach((b, i) => b.addEventListener("click", () => { store.set("place:" + key, places[i].place); show(i); }));
    show(Math.max(0, places.findIndex((t) => t.place === picked)));
    box.append(el("section", { className: "trend" }, el("h3", {}, name),
      places.length > 1 ? el("div", { className: "chips places" }, ...buttons) : "", list));
  }
  const subs = store.get("subreddits", news.subreddits);
  if (subs.length) {
    box.append(el("section", { className: "trend" }, el("h3", {}, "Reddit, today’s top posts"),
      el("div", { className: "chips" }, ...subs.map((s) =>
        outLink(`https://www.reddit.com/r/${encodeURIComponent(s)}/top/?t=day`, "r/" + s, { className: "chip" })))));
  }
}

function render() {
  const { hidden, list } = topicPrefs();
  const items = news.items.filter(notMuted()).filter((i) => !hidden.has(i.topic));
  const all = stories(items);
  // Lead with the biggest story several outlets ran in each topic, so one busy topic can't take over.
  // Then fill up to nine with other widely covered stories, and the hottest of the rest if needed.
  const wide = all.filter((i) => i.coverage > 1);
  const best = list.map((t) => wide.find((i) => i.topic === t.id)).filter(Boolean).sort((a, b) => b.hot - a.hot);
  const lead = [...new Set([...best, ...wide, ...all])].slice(0, 9);
  const names = Object.fromEntries(news.topics.map((t) => [t.id, t.name]));

  const b = news.briefing;
  $("overview").hidden = !b;
  if (b) $("overview").textContent = b.overview;
  $("top").replaceChildren(...lead.map((i, n) => {
    const pic = n === 0 && i.image ? el("img", { src: i.image, alt: "", className: "hero" }) : null;
    if (pic) pic.addEventListener("error", () => pic.remove());
    return el("li", {}, pic, el("p", { className: "tag t-" + i.topic }, names[i.topic]),
      storyLink(i), i.summary ? el("p", { className: "blurb", dir: "auto" }, i.summary) : "", meta(i));
  }));
  renderTrends();

  const used = new Set(lead.map((i) => i.id));
  $("topics").replaceChildren(...list.filter((t) => !hidden.has(t.id)).map((t) => {
    const picks = all.filter((i) => i.topic === t.id && !used.has(i.id)).slice(0, 5);
    const summary = b?.topics[t.id];
    return el("section", { className: "topic t-" + t.id },
      el("h2", {}, el("a", { href: "browse.html?topic=" + t.id }, t.name)),
      summary ? el("p", { className: "summary" }, summary) : "",
      picks.length ? el("ul", {}, ...picks.map((i, n) => el("li", {}, storyLink(i),
        !summary && n === 0 && i.summary ? el("p", { className: "blurb", dir: "auto" }, i.summary) : "", meta(i))))
        : el("p", { className: "meta" }, "Nothing new right now."),
      el("a", { className: "all", href: "browse.html?topic=" + t.id }, "Browse all"));
  }));
}

const words = (text) => [...new Set(text.split(/[,\n]/).map((s) => s.trim()).filter(Boolean))];

function renderSettings() {
  const { hidden, list } = topicPrefs();
  const move = (from, to) => {
    const ids = list.map((t) => t.id);
    ids.splice(to, 0, ids.splice(from, 1)[0]);
    store.set("topicOrder", ids);
    renderSettings();
    const row = $("set-topics").children[to].querySelectorAll("button");
    (to < from ? [row[0], row[1]] : [row[1], row[0]]).find((x) => !x.disabled).focus();
    render();
  };
  $("set-topics").replaceChildren(...list.map((t, n) => {
    const box = el("input", { type: "checkbox", checked: !hidden.has(t.id) });
    box.addEventListener("change", () => {
      box.checked ? hidden.delete(t.id) : hidden.add(t.id);
      store.set("hiddenTopics", [...hidden]);
      render();
    });
    const up = el("button", { type: "button", disabled: n === 0, "aria-label": `Move ${t.name} up` }, "↑");
    const down = el("button", { type: "button", disabled: n === list.length - 1, "aria-label": `Move ${t.name} down` }, "↓");
    up.addEventListener("click", () => move(n, n - 1));
    down.addEventListener("click", () => move(n, n + 1));
    return el("li", {}, el("label", {}, box, t.name), up, down);
  }));
  $("set-mute").value = store.get("mute", []).join(", ");
  $("set-subs").value = store.get("subreddits", news.subreddits).join(", ");
}

$("customize").addEventListener("click", () => {
  if (!news) return;
  renderSettings();
  $("settings").showModal();
});
$("set-mute").addEventListener("change", (e) => { store.set("mute", words(e.target.value.toLowerCase())); render(); });
$("set-subs").addEventListener("change", (e) => {
  store.set("subreddits", words(e.target.value).map((s) => s.replace(/^\/?r\//i, "")).filter((s) => /^\w+$/.test(s)));
  render();
});
$("set-reset").addEventListener("click", () => {
  for (const k of ["hiddenTopics", "topicOrder", "mute", "subreddits"]) store.set(k, null);
  renderSettings();
  render();
});

start((data) => { news = data; render(); });
