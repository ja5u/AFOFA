# Capterra round-robin pipeline

The scheduler opens an initial pass for each category. Page 1 supplies the page count when the site advertises it. It sweeps the same page number across categories and runs up to CATEGORY_CONCURRENCY category pages at once (default 5). Refresh is currently a placeholder and the scheduler does not open refresh passes.

Isolated page errors enter a retry queue. Pending first attempts take priority over due retries, so the page-number sweep proceeds across categories before retry work. An exhausted retry budget leaves a partial pass and its missing page numbers visible. A site block sets a shared cooldown; workers stop claiming new pages until that cooldown expires. Pages already in flight finish and are recorded.

### Category pages and recovery

The main runner opens each scheduled category listing page and identifies its product links.
One JavaScript injection per listing page fetches product URLs in the category tab. Product fetching remains sequential by default and can be configured with PRODUCT_CONCURRENCY.
The extractor reads the product HTML and the serialized data that supplies the integrations and audience charts.

For the PostgreSQL pipeline, each fetched page is first staged as one non-expiring batch in Redis database 2. The worker upserts that batch and the page checkpoint in one PostgreSQL transaction, then deletes the Redis stage after commit. Replays are idempotent, so a worker restart between the commit and Redis cleanup is safe. Configure Redis persistence (AOF recommended) and a persistent volume; staged batches have no TTL. Set `STAGING_URL` to change the staging connection. The legacy SQLite path continues to write per-product JSON files under `output/`.

PostgreSQL stores product JSON in `products.product_details` (`JSONB`), category membership, page progress and attempt history. Redis is used both as the Celery broker and as a separate page-payload staging store. The Windows `scraper.cmd` defaults to the local Docker database URL below; an existing `DATABASE_URL` overrides it. The schema is initialized automatically when the pipeline starts. Direct Python commands with no `DATABASE_URL` keep the legacy SQLite backend for local compatibility.

After a PostgreSQL page transaction commits, the scraper queues one feature-embedding job per saved product on the Redis `embeddings` queue. The Django worker reads the committed product JSON and stores description vectors in `product_feature_embeddings`. The embedding worker runs separately from the scraper worker so model inference does not hold up category scraping. Start it from `../allforoneforall/backend` with `.\.venv\Scripts\python.exe -m celery -A config worker --pool=solo --queues=embeddings --loglevel=INFO`. It uses the configured `EMBEDDING_MODEL`; the first start downloads the local model into `backend/.model-cache` (override with `EMBEDDING_CACHE_DIR`). To queue a backfill for products already in PostgreSQL, run `python manage.py enqueue_feature_embeddings` from the backend directory.
`python -m capterra_pipeline pages` shows attempts with page numbers, timestamps, counts and errors.
On a reported partial failure the worker saves finished products. A retry skips their IDs.
On process termination during an injection, its outstanding page can be fetched again. Previously completed pages remain checkpointed.

The default sample command runs the same extraction in its own timestamped output directory and database.
A limited sample is marked `SAMPLED`. Use `PAGE_INJECTION=0` for the legacy main pipeline or
`--legacy-product-pages` for the previous sample runner.

## Run

From PowerShell in this project folder, use these controls after installing dependencies:

```powershell
.\scraper.cmd start
.\scraper.cmd stop
.\scraper.cmd refresh
```

Start reloads the category CSV, enables initial collection, and queues a Celery job. Stop disables new page claims. Pages already in flight finish and are saved. The refresh command is a no-op placeholder. Set CATEGORY_CONCURRENCY to change the maximum parallel category pages. Redis, one Celery worker, and one Celery Beat process must be running for queued work and retry checks to execute.

```bash
python -m pip install -r requirements.txt
python -m camoufox fetch

celery -A capterra_pipeline.tasks worker --pool=solo -l info
celery -A capterra_pipeline.tasks beat -l info
```

Keep the Celery worker and Beat running as server services. Use `start` and `stop` to control scraping. The foreground `run` and `watch` commands remain available for local manual runs.

For Celery worker and Beat, set `$env:DATABASE_URL = 'postgresql://postgres@127.0.0.1:5433/capterra_pipeline'` before starting them. The local Docker database listens on loopback and uses trust authentication; use a password-protected PostgreSQL URL for deployed environments.

```bash
python -m capterra_pipeline status
python -m capterra_pipeline pages
python -m capterra_pipeline retry-pass 42
python -m capterra_pipeline retry-category 12
```

`retry-pass` reopens failed pages of a legacy SQLite pass. With PostgreSQL, `retry-category` takes a category ID and reopens its terminal failed pages. Successful pages keep their checkpoints. `CATEGORY_CONCURRENCY`, `PRODUCT_CONCURRENCY`, `MAX_RETRIES`, `RETRY_BACKOFF_BASE`, `SITE_COOLDOWN_SECONDS` and `SCHEDULER_POLL_SECONDS` are configurable. Dates in the database and CLI are UTC.

## Tests
`pytest -q` - tests for the current JSON pipeline: listing-page injection, response and redirect handling,
JSON persistence and page checkpoints, partial failures, resume, parallel workers, block cooldowns, and start/stop controls.

`cd tests/functional/js && npm install && npm test` - browser-side extraction tests against a saved product-page fixture,
including category-page parallel fetches, pricing, named features, integrations, support flags, pros and cons,
and chart layouts including the 72 / 86 / 86 regression.

`tests/functional/` contains pipeline behavior tests. The AllForOneForAll web application and its `tests/ai/` evaluation suites live separately in `../allforoneforall/`.

## Local data folders
`data/` holds the local database and Celery Beat schedule state; `logs/` holds worker and scheduler logs; `output/` holds legacy SQLite JSON artifacts. PostgreSQL product details are stored in `products.product_details`; pending PostgreSQL page batches live in Redis until the database commit is confirmed. New `run_sample.py` artifacts go under `sample_output/runs/`; older run folders are grouped under `sample_output/archive/`.

## Scaling notes
* New site / category source: implement `Fetcher` or a new parser; the orchestrator is untouched.
* PostgreSQL: configure `DATABASE_URL`; the PostgreSQL repository and page-sweep scheduler use the five tables documented in `DATABASE_SCHEMA.md`.
* Throughput: `CATEGORY_CONCURRENCY` bounds parallel category pages, and `PRODUCT_CONCURRENCY` bounds product fetches within each page. Keep both conservative to avoid triggering site limits.
