# My Hub

A personal hub. GitHub Actions collects everything about twice an hour and publishes it with GitHub Pages.
Because GitHub's schedule is unreliable, each refresh also starts the next one after the wait set on the
`refresh-timer` environment (Settings > Environments). To stop it, disable **Refresh hub** on the Actions page.

- **Home** (`index.html`): a few highlights from each tab.
- **News** (`news.html`): the biggest stories, what's trending on X, Google and Bluesky, and each topic at a glance.
  - **This week** (`week.html`): what several outlets kept covering over the past 7 days, and what trended longest.
  - **Browse** (`browse.html`): every story, with search, sorting, filters and saving. Each one opens the original.
- **Releases** (`releases.html`): games, movies and anime with confirmed dates. Games and US movie dates come from Wikipedia's
  lists, anime from AniList. "Popular" means recent Wikipedia page views or AniList followers. Follows are saved per browser.
- **Belfast** (`events.html`): events read from the venues' own listings, one function per venue in `collector/events.py`.
  Releases and events are read every 6 hours, since they change slowly.
- **Stocks** (`stocks.html`): a watchlist with charts, plus money news. The list is saved per browser. Charts are
  TradingView widgets loaded by `charts.js`, which also holds the starter list and the names you can type.
- **AI projects** (`projects.html`): things people built with AI, from Show HN, GitHub, Hugging Face, Product Hunt and DEV.

## Add a tab

Make its page (copy `projects.html` for the header), list it in `TABS` in `site/common.js`, and give it a section on Home.
If it needs collected data, have `collector/collect.py` write a JSON file into `site/data`.

## Change the news it collects

Edit `config.json` and push. Any site with an RSS feed works:

    { "name": "Site name", "topic": "games", "url": "https://example.com/feed" }

`x_trends` and `google_trends` set the countries, and `skip_titles_with` drops stories by words in the title.

Topic order, hidden topics, muted words and subreddits can also be changed with **Customize** on the page. Those are saved per browser.

## Teach it your taste in news

**On the page:** press **More** or **Less** on any story. Similar ones move up or down in that browser.

**For everyone who opens the page:** edit `taste` in `config.json`. Stories matching `more` rank higher and `less` rank lower
(`*` stands for any ending). `subject_words` files stories by what they are about, whichever site they came from, and a
source's `weight` below 1 ranks it lower. **Customize > Copy my taste** gives you a summary to work from.

## AI-written summaries (optional)

Add a repository secret named `ANTHROPIC_API_KEY` (Settings > Secrets and variables > Actions).
The model and how often it writes are under `ai` in `config.json`. Without a key, the page shows top stories and their blurbs.

## Limits

- **TikTok and Instagram** don't allow collecting reels, so the page follows news coverage of what is going viral there.
- **Reddit** ended its public feeds in November 2026, so subreddits are links to their live top posts.
- **X** charges to read posts, so the page shows trending topics (from trends24.in) that open the X search.

## Run it locally

    python -m venv .venv
    .venv\Scripts\pip install -r requirements.txt
    .venv\Scripts\python collector/collect.py
    .venv\Scripts\python -m http.server 8123 --directory site
