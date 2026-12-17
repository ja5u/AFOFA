# Browser, database and build investigations

[Debugging index](README.md) · [Docker operations](../operations/docker.md)

## Temporary login

**Observed during development.** The first Playwright check captured a successful temporary account response but timed out waiting for the credentials dialog. The account had been created. The missing step was displaying the one-time response.

**Diagnosis.** The original tab subscribed to authentication changes on one BroadcastChannel instance and sent the change through another instance on the same channel. The first instance could receive the change and reload its own tab. Reloading restored the signed-in account but lost the password held only in the creation response.

**Current design.** [App.tsx](../../allforoneforall/frontend/src/app/App.tsx) keeps a reference to the listening instance and sends through that same instance. Other tabs can still refresh their authentication state. The password stays out of persistent browser storage.

**Check.** The [Playwright journey](../../allforoneforall/tests/e2e/test_guest.py) reads the credentials, signs out, signs back in and advances browser time. Run it using the [live test instructions](../testing/run.md#live-integration-browser-and-api-tests). It exercises one tab. To check propagation manually, open two tabs in the same browser profile and confirm that signing in on one keeps its dialog visible while the other updates. Never include the temporary password in a screenshot or log.

## Database startup

**Observed during development.** Initializing a clean Django test database failed with `relation "products" does not exist`. An existing development database already contained that table.

**Diagnosis.** The [catalog migration](../../allforoneforall/backend/apps/catalog/migrations/0001_initial.py) declares the product mapping with `managed=False`. Django creates the feature embedding table with a foreign key to products, while the [collector SQL](../../data_scraping_pipeline_v2/capterra_pipeline/infra/postgres_schema.sql) owns creation of the referenced table. A database can accept connections and still lack a required table.

**Two separate checks.** [Test settings](../../allforoneforall/backend/config/test_settings.py) skip the dependent catalog and contact migrations for isolated tests. Passing those tests does not verify production initialization. In Compose, [the PostgreSQL initialization script](../../docker/postgres/01-init.sql) loads the catalog schema on the first start of an empty volume. The backend then runs Django migrations before Gunicorn.

With the default database running, inspect both layers without modifying data.

```sh
docker compose exec -T db psql -U afofa -d afofa -c "SELECT to_regclass('public.products'), to_regclass('public.product_feature_embeddings');"
docker compose exec -T backend python manage.py migrate --check
```

Both table names should resolve and the migration check should exit successfully. The initial Docker verification also confirmed pgvector and the five catalog tables. Do not delete a populated volume to reproduce a first-run failure.

## Frontend performance

**Observed during development.** Vite reported a single 2,236.36 kB JavaScript bundle. Two expensive inputs were the 3D login scene and a catalog import that included 64 full product records for decorative elements.

**Investigation.** Trace the imports from the entry point, then inspect the browser's JavaScript requests on a fresh visit. The decorative papers used at most 12 records and the ship used 11. Neither needed complete product descriptions, charts or integration lists.

**Current design.** The [decoration data](../../allforoneforall/frontend/src/shared/data/scrapedCatalog.ts) contains compact labels. [Page imports](../../allforoneforall/frontend/src/app/App.tsx) and [workspace imports](../../allforoneforall/frontend/src/features/search/pages/SearchPage.tsx) defer additional code until the corresponding view is needed.

| JavaScript | Original build | Current build |
| --- | ---: | ---: |
| Initial bundle | 2,236.36 kB | 262.58 kB |
| Initial bundle, estimated gzip | 557.58 kB | 82.25 kB |

Run `npm --prefix allforoneforall/frontend run build` and inspect the entry chunk. The remaining 569.24 kB ship chunk still produces a Vite warning. In a production build with cache disabled, check that the homepage loads without that chunk and opening login requests it. The measured 88% reduction applies to initial JavaScript bytes. It does not establish an equivalent reduction in page-load time.
