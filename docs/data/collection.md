# Collect and resume catalog pages

[Documentation index](../../README.md)

Use the [collector](../../data_scraping_pipeline_v2/) to prepare a catalog. The web app can run entirely from a [prepared import](catalog.md). Only collect from sources where you have permission. Respect provider restrictions and stop on access blocks.

## Prepare a collector environment

Run from the repository root in PowerShell. Use Python 3.12. Install Camoufox browser files only on machines that lack them.

```powershell
python -m venv .venv-catalog
Set-Location data_scraping_pipeline_v2
$py = "..\.venv-catalog\Scripts\python.exe"
& $py -m pip install -r requirements.txt
# First-time browser setup only
& $py -m camoufox fetch
```

Set the following environment variables in **each collector terminal** before running commands. Use private PostgreSQL and Redis connections accessible from the host. The default web Compose stack exposes neither to the host. Set `DATABASE_URL` explicitly because the Windows wrapper has a local fallback and a bare Python invocation can otherwise use SQLite.

| Collector variable | Purpose |
| --- | --- |
| `DATABASE_URL` | PostgreSQL database with permission to initialize the catalog schema |
| `BROKER_URL` and `BACKEND_URL` | Redis connections for task delivery and results, usually databases 0 and 1 |
| `STAGING_URL` | Persistent Redis connection for uncommitted pages, usually database 2 |
| `CATEGORY_CONCURRENCY` and `PRODUCT_CONCURRENCY` | Concurrent categories and per-tab product requests, default 5 and 1 |
| `EMBEDDING_TASKS_ENABLED` | Enabled by default. For a standalone data export, disable with `0` and backfill on the destination. |

## Start, check and pause

Run each command below from `data_scraping_pipeline_v2`. For an empty catalog or new categories only, explicitly import a local UTF-8 CSV with a `url` column using `.\scraper.cmd init --categories path/to/categories.csv`. Normal startup and resume use PostgreSQL directly. The CSV is excluded from Git.

```powershell
# Terminal 1
..\.venv-catalog\Scripts\python.exe -m celery -A capterra_pipeline.tasks worker --pool=solo -l info
# Terminal 2
..\.venv-catalog\Scripts\python.exe -m celery -A capterra_pipeline.tasks beat -l info
# Terminal 3
.\scraper.cmd start
.\scraper.cmd status
.\scraper.cmd pages
```

Run `.\scraper.cmd stop` to pause new page claims. In-flight pages finish. Run `start` again to resume. Startup creates missing progress rows for active categories and preserves existing checkpoints. Beat schedules page checks. It does not schedule monthly refreshes. The `refresh` command is a placeholder.

## How a page reaches PostgreSQL

The scheduler opens an initial pass for each category. Page 1 supplies the page count when the site advertises it. It sweeps the same page number across categories and runs up to CATEGORY_CONCURRENCY category pages at once (default 5). Refresh is currently a placeholder and the scheduler does not open refresh passes.

Isolated page errors enter a retry queue. Pending first attempts take priority over due retries, so the page-number sweep proceeds across categories before retry work. An exhausted retry budget leaves a partial pass and its missing page numbers visible. A site block sets a shared cooldown; workers stop claiming new pages until that cooldown expires. Pages already in flight finish and are recorded.

### Category pages and recovery

The main runner opens each scheduled category listing page and identifies its product links.
One JavaScript injection per listing page fetches product URLs in the category tab. Product fetching remains sequential by default and can be configured with PRODUCT_CONCURRENCY.
The extractor reads the product HTML and the serialized data that supplies the integrations and audience charts.

For the PostgreSQL pipeline, each fetched page is first staged as one non-expiring batch in Redis database 2. The worker upserts that batch and the page checkpoint in one PostgreSQL transaction, then deletes the Redis stage after commit. Replays are idempotent, so a worker restart between the commit and Redis cleanup is safe. Configure Redis persistence (AOF recommended) and a persistent volume; staged batches have no TTL. Set `STAGING_URL` to change the staging connection. The legacy SQLite path continues to write per-product JSON files under `output/`.


## Embeddings and recovery

The collector [publishes product IDs](../../data_scraping_pipeline_v2/capterra_pipeline/infra/embedding_dispatch.py) after commit. A Django worker consuming `embeddings` needs the **same** PostgreSQL catalog and broker. Configure `DATABASE_URL`, `DJANGO_SECRET_KEY`, `CELERY_BROKER_URL` and `CELERY_RESULT_BACKEND` in the backend environment. After installing backend requirements and applying migrations, run this from `allforoneforall/backend` in a separate terminal.

```powershell
.\.venv\Scripts\python.exe -m celery -A config worker --pool=solo -Q embeddings --loglevel=INFO
```

If an embedding job was missed, run `python manage.py enqueue_feature_embeddings` in the activated backend environment. The [catalog guide](catalog.md) shows the Compose equivalent and verification queries.

Use [page attempts and progress](schema.md) together. A failed page can still have saved products. Check the attempt status and failed page number before interpreting a product count as completion. Keep Redis staging data during recovery. See the [collector tests](../testing/run.md#collection-pipeline) for a fixture-based check without live requests.
