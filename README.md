# Business Directory Scraper

Scrapes business listings (name, category, city, address, phone, email, website)
from iranilink.co.uk/directory and londoniha.com/listings into a local SQLite
database, with a web UI to browse, search, edit, export to CSV, and re-scrape.

## Setup

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

## Scrape

```bash
cd scraper
python3 run_all.py                       # both sites, full run
python3 run_all.py --source iranilink    # one site only
python3 run_all.py --limit 20            # quick test run
```

Data is upserted into `data/businesses.db`, keyed by listing URL — re-running
is safe and refreshes existing rows rather than duplicating them.

Both scrapers rate-limit themselves (~1.2-1.5s between requests) and identify
themselves with a descriptive User-Agent, in line with both sites' robots.txt
(which allow generic crawlers but block AI-training bots).

## Web app

```bash
cd webapp
python3 app.py
```

Open http://127.0.0.1:5050. From there you can:
- Search/filter by city, source, or category
- Click any cell to edit it inline (saved on blur)
- **Export CSV** — downloads the currently filtered view
- **Refresh from source** — re-runs the scraper in the background and live-tails progress

## Notes

- Not every listing publishes an email or phone — that reflects what the
  source sites publish, not a scraper bug.
- `scraper/db.py` is the schema/data-access layer shared by the scrapers and
  the web app.
