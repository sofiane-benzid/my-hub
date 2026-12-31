"use strict";
const cards = new Map(); // symbol -> its card, kept so that editing the list doesn't reload every chart
let range = store.get("chartRange", "1M"), shown = "";

function openChart(symbol) {
  shown = symbol;
  store.set("chart", symbol);
  $("chart-h").textContent = marketName(symbol);
  $("chart").replaceChildren(chartFrame("advanced-chart", symbol, { interval: "D", allow_symbol_change: false }));
  for (const [s, card] of cards) card.querySelector(".pick").setAttribute("aria-pressed", s === symbol);
}

function save(list) {
  store.set("watchlist", list);
  drawList();
}

function makeCard(symbol) {
  const name = marketName(symbol);
  const pick = el("button", { type: "button", className: "pick", title: "Open the big chart", "aria-pressed": symbol === shown }, name);
  pick.addEventListener("click", () => {
    openChart(symbol);
    $("chart-h").scrollIntoView({ block: "start" });
  });
  const earlier = el("button", { type: "button", className: "vote earlier", "aria-label": `Move ${name} earlier` }, "←");
  earlier.addEventListener("click", () => {
    const list = watchlist(), n = list.indexOf(symbol);
    list.splice(n - 1, 0, list.splice(n, 1)[0]);
    save(list);
    (earlier.disabled ? pick : earlier).focus();
  });
  const remove = el("button", { type: "button", className: "vote", "aria-label": `Remove ${name}` }, "Remove");
  remove.addEventListener("click", () => {
    save(watchlist().filter((s) => s !== symbol));
    $("add-status").textContent = `Removed ${name}.`;
    $("symbol").focus();
  });
  return el("li", {}, el("div", { className: "stock-head" }, pick, earlier, remove), miniChart(symbol, range));
}

function drawList() {
  const list = watchlist();
  for (const [s, card] of cards) if (!list.includes(s)) { card.remove(); cards.delete(s); }
  list.forEach((s, n) => {
    if (!cards.has(s)) cards.set(s, makeCard(s));
    const card = cards.get(s);
    card.style.order = n; // moving a frame in the page would reload it
    card.querySelector(".earlier").disabled = n === 0;
    if (!card.isConnected) $("stocks").append(card);
  });
  $("no-stocks").hidden = list.length > 0;
}

function redraw() {
  cards.clear();
  $("stocks").replaceChildren();
  drawList();
}

// Accepts a name from the suggestions ("Nvidia") or any TradingView symbol ("NVDA", "NYSE:KO").
function findSymbol(text) {
  const typed = text.trim();
  const same = (s) => s.toLowerCase() === typed.toLowerCase();
  const known = Object.keys(MARKETS).find((s) => same(MARKETS[s]) || same(s) || same(s.split(":")[1]));
  return known || (validSymbol(typed.toUpperCase()) ? typed.toUpperCase() : "");
}

$("names").append(...Object.entries(MARKETS).map(([s, name]) => el("option", { value: name }, s.split(":")[1])));
$("add").addEventListener("submit", (e) => {
  e.preventDefault();
  const symbol = findSymbol($("symbol").value), list = watchlist();
  if (!symbol) {
    $("add-status").textContent = "Type a name from the list or a ticker such as NVDA.";
    return;
  }
  if (!list.includes(symbol)) save([...list, symbol]);
  $("add-status").textContent = `${marketName(symbol)} is on your watchlist.`;
  $("symbol").value = "";
  openChart(symbol);
});
$("range").value = range;
$("range").addEventListener("change", (e) => { range = e.target.value; store.set("chartRange", range); redraw(); });
darkMode.addEventListener("change", () => { redraw(); openChart(shown); });

drawList();
const last = store.get("chart", "");
openChart(validSymbol(last) ? last : watchlist()[0] || STARTER[0]);

start((data) => {
  const money = stories(personalize(data.items.filter((i) => i.topic === "money").filter(notMuted()).filter(disliked())))
    .sort((a, b) => b.hot - a.hot).slice(0, 8);
  $("money").replaceChildren(...(money.length ? money.map((i) => topicRow(i, false, meta(i)))
    : [el("li", { className: "meta" }, "Nothing new right now.")]));
});
