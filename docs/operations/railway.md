# Deploy and verify AFOFA on Railway

[Documentation index](../../README.md)

The [demo](https://frontend-production-8ba845c5.up.railway.app/) uses five Railway services. Only the frontend needs a public domain. The scraper runs separately. GitHub Actions runs CI checks. Publishing code to GitHub alone does not update this deployment.

## Provisioning order

1. Create a private `db` service from `pgvector/pgvector:pg17`. Mount persistent storage at `/var/lib/postgresql/data`. Set `POSTGRES_DB=afofa`, a generated `POSTGRES_PASSWORD` and a separate URL-safe `APP_DB_PASSWORD`. Add private Redis.
2. Initialize the empty database before deploying Django. Run [the initialization SQL](../../docker/postgres/01-init.sql) once through a PostgreSQL client in the private network, as the database administrator. The client needs `APP_DB_PASSWORD` in its environment and [the catalog SQL](../../data_scraping_pipeline_v2/capterra_pipeline/infra/postgres_schema.sql) at `/opt/catalog.sql`. Compose mounts these files automatically. A standalone Railway database does not. Remove temporary administrator access after setup.
3. Reserve the frontend domain. Configure the application services using the table below. Use service variables for secrets and keep them out of source and build contexts.
4. Deploy the backend and verify migrations. Import a [catalog-only archive](../data/catalog.md) with a private database client. Use the Railway database connection in place of local Compose commands. Keep accounts, messages, logs and scraping checkpoints out of the demo.
5. Deploy the worker and frontend. If vectors were omitted, run `python manage.py enqueue_feature_embeddings` once inside the backend after the worker is ready.

## Service settings

| Service | Build and configuration |
| --- | --- |
| `frontend` | [Frontend Dockerfile](../../allforoneforall/frontend/Dockerfile), port 80. Set `API_UPSTREAM=backend.railway.internal:8000` for a backend named `backend`. Nginx uses the container resolver and IPv4 for this deployment. |
| `backend` | [Backend Dockerfile](../../allforoneforall/backend/Dockerfile), port 8000. Default start command applies migrations, then runs Gunicorn. Use `DEBUG=0`, `SECURE_COOKIES=1`, `ALLOWED_HOSTS` containing the public frontend hostname and `CSRF_TRUSTED_ORIGINS` containing its full HTTPS origin. Include `healthcheck.railway.app` in allowed hosts if using Railway health probes. |
| `worker` | Same backend build. Override start with `celery -A config worker -Q embeddings --concurrency=1 --loglevel=INFO`. No public domain. |
| `db` and Redis | Private storage and queue connections. Keep the administrator password out of the application services. |

Share `DJANGO_SECRET_KEY`, `DATABASE_URL` for the restricted `afofa` role, `CELERY_BROKER_URL`, `CELERY_RESULT_BACKEND` and the embedding model configuration between backend and worker. Use Redis databases 0 and 1 for broker and results. Configure `OPENROUTER_API_KEY` on the backend only. The demo used `nvidia/nemotron-3.5-lightning:free` and `google/gemma-4-31b-it:free` for `LLM_MODEL` and `QA_FALLBACK_MODEL`. Verify availability before relying on either. The local template has different defaults.

## Update an existing deployment

Use an authenticated Railway CLI linked to the intended project and environment. Run from a clean checkout at the repository root. Inspect each build context for local credentials, test data and caches before uploading. Run only the commands for changed services. Wait for the backend to be healthy before updating the worker.

```sh
railway status
railway up allforoneforall/backend --path-as-root --service backend --detach
railway up allforoneforall/backend --path-as-root --service worker --detach
railway up allforoneforall/frontend --path-as-root --service frontend --detach
railway service list
```

Check the frontend and `/api/health/` on the public domain. Confirm that anonymous catalog access is denied, then test guest login, a populated graph, a chat count and logout. Check worker logs for a Redis connection and readiness. If a release fails, inspect the failing service logs before redeploying the previous compatible build. Back up the database before migrations. Rolling back an image does not undo a migration.

The deployment is a single-instance demonstration. A restart can interrupt requests. Check Railway usage and remaining credits separately from model quotas.
