# kb-sync — Help Center → Markdown → Gemini File Search

Scrapes a Zendesk Help Center, normalizes each article to clean Markdown, and delta-syncs it into a
**Google Gemini File Search store** used by a customer-support assistant. Runs once a day as a Docker job. Whole stack runs on free tiers.

## Setup
```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.sample .env        # add GEMINI_API_KEY (free key from aistudio.google.com/apikey, never committed)
```

## Run locally
```bash
python main.py --dry-run --limit 40   # scrape only → ./articles/*.md
python main.py                        # full scrape + delta upload → logs added/updated/skipped/deleted
pytest -q                             # 13 unit tests, no network or key needed
docker build -t kb-sync . && docker run --rm -e API_KEY=$GEMINI_API_KEY kb-sync main.py   # runs once, exits 0
uvicorn web.app:app --reload          # bonus chat UI → http://localhost:8000
```

## How it works
- **Scrape**: Zendesk `/api/v2/help_center/en-us/articles.json`, paginated, retry + backoff on 429/5xx, drafts skipped.
- **Clean**: strip nav/scripts/vote/share widgets; iframes → video links; links to other articles → relative `<id>-<slug>.md`;
  other relative URLs and images → absolute; fenced code blocks keep their language; `Article URL:` at top and bottom.
- **Delta**: each document carries custom metadata `{article_id, content_hash, url}` (SHA-256 of the cleaned Markdown).
  The job lists the store, then **adds** new, **updates** changed (new version uploaded first, old one deleted after),
  **skips** unchanged, **deletes** articles removed upstream. No DB or volume: the store is the state.
  Aborts if < 30 articles are scraped so an upstream outage can never wipe the store.
- **Chunking**: white-space chunker, 500 tokens / 100 overlap. A support article is a short step-by-step guide; ~500 tokens
  keeps one task per chunk (precise retrieval), the overlap keeps a step from being cut in half.
  Citations don't depend on chunk position: the article URL is in each document's metadata and is read back from
  Gemini's grounding metadata. Gemini doesn't report chunk counts, so they are **estimated** (≈4 chars/token) and logged.

## Daily job
GitHub Actions cron, 01:00 UTC, runs the same Docker image (free, public logs).
Logs: **[LINK TO ACTIONS RUNS]** · each run page shows the JSON summary and the `last-run` artefact.
```
[paste the summary of the latest run, e.g. {"scraped": 412, "added": 0, "updated": 3, "skipped": 409, "deleted": 0}]
```
The image runs unchanged on DigitalOcean/Railway/Render; GitHub Actions was chosen to keep the project free with public logs.

## Assistant
System prompt verbatim from the brief + Gemini File Search tool. “How do I add a YouTube video?”:

![assistant screenshot](docs/screenshot.png)

## Trade-offs / next steps
[2–3 lines, e.g. heading-aware chunking, multi-locale, alert on failed runs, eval set with expected articles]
