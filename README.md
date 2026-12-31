# News Radar

A personal news page. GitHub Actions collects stories twice an hour and publishes them with GitHub Pages.

- **Summary** (`index.html`): the biggest stories, what's trending on X, Google and Bluesky, and each topic at a glance.
- **This week** (`week.html`): what several outlets kept covering over the past 7 days, and what trended longest.
- **Browse** (`browse.html`): every story, with search, sorting, filters and saving. Each one opens the original.

## Change what it collects

Edit `config.json` and push. Any site with an RSS feed works:

    { "name": "Site name", "topic": "games", "url": "https://example.com/feed" }

`x_trends` and `google_trends` set the countries, and `skip_titles_with` drops stories by words in the title.

Topic order, hidden topics, muted words and subreddits can also be changed with **Customize** on the page. Those are saved per browser.

## AI-written summaries (optional)

Add a repository secret named `ANTHROPIC_API_KEY` (Settings > Secrets and variables > Actions).
The model and how often it writes are under `ai` in `config.json`. Without a key, the page shows top stories and their blurbs.

## Limits

- **Reddit** ended its public feeds in November 2026, so subreddits are links to their live top posts.
- **X** charges to read posts, so the page shows trending topics (from trends24.in) that open the X search.

## Run it locally

    python -m venv .venv
    .venv\Scripts\pip install -r requirements.txt
    .venv\Scripts\python collector/collect.py
    .venv\Scripts\python -m http.server 8123 --directory site
