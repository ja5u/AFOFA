# Running AFOFA with Docker Compose

[Documentation index](../../README.md)

Run commands from the AFOFA root, alongside `docker-compose.yml`. Use Docker Compose v2 or newer with Linux containers. The scraper stays separate. Only its SQL schema is mounted by the database.

## First launch

Install Docker with the Compose plugin and Python 3 for the secret-generation example. Run the commands alongside [docker-compose.yml](../../docker-compose.yml).

1. On a new checkout, copy [`.env.example`](../../.env.example) to `.env`. If the file already exists, merge the missing settings without overwriting existing API keys.
2. Generate three different secrets by running `python -c "import secrets; print(secrets.token_hex(40))"` three times. Use one value each for `DJANGO_SECRET_KEY`, `POSTGRES_PASSWORD` and `APP_DB_PASSWORD`. Keep the database passwords URL-safe. Changing the file after first launch does not change existing PostgreSQL passwords.
3. Set `OPENROUTER_API_KEY` for AI-assisted search and chat. Only the backend receives this key. Check `LLM_MODEL` and `QA_FALLBACK_MODEL` before making hosted requests. The template does not enforce a free-only policy.
4. Run the following commands.

```sh
docker compose config --quiet
docker compose up -d --build --wait --wait-timeout 180
docker compose ps
```

Open [AFOFA](http://127.0.0.1:8080/) and check [API health](http://127.0.0.1:8080/api/health/). Only Nginx publishes a host port. Change `WEB_PORT` if needed. Use `docker compose logs --tail 50 backend worker` for diagnostics. Avoid sharing unredacted Compose configuration or container inspection output.

- On an empty volume, PostgreSQL 17 creates the pgvector extension, application role and catalog tables. Django applies migrations before Gunicorn starts. New databases contain no products. [Load a prepared catalog](../data/catalog.md) before searching.
- The worker uses the backend image and consumes the `embeddings` queue. Model weights download on first use and persist in the model cache volume. The scraper's separate Redis instance does not feed this worker.
- After importing products, use `docker compose exec backend python manage.py enqueue_feature_embeddings` to queue missing embeddings.
- Use `docker compose down` to stop and remove containers while keeping volumes. Avoid `down -v` because it removes data. Rerun the launch command after code changes. A single backend can briefly return 502 during replacement. Wait for health checks before sending traffic.

## Verify the installation

```sh
docker compose exec backend python manage.py check
docker compose exec backend python manage.py showmigrations
docker compose logs --tail 30 worker
```

Check that the backend reports no system check errors, migrations are applied and the worker connects to Redis. Open the app, create a guest login and try a category with products. Follow the [walkthrough](../product.md). Use `docker compose stop` to pause the existing containers and `docker compose start` to restart them. Use `docker compose up -d --build --wait` after configuration changes.

For a frontend-only development server, install Node.js 24 and run `npm ci` then `npm run dev` from `allforoneforall/frontend`. Review [Vite settings](../../allforoneforall/frontend/vite.config.ts) and the [frontend environment example](../../allforoneforall/frontend/.env.example) before pointing it at a separately running API. The Compose URL above is the simplest way to test the complete application.

## Backups and restoration

Make a PostgreSQL custom-format backup. Use a unique filename for each backup and keep a protected copy off the host. The commands use a container file to avoid binary redirection issues on Windows.

```sh
docker compose exec -T db pg_dump -U postgres -d afofa -Fc -f /tmp/afofa.dump
docker compose cp db:/tmp/afofa.dump ./afofa.dump
docker compose exec -T db rm /tmp/afofa.dump
```

For a full restore, stop the application services and restore into a **new** database on the initialized server. These commands assume the target name is unused and the dump comes from a trusted AFOFA database.

```sh
docker compose stop frontend worker backend
docker compose cp ./afofa.dump db:/tmp/restore.dump
docker compose exec -T db createdb -U postgres -O afofa afofa_restored
docker compose exec -T db psql -U postgres -d afofa_restored -c "CREATE EXTENSION vector"
docker compose exec -T db pg_restore --exit-on-error --single-transaction --no-owner --no-acl --no-comments -U postgres --role=afofa -d afofa_restored /tmp/restore.dump
docker compose exec -T db psql -U postgres -d afofa_restored -c "SELECT count(*) FROM products; SELECT count(*) FROM product_feature_embeddings;"
docker compose exec -T db rm /tmp/restore.dump
```

Compare counts with the source before switching. Set `APP_DB_NAME=afofa_restored` in the root `.env` and repeat the launch command. The original database stays available for rollback. Use a fresh Redis volume for a separate deployment to avoid replaying old tasks.

## Hosting

The default binding is local. For a public server, place an HTTPS reverse proxy on the host in front of port 8080. Preserve the public Host header, set `ALLOWED_HOSTS` to the public hostname, `CSRF_TRUSTED_ORIGINS` to the full HTTPS origin and `SECURE_COOKIES=1`. Keep database and Redis ports private. The frontend uses the same origin for /api/ requests.
