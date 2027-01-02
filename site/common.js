"use strict";
const $ = (id) => document.getElementById(id);

// Everything from the feeds goes in as text, never as HTML.
function el(tag, props = {}, ...kids) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (k in node) node[k] = v; else node.setAttribute(k, v);
  }
  node.append(...kids.filter((k) => k !== null && k !== undefined && k !== ""));
  return node;
}

const store = {
  get(key, fallback) {
    try { return JSON.parse(localStorage.getItem("radar:" + key)) ?? fallback; } catch { return fallback; }
  },
  set(key, value) {
    try { localStorage.setItem("radar:" + key, JSON.stringify(value)); } catch { /* storage is off */ }
  },
};

const read = new Set(store.get("read", []));
const saved = new Map(store.get("saved", []).map((i) => [i.id, i]));

function markRead(id) {
  read.delete(id);
  read.add(id);
  store.set("read", [...read].slice(-3000));
}
function toggleSaved(item) {
  if (!saved.delete(item.id)) saved.set(item.id, item);
  store.set("saved", [...saved.values()]);
  return saved.has(item.id);
}

// What you marked More or Less, newest last.
const taste = new Map(store.get("taste", []).map((t) => [t.id, t]));
function rate(item, vote) {
  const same = taste.get(item.id)?.vote === vote;
  taste.delete(item.id);
  if (!same) {
    taste.set(item.id, { id: item.id, vote, title: item.title, source: item.source,
      outlet: outlet(item), topic: item.topic, story: item.story });
  }
  store.set("taste", [...taste.values()].slice(-500));
}
const outlet = (i) => i.outlet || i.source;
const FILLER = new Set(("about after again against been before being could does from have into just like make more most " +
  "over says said than that their them then there these they this those what when where which while will with would year your").split(" "));
const keywords = (title) => new Set(title.toLowerCase().match(/[\p{L}\p{N}]{4,}/gu)?.filter((w) => !FILLER.has(w)) || []);

