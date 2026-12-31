"use strict";
// Charts come from TradingView's free widgets, so prices load in the page and nothing is collected.
// They sit in sandboxed frames; TradingView's logo and the credit link must stay.
const MARKETS = {
  "FOREXCOM:SPXUSD": "S&P 500", "NASDAQ:QQQ": "Nasdaq 100 (QQQ)", "AMEX:DIA": "Dow Jones (DIA)", "AMEX:VT": "World stocks (VT)",
  "NASDAQ:AAPL": "Apple", "NASDAQ:NVDA": "Nvidia", "NASDAQ:MSFT": "Microsoft", "NASDAQ:GOOGL": "Google", "NASDAQ:AMZN": "Amazon",
  "NASDAQ:META": "Meta", "NASDAQ:TSLA": "Tesla", "NASDAQ:AMD": "AMD", "NASDAQ:INTC": "Intel", "NASDAQ:NFLX": "Netflix",
  "NASDAQ:PLTR": "Palantir", "NASDAQ:COIN": "Coinbase", "NYSE:TSM": "TSMC", "NYSE:DIS": "Disney", "NYSE:NKE": "Nike",
  "NYSE:KO": "Coca-Cola", "NYSE:UBER": "Uber", "NYSE:SPOT": "Spotify", "NYSE:RBLX": "Roblox", "NYSE:GME": "GameStop",
  "NYSE:SONY": "Sony", "NASDAQ:EA": "Electronic Arts", "NASDAQ:TTWO": "Take-Two (GTA)", "NYSE:JPM": "JPMorgan",
  "COINBASE:BTCUSD": "Bitcoin", "COINBASE:ETHUSD": "Ethereum", "COINBASE:SOLUSD": "Solana",
  "TVC:GOLD": "Gold", "TVC:SILVER": "Silver", "TVC:USOIL": "Oil",
  "FX_IDC:USDDZD": "US dollar to dinar", "FX_IDC:EURDZD": "Euro to dinar", "FX_IDC:EURUSD": "Euro to US dollar",
};
const STARTER = ["FOREXCOM:SPXUSD", "NASDAQ:NVDA", "COINBASE:BTCUSD", "TVC:GOLD", "NASDAQ:AAPL", "NASDAQ:TSLA", "NASDAQ:QQQ", "FX_IDC:USDDZD"];
const validSymbol = (s) => typeof s === "string" && /^[A-Z0-9_]*:?[A-Z0-9._!]{1,20}$/.test(s);
const watchlist = () => store.get("watchlist", STARTER).filter(validSymbol);
const marketName = (symbol) => MARKETS[symbol] || symbol.split(":").pop();
const darkMode = matchMedia("(prefers-color-scheme: dark)");

function chartFrame(kind, symbol, options) {
  const settings = { symbol, width: "100%", height: "100%", autosize: true, ...options };
  settings[kind === "advanced-chart" ? "theme" : "colorTheme"] = darkMode.matches ? "dark" : "light";
  const frame = el("iframe", { title: `${marketName(symbol)} price chart`, loading: "lazy" });
  frame.setAttribute("sandbox", "allow-scripts allow-same-origin allow-popups allow-popups-to-escape-sandbox");
  frame.src = `https://www.tradingview-widget.com/embed-widget/${kind}/?locale=en#` + encodeURIComponent(JSON.stringify(settings));
  // The note sits behind the frame and shows until the chart covers it.
  return el("div", { className: "frame " + kind }, el("span", { className: "hint" }, "Loading chart…"), frame);
}
const miniChart = (symbol, dateRange) => chartFrame("mini-symbol-overview", symbol, { dateRange });
