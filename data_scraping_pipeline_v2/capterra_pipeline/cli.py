"""
Commands
  init    load categories + persist the scheduling parameters
  run     execute the whole pipeline in-process (no Redis/Celery needed)
  start   enable scraping and queue the Celery job
  stop    pause new page claims after current pages finish
  refresh placeholder for future refresh implementation
  status  progress per category + batch history
  export  write _index.csv per category
"""
from __future__ import annotations

import argparse
import csv
import logging
import time
from contextlib import closing
from pathlib import Path

from .bootstrap import build_orchestrator, build_repository
from .config import Settings
from .domain.errors import BlockedError
from .infra.dispatch import InlineDispatcher
from .infra.fetcher import PlaywrightFetcher
from .infra.storage import MarkdownStore
from .services.crawl_scheduler import CrawlScheduler


def cmd_init(a, s: Settings):
    path = Path(a.categories)
    with path.open(encoding="utf-8-sig", newline="") as source:
        if path.suffix.lower() == ".csv":
            reader = csv.DictReader(source)
            if "url" not in (reader.fieldnames or []):
                raise SystemExit(f"{path} needs a column named 'url'")
            urls = []
            for row in reader:
                url = (row["url"] or "").strip()
                if not url.startswith(("https://", "http://")):
                    raise SystemExit(f"Invalid category URL on line {reader.line_num} of {path}")
                urls.append(url)
        else:
            urls = [line.strip() for line in source if line.strip().startswith("http")]
    if not urls:
        raise SystemExit(f"No category URLs found in {path}")
    repo = build_repository(s)
    added = repo.add_categories(urls)
    repo.set_meta("batch_size", a.batch_size)
    repo.set_meta("pages_per_window", a.pages_per_window)
    print(f"{added} new categories ({len(urls)} in file). "
          f"batch_size={a.batch_size}, pages_per_window={a.pages_per_window}")


def cmd_run(a, s: Settings):
    if s.page_injection:
        from .services.parallel_runner import run_workers
        run_workers(s, watch=a.cmd == "watch")
        cmd_status(a, s)
        return
    if a.cmd == "watch":
        raise SystemExit("watch requires page injection")
    disp = InlineDispatcher(max_retries=s.max_retries, backoff_base=s.retry_backoff_base,
                            stop_on_block=s.category_tabs or s.page_injection)
    with closing(PlaywrightFetcher(s)) as fetcher:
        orch = build_orchestrator(s, disp, fetcher=fetcher)
        disp.bind(orch)
        orch.recover()
        try:
            disp.drain()
        except BlockedError as exc:
            raise SystemExit(f"Category run paused. {exc}. Saved progress is available to resume.") from None
    cmd_status(a, s)


def cmd_start(a, s: Settings):
    from .tasks import recover
    source = Path(__file__).resolve().parents[1] / "capterra_category_links.csv"
    cmd_init(argparse.Namespace(categories=source, batch_size=s.batch_size,
                                pages_per_window=s.pages_per_window), s)
    repo = build_repository(s)
    repo.set_meta("scraping_enabled", "on")
    try:
        recover.delay()
    except Exception as exc:
        repo.set_meta("scraping_enabled", "off")
        raise SystemExit(f"Could not queue scraping. Check Redis and the Celery worker/Beat services. {exc}") from None
    print("Scraping queued with Celery. Redis, the Celery worker, and Beat must be running.")


def cmd_stop(a, s: Settings):
    build_repository(s).set_meta("scraping_enabled", "off")
    print("Scraping paused. Pages already in progress will finish and be saved.")


def cmd_refresh(a, s: Settings):
    print("Refresh is a placeholder and does not run yet.")


def cmd_status(a, s: Settings):
    repo = build_repository(s)
    if s.page_injection:
        print("category | category id | kind | status | retrieved/total | next sweep page | retry/failed pages | last page UTC")
        for row in repo.schedule_status():
            print(f"{row['slug']} | {row['id'] or '-'} | {row['kind'] or 'INITIAL'} | "
                  f"{row['status'] or 'QUEUED'} | {row['done']}/{row['total_pages'] or '?'} | "
                  f"{row['next_page'] or '-'} | {row['gaps'] or '-'} | "
                  f"{row['last_page_scrape'] or '-'}")
        pause = repo.get_meta("crawl_pause_until")
        if pause:
            print(f"Most recent site cooldown until {pause}")
        return
    print(f"{'#':>2} {'category':38} {'status':9} {'next':>4} {'pages':>5} {'done':>5} {'pend':>5} {'fail':>5} last successful page (UTC)")
    for r in repo.progress():
        print(f"{r['position']:>2} {r['slug'][:38]:38} {r['status']:9} {r['next_page']:>4} "
              f"{r['total_pages'] or '?':>5} {r['done']:>5} {r['pending']:>5} {r['failed']:>5} {r['last_page_scrape'] or '-'}")
    hist = repo.batch_history()
    if hist:
        print("\nbatch history")
        cur = None
        for h in hist:
            if h["batch"] != cur:
                cur = h["batch"]
                print(f"  batch {cur} [{h['status']}]")
            print(f"     {h['slug'][:36]:36} pages {h['start_page']}-{h['end_page']}  {h['item_status']}")


def cmd_export(a, s: Settings):
    repo, store = build_repository(s), MarkdownStore(s.output_dir)
    for c in repo.list_categories():
        print(store.write_index(c, repo.products_of(c.id)))


def cmd_pages(a, s: Settings):
    for row in build_repository(s).page_history():
        print(f"{row['slug']} pass={row['pass_id'] or '-'} page={row['page']} attempt={row['id']} {row['status']} "
              f"started={row['started_at']} finished={row['finished_at'] or '-'} "
              f"found={row['discovered']} saved={row['saved']} {row['error'] or ''}")


def main(argv=None):
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    p = argparse.ArgumentParser(prog="capterra_pipeline")
    sub = p.add_subparsers(dest="cmd", required=True)
    i = sub.add_parser("init")
    i.add_argument("--categories", default="capterra_category_links.csv")
    i.add_argument("--batch-size", type=int, default=2)
    i.add_argument("--pages-per-window", type=int, default=3)
    for name in ("run", "watch", "start", "stop", "status", "export", "pages"):
        sub.add_parser(name)
    sub.add_parser("refresh", help="refresh placeholder for future implementation")
    sub.add_parser("retry-pass").add_argument("pass_id", type=int)
    sub.add_parser("retry-category").add_argument("category_id", type=int)
    a = p.parse_args(argv)
    if a.cmd == "retry-category":
        settings = Settings.from_env()
        if not settings.database_url:
            p.error("retry-category requires PostgreSQL; configure DATABASE_URL")
        try:
            build_repository(settings).retry_partial(a.category_id)
        except ValueError as exc:
            p.error(str(exc))
        return
    if a.cmd == "retry-pass":
        try:
            settings = Settings.from_env()
            CrawlScheduler(settings, None).retry_partial(a.pass_id)
        except ValueError as exc:
            p.error(str(exc))
        return
    {"init": cmd_init, "run": cmd_run, "watch": cmd_run, "start": cmd_start, "stop": cmd_stop,
     "refresh": cmd_refresh,
     "status": cmd_status, "export": cmd_export, "pages": cmd_pages}[a.cmd](a, Settings.from_env())


if __name__ == "__main__":
    main()
