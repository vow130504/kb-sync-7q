# kb-sync — Help Center → Markdown → Gemini File Search

Scrapes a Zendesk Help Center, normalizes each article to clean Markdown, and delta-syncs it into a
**Google Gemini File Search store** used by a customer-support assistant. Runs daily as a Docker job, entirely on free tiers.

## Setup
```bash
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cp .env.sample .env      # Windows: copy .env.sample .env — add GEMINI_API_KEY (aistudio.google.com/apikey), never committed
```

## Run locally
```bash
python main.py --dry-run                    # scrape only → ./articles/*.md (no API key needed)
python main.py                              # scrape + delta upload → logs added/updated/skipped/deleted/deferred
python main.py --max-uploads 100            # quota guard: embed ≤100 docs this run, the rest goes in the next run
python scripts/ask.py "How do I add a YouTube video?"   # ask the assistant from the terminal
uvicorn web.app:app --reload                # chat UI → http://localhost:8000
pytest -q                                   # unit tests, no network or key needed
docker build -t kb-sync . && docker run --rm -e API_KEY=$GEMINI_API_KEY kb-sync main.py   # runs once, exits 0
```

## How it works
- **Scrape**: Zendesk `/api/v2/help_center/en-us/articles.json` (public, anonymous), paginated, retry + backoff on 429/5xx, drafts skipped.
- **Clean**: strip nav/scripts/vote/share widgets; iframes → video links; links to other articles → relative `<id>-<slug>.md`;
  other relative URLs and images → absolute; fenced code blocks keep their language; `Article URL:` at top and bottom.
- **Delta**: each document carries metadata `{article_id, content_hash, url}` (SHA-256 of the cleaned Markdown). The job lists
  the store and **adds** new, **updates** changed (new version uploaded before the old one is deleted), **skips** unchanged,
  **deletes** articles removed upstream (full scrapes only). No DB or volume: the store is the state.
  Safety: aborts if < 30 articles are scraped; an optional per-run upload budget defers the rest, which the next run picks up.
- **Chunking**: white-space chunker, 500 tokens / 100 overlap. A support article is a short step-by-step guide; ~500 tokens
  keeps one task per chunk (precise retrieval), the overlap keeps a step from being cut in half. Gemini doesn't report
  chunk counts, so they are **estimated** (≈4 chars/token) and logged.

## Assistant
System prompt verbatim from the brief + Gemini File Search tool. Citations come from Gemini's grounding metadata (the
retrieved documents' `url`), so they always point at the articles actually used. Models in `GEMINI_MODEL` are tried in
order: a busy (503) or rate-limited (429) model falls back to the next; auth errors (403) are surfaced, never hidden.

“How do I add a YouTube video?”:

![assistant screenshot](docs/screenshot.png)

## Daily job
GitHub Actions cron, 01:00 UTC, runs the same Docker image (free, public logs). The image runs unchanged on DigitalOcean/Railway/Render.
Logs: [all runs](https://github.com/vow130504/kb-sync-7q/actions/workflows/daily.yml) · [example run](https://github.com/vow130504/kb-sync-7q/actions/runs/49856464990) — each run page shows the JSON summary and the `last-run` artefact.

Re-run after the full sync (399 articles, nothing changed → nothing re-embedded):
```
{"scraped": 399, "added": 0, "updated": 0, "skipped": 399, "deleted": 0, "deferred": 0, "files_embedded": 0, "duration_s": 38.1}
```

## Trade-offs / next steps
- Testing with only 40 indexed articles made the bot cite unrelated docs when the right one was missing → the job syncs the full help center.
- Next: heading-aware chunking, multi-locale, alert on failed runs, an eval set of questions with expected articles.

*AI assistance: an AI assistant helped scaffold the code; endpoints and behaviour were verified against official docs and tested by hand.*