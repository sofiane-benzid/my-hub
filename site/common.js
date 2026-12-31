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
  const failed = data.status.filter((s) => !s.ok).map((s) => s.name);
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
  return el("p", { className: "meta" }, `${i.source} · ${ago(i.published)}`,
    others ? el("span", { className: "cover" }, ` · +${others} more outlet${others > 1 ? "s" : ""}`) : "");
}
function weekMeta(i) {
  const parts = [];
  if (i.coverage > 1) parts.push(`${i.coverage} outlets`);
  if (i.days > 1) parts.push(`over ${i.days} days`);
  return el("p", { className: "meta" }, i.source, parts.length ? el("span", { className: "cover" }, " · " + parts.join(" ")) : "");
}
const topicNames = (data) => Object.fromEntries(data.topics.map((t) => [t.id, t.name]));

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

// Loads now, then checks for newer stories every 5 minutes and when you return to the tab.
function start(render) {
  let data = null, last = 0;
  async function load() {
    last = Date.now();
    try {
      const res = await fetch("data/news.json", { cache: "no-cache" });
      if (!res.ok) throw new Error(res.status);
      const next = await res.json();
      const changed = !data || next.generated !== data.generated;
      data = next;
      if (changed) render(data);
    } catch (e) {
      console.error(e);
      if (!data) { $("updated").textContent = "Couldn’t load the news. Reload to try again."; return; }
    }
    showUpdated(data);
  }
  load();
  setInterval(load, 5 * 60e3);
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden && Date.now() - last > 60e3) load();
  });
}
