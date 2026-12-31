"use strict";
let news;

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
  const visible = (i) => !hidden.has(i.topic);
  const all = stories(personalize(news.items.filter(notMuted()).filter(visible).filter(disliked())));
  // Lead with the biggest story several outlets ran in each topic, so one busy topic can't take over.
  // Then fill up to nine with other widely covered stories, and the hottest of the rest if needed.
  const wide = all.filter((i) => i.coverage > 1);
  const best = list.map((t) => wide.find((i) => i.topic === t.id)).filter(Boolean).sort((a, b) => b.hot - a.hot);
  const lead = [...new Set([...best, ...wide, ...all])].slice(0, 9);
  const names = topicNames(news);

  const b = news.briefing;
  const onX = news.trends.find((t) => t.network === "x");
  $("overview").replaceChildren(...(b ? [b.overview] : digest(lead, names, "The biggest story right now", onX)));
  $("top").replaceChildren(...lead.map((i) => card(i, names, meta(i))));

  const builds = personalize(news.builds.filter(notMuted()).filter(disliked())).sort((a, b) => b.hot - a.hot);
  // One of each kind first, preferring ones with a picture.
  const kinds = Object.keys(BUILD_KINDS).map((k) => builds.find((i) => i.kind === k && i.image)).filter(Boolean);
  const picks = [...new Set([...kinds, ...builds.filter((i) => i.image), ...builds])].slice(0, 6);
  $("builds").hidden = !picks.length;
  $("builds-top").replaceChildren(...picks.map((i) => buildCard(i, false)));

  const week = varied(weekStories(news).filter(visible), 4, 1);
  $("week").hidden = !week.length;
  $("week-top").replaceChildren(...week.map((i) => card(i, names, weekMeta(i), false)));
  renderTrends();

  const used = new Set(lead.map((i) => i.id));
  $("topics").replaceChildren(...list.filter((t) => !hidden.has(t.id)).map((t) => {
    const picks = all.filter((i) => i.topic === t.id && !used.has(i.id)).slice(0, 5);
    // Open with a story that has a picture when one of the top five does.
    const first = picks.findIndex((i) => i.image);
    if (first > 0) picks.unshift(...picks.splice(first, 1));
    const summary = b?.topics[t.id];
    return el("section", { className: "topic t-" + t.id },
      el("h2", {}, el("a", { href: "browse.html?topic=" + t.id }, t.name)),
      summary ? el("p", { className: "summary" }, summary) : "",
      picks.length ? el("ul", {}, ...picks.map((i, n) => topicRow(i, n === 0, meta(i))))
        : el("p", { className: "meta" }, "Nothing new right now."),
      el("a", { className: "all", href: "browse.html?topic=" + t.id }, "Browse all"));
  }));
}

const words = (text) => [...new Set(text.split(/[,\n]/).map((s) => s.trim()).filter(Boolean))];

function renderTaste() {
  const votes = [...taste.values()], up = votes.filter((t) => t.vote > 0).length;
  $("taste-count").textContent = votes.length
    ? `You marked ${up} More and ${votes.length - up} Less. Similar stories move up or down.`
    : "Press More or Less on stories. Similar ones move up or down.";
  $("taste-copy").disabled = $("taste-forget").disabled = !votes.length;
}
function tasteText() {
  const names = topicNames(news);
  const list = (vote) => [...taste.values()].filter((t) => t.vote === vote)
    .map((t) => `- ${t.title} (${names[t.topic] || t.topic}, ${t.outlet})`).join("\n") || "- none yet";
  return `My News Radar taste. Please tune config.json to match.\n\nMore like:\n${list(1)}\n\nLess like:\n${list(-1)}` +
    `\n\nMuted words: ${store.get("mute", []).join(", ") || "none"}\nHidden topics: ${store.get("hiddenTopics", []).join(", ") || "none"}`;
}
$("taste-copy").addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText(tasteText());
    $("taste-count").textContent = "Copied. Paste it to Claude to tune what gets collected.";
  } catch {
    $("taste-count").textContent = "Your browser blocked copying. Allow clipboard access and try again.";
  }
});
$("taste-forget").addEventListener("click", () => {
  taste.clear();
  store.set("taste", []);
  renderTaste();
  render();
});

function renderSettings() {
  renderTaste();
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