// Adjusts how hot each story is using your votes: its topic, its source and the words it shares with them.
function personalize(items) {
  if (!taste.size) return items;
  const sums = { topic: {}, source: {}, word: {} };
  const add = (kind, key, vote) => { sums[kind][key] = (sums[kind][key] || 0) + vote; };
  for (const t of taste.values()) {
    add("topic", t.topic, t.vote);
    add("source", t.source, t.vote);
    for (const w of keywords(t.title)) add("word", w, t.vote);
  }
  const soft = (n, most) => most * Math.tanh((n || 0) / 4);
  return items.map((i) => {
    let words = 0;
    for (const w of keywords(i.title)) words += sums.word[w] || 0;
    const lean = soft(sums.topic[i.topic], 0.6) + soft(sums.source[i.source], 0.6) + soft(words * 1.5, 1.2);
    return { ...i, hot: i.hot * 2 ** lean };
  });
}
const disliked = () => {
  const stories = new Set([...taste.values()].filter((t) => t.vote < 0).map((t) => t.story));
  return (i) => !stories.has(i.story) && taste.get(i.id)?.vote !== -1;
};
function voteButtons(item) {
  const make = (vote, text) => {
    const b = el("button", { type: "button", className: "vote", "aria-label": `${text} like this: ${item.title}` }, text);
    b.addEventListener("click", () => { rate(item, vote); paint(); });
    return b;
  };
  const more = make(1, "More"), less = make(-1, "Less");
  const box = el("span", { className: "votes" }, more, less);
  const paint = () => {
    const vote = taste.get(item.id)?.vote;
    more.setAttribute("aria-pressed", vote === 1);
    less.setAttribute("aria-pressed", vote === -1);
    box.closest("li")?.classList.toggle("nope", vote === -1);
  };
  paint();
  return box;
}
// Reels can't be collected, so this opens TikTok's own search for the story.
function videoLink(item) {
  if (item.topic !== "viral") return "";
  const about = item.title.replace(/[^\p{L}\p{N}\s'-]/gu, " ").split(/\s+/).filter(Boolean).slice(0, 7).join(" ");
  return outLink("https://www.tiktok.com/search?q=" + encodeURIComponent(about), "Find on TikTok", { className: "videos" });
}

function ago(iso) {
  const min = Math.max(0, Math.round((Date.now() - new Date(iso)) / 60000));
  if (min < 1) return "just now";
  if (min < 60) return `${min}m ago`;
  if (min < 1440) return `${Math.round(min / 60)}h ago`;
  return `${Math.round(min / 1440)}d ago`;
}

function outLink(url, text, props = {}) {
  return el("a", { dir: "auto", href: /^https?:\/\//.test(url) ? url : "#", target: "_blank", rel: "noopener noreferrer", ...props }, text);
}
function storyLink(item) {
  const a = outLink(item.url, item.title, { className: "story" + (read.has(item.id) ? " read" : "") });
  const opened = () => { markRead(item.id); a.classList.add("read"); };
  a.addEventListener("click", opened);
  a.addEventListener("auxclick", (e) => { if (e.button === 1) opened(); });
  return a;
}

function notMuted() {
  const words = store.get("mute", []);
  return (i) => !words.some((w) => (i.title + " " + i.summary).toLowerCase().includes(w));
}

function showUpdated(data) {
  const failed = (data.status || []).filter((s) => !s.ok).map((s) => s.name);
  const stale = Date.now() - new Date(data.generated) > 3 * 3600e3;
  $("updated").textContent = `${stale ? "Out of date: last updated" : "Updated"} ${ago(data.generated)}` +
    (failed.length ? ` · ${failed.length} source${failed.length > 1 ? "s" : ""} down` : "");
  $("updated").title = failed.length ? "Not responding: " + failed.join(", ") : "";
  $("updated").classList.toggle("warn", stale);
}

// One entry per event, however many outlets ran it.
function stories(items) {
  const groups = new Map(), images = new Map();
  for (const i of [...items].sort((a, b) => b.hot - a.hot)) {
    if (i.image) images.set(i.story, [...(images.get(i.story) || []), i.image]);
    // Ranked by its hottest report, but shown using one that has a picture and a blurb.
    const shown = groups.get(i.story);
    const full = (x) => Boolean(x.image && x.summary);
    if (!shown || (!full(shown) && full(i))) groups.set(i.story, i);
  }
  return [...groups.values()].map((i) => ({ ...i, images: images.get(i.story) }));
}
function meta(i) {
  const others = i.coverage - 1;
  return el("p", { className: "meta" }, `${outlet(i)} · ${ago(i.published)}`,
    others ? el("span", { className: "cover" }, ` · +${others} more outlet${others > 1 ? "s" : ""}`) : "", videoLink(i), voteButtons(i));
}
function weekMeta(i) {
  const parts = [];
  if (i.coverage > 1) parts.push(`${i.coverage} outlets`);
  if (i.days > 1) parts.push(`over ${i.days} days`);
  return el("p", { className: "meta" }, outlet(i),
    parts.length ? el("span", { className: "cover" }, " · " + parts.join(" ")) : "", videoLink(i), voteButtons(i));
}
const weekStories = (data) => personalize(data.week.stories.filter(notMuted()).filter(disliked()))
  .sort((a, b) => b.hot - a.hot);
const topicNames = (data) => ({ builds: "Built with AI", ...Object.fromEntries(data.topics.map((t) => [t.id, t.name])) });

// The top stories in order, with at most `max` from any one topic until those run out.
function varied(list, count, max) {
  const per = {};
  const first = list.filter((i) => (per[i.topic] = (per[i.topic] || 0) + 1) <= max);
  return [...new Set([...first, ...list])].slice(0, count);
}

function picture(item, className) {
  if (!item.image) return null;
  const img = el("img", { src: item.image, alt: "", loading: "lazy", className });
  // Some sites block their pictures elsewhere; try another outlet's before giving up.
  const others = (item.images || []).filter((src) => src !== item.image);
  img.addEventListener("error", () => { others.length ? img.src = others.shift() : img.remove(); });
  return img;
}
function card(item, names, info, blurb = true) {
  return el("li", {}, picture(item, "photo"), el("p", { className: "tag t-" + item.topic }, names[item.topic]),
    storyLink(item), blurb && item.summary ? el("p", { className: "blurb", dir: "auto" }, item.summary) : "", info);
}
function topicRow(item, big, info) {
  const text = el("div", { className: "text" }, storyLink(item),
    big && item.summary ? el("p", { className: "blurb", dir: "auto" }, item.summary) : "", info);
  return el("li", { className: big ? "big" : "" }, ...(big ? [picture(item, "photo"), text] : [text, picture(item, "thumb")]));
}

const BUILD_KINDS = {
  made: "People’s projects", trending: "Trending on GitHub", try: "Try it now", launch: "New launches", story: "How they did it",
};
function buildCard(item, full) {
  const save = el("button", { type: "button", className: "vote" });
  const label = () => {
    save.textContent = saved.has(item.id) ? "Saved" : "Save";
    save.setAttribute("aria-pressed", saved.has(item.id));
    save.setAttribute("aria-label", `${save.textContent}: ${item.title}`);
  };
  label();
  save.addEventListener("click", () => { toggleSaved(item); label(); });
  const by = item.by ? `by ${item.by}` : outlet(item);
  return el("li", {}, picture(item, "photo"),
    el("p", { className: "tag t-builds" }, BUILD_KINDS[item.kind], item.solo ? el("span", { className: "solo" }, "Made by one person") : ""),
    storyLink(item), item.summary ? el("p", { className: "blurb", dir: "auto" }, item.summary) : "",
    el("p", { className: "meta" }, [by, item.stat, ago(item.published)].filter(Boolean).join(" · "),
      full && item.talk && item.talk !== item.url ? outLink(item.talk, "Discussion", { className: "videos" }) : "",
      full ? save : "", voteButtons(item)));
}

function topicPrefs(data) {
  const hidden = new Set(store.get("hiddenTopics", []));
  const order = store.get("topicOrder", []);
  const rank = (t) => { const n = order.indexOf(t.id); return n < 0 ? 99 : n; };
  return { hidden, list: [...data.topics].sort((a, b) => rank(a) - rank(b)) };
}
// Lead with the biggest story several outlets ran in each topic, so one busy topic can't take over.
// Then fill up to nine with other widely covered stories, and the hottest of the rest if needed.
function leadStories(data) {
  const { hidden, list } = topicPrefs(data);
  const visible = (i) => !hidden.has(i.topic);
  const all = stories(personalize(data.items.filter(notMuted()).filter(visible).filter(disliked())));
  const wide = all.filter((i) => i.coverage > 1);
  const best = list.map((t) => wide.find((i) => i.topic === t.id)).filter(Boolean).sort((a, b) => b.hot - a.hot);
  return { hidden, list, visible, all, lead: [...new Set([...best, ...wide, ...all])].slice(0, 9) };
}

// A paragraph stitched from the top headlines, for when there is no AI-written one.
function digest(list, names, opener, trend) {
  const link = (i) => {
    const a = storyLink(i);
    a.className = "";
    a.textContent = i.title.replace(/^\[[^\]]*\]\s*/, "").replace(/[.\s]+$/, "");
    return a;
  };
  const out = [];
  list.forEach((i, n) => {
    if (n) out.push(el("strong", {}, i.topic === list[n - 1].topic ? "Also" : names[i.topic]), ": ");
    else out.push(el("strong", {}, opener), ": ");
    const end = /[?!…]['’”"]?$/.test(i.title) ? " " : ". ";
    out.push(link(i), n === 0 && i.coverage > 1 ? `, covered by ${i.coverage} outlets. ` : end);
  });
  const tags = trend ? trend.items.slice(0, 3) : [];
  if (tags.length) {
    out.push(el("strong", {}, "Trending on X"), ": ");
    tags.forEach((t, n) => out.push(n ? ", " : "", outLink(t.url, t.title)));
    out.push(".");
  }
  return out;
}

// The hub's tabs. To add one, make its page and list it here.
const TABS = [
  { name: "Home", href: "index.html" },
  { name: "News", href: "news.html", pages: [["Summary", "news.html"], ["This week", "week.html"], ["Browse", "browse.html"]] },
  { name: "Releases", href: "releases.html" },
  { name: "Belfast", href: "events.html" },
  { name: "Stocks", href: "stocks.html" },
  { name: "AI projects", href: "projects.html" },
];
function drawTabs() {
  const here = document.body.dataset.page;
  const link = (name, href, current) => {
    const a = el("a", { href }, name);
    if (current) a.setAttribute("aria-current", href === here ? "page" : "true");
    return a;
  };
  for (const tab of TABS) {
    const open = tab.href === here || !!tab.pages?.some(([, href]) => href === here);
    $("tabs").append(link(tab.name, tab.href, open));
    if (open && tab.pages) $("pages").append(...tab.pages.map(([name, href]) => link(name, href, href === here)));
  }
}
drawTabs();

// Loads now, then checks for newer stories every 5 minutes and when you return to the tab.
function start(render, url = "data/news.json") {
  let data = null, last = 0;
  async function load() {
    last = Date.now();
    try {
      const res = await fetch(url, { cache: "no-cache" });
      if (!res.ok) throw new Error(res.status);
      const next = await res.json();
      const changed = !data || next.generated !== data.generated;
      data = next;
      if (changed) render(data);
    } catch (e) {
      console.error(e);
      if (!data) { $("updated").textContent = "Couldn’t load the latest. Reload to try again."; return; }
    }
    showUpdated(data);
  }
  load();
  setInterval(load, 5 * 60e3);
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden && Date.now() - last > 60e3) load();
  });
}
