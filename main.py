"""Scrape the help center -> Markdown -> delta-upload to a Gemini File Search store.

Runs once and exits 0 on success (non-zero on failure), so it works as a cron job.
    python main.py                  # full sync
    python main.py --dry-run        # scrape + write Markdown only, no API calls
    python main.py --limit 40       # first N articles (fast local test)
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv

from kbsync.config import env_int
from kbsync.markdown import article_to_doc, filename_for
from kbsync.scraper import fetch_articles
from kbsync.sync import FileSearchSync, build_plan, cap_plan, estimate_chunks

log = logging.getLogger("kb-sync")


def parse_args(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--limit", type=int, default=env_int("ARTICLE_LIMIT", 0) or None)
    p.add_argument(
        "--max-uploads",
        type=int,
        default=env_int("MAX_UPLOADS_PER_RUN", 0) or None,
        help="embed at most N docs per run; the rest is deferred to the next run (quota guard)",
    )
    p.add_argument("--locale", default=os.getenv("LOCALE", "en-us"))
    p.add_argument("--out-dir", default=os.getenv("OUT_DIR", "articles"))
    p.add_argument("--artifact", default=os.getenv("ARTIFACT_PATH", "artifacts/last_run.json"))
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--min-articles", type=int, default=30, help="fail if fewer are scraped")
    return p.parse_args(argv)


def main(argv=None) -> int:
    load_dotenv()
    logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"), format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logging.getLogger("httpx2").setLevel(logging.WARNING)
    
    args = parse_args(argv)
    started = time.time()

    # 1. Scrape
    articles = list(fetch_articles(locale=args.locale, limit=args.limit))
    if len(articles) < min(args.min_articles, args.limit or args.min_articles):
        log.error("only %d articles scraped - aborting so we don't wipe the store", len(articles))
        return 2
    id_to_file = {str(a["id"]): filename_for(a) for a in articles}
    docs = [article_to_doc(a, id_to_file) for a in articles]

    # 2. Write Markdown
    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    for d in docs:
        (out / d.filename).write_text(d.markdown, encoding="utf-8")
    log.info("wrote %d markdown files to %s/", len(docs), out)

    summary = {
        "run_at": datetime.now(timezone.utc).isoformat(),
        "scraped": len(docs),
        "dry_run": args.dry_run,
    }

    # 3. Delta upload
    if args.dry_run:
        summary["estimated_chunks_total"] = sum(estimate_chunks(d.markdown) for d in docs)
    else:
        api_key = os.getenv("GEMINI_API_KEY") or os.getenv("API_KEY")
        if not api_key:
            log.error("set GEMINI_API_KEY (or API_KEY)")
            return 1
        from google import genai

        sync = FileSearchSync(genai.Client(api_key=api_key), store_name=os.getenv("FILE_SEARCH_STORE") or None)
        remote = sync.remote_index()
        # only delete remote articles when we did a full (unlimited) scrape
        plan = cap_plan(build_plan(docs, remote, allow_delete=args.limit is None), args.max_uploads)
        chunks = sync.apply(plan)
        summary.update(
            file_search_store=sync.store,
            added=len(plan.add),
            updated=len(plan.update),
            skipped=len(plan.skip),
            deleted=len(plan.delete),
            deferred=len(plan.deferred),
            files_embedded=len(plan.add) + len(plan.update),
            chunks_embedded_estimated=chunks,
            changed=[d.filename for d in plan.add] + [d.filename for d, _ in plan.update],
        )

    summary["duration_s"] = round(time.time() - started, 1)
    Path(args.artifact).parent.mkdir(parents=True, exist_ok=True)
    Path(args.artifact).write_text(json.dumps(summary, indent=2))
    log.info("SUMMARY %s", json.dumps({k: v for k, v in summary.items() if k != "changed"}))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        log.exception("sync failed")
        sys.exit(1)
