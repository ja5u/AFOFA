# Testing and evaluation

[Project home](../README.md) · [API guide](api.md)

Run each block from the repository root in a new PowerShell session. Use Python 3.12, Node.js 24 and npm to match the Docker builds.

## Backend

Use a development PostgreSQL role with permission to create a test database. Set `DATABASE_URL` in the shell and configure `DJANGO_SECRET_KEY` in the root or backend environment. The Compose database has no published PostgreSQL port. The runtime image excludes tests.

```powershell
Set-Location allforoneforall/backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe manage.py test apps common --settings=config.test_settings --keepdb
```

Test settings skip catalog and contact migrations that depend on scraper tables. Check real migrations with the Docker smoke test. The [workspace tests](../allforoneforall/backend/apps/accounts/test_access.py) exercise CSRF, expiry, guest sharing, duplicate searches and access attempts across accounts.

## Frontend

```powershell
Set-Location allforoneforall/frontend
npm ci
npm run build
```

The build checks TypeScript and generates production assets. In the browser Network panel, verify that the 3D ship and comparison bundles load only when visiting their respective views.

## Collection pipeline

```powershell
Set-Location data_scraping_pipeline_v2
python -m venv ../.venv-catalog
..\.venv-catalog\Scripts\python.exe -m pip install -r requirements.txt
..\.venv-catalog\Scripts\python.exe -m pytest tests/functional -q
Set-Location tests/functional/js
npm install
npm test
```

Python tests cover scheduling, persistence and retries. JavaScript tests check extraction against fixtures. Review skips separately from passes.

## Docker smoke test

1. Run `docker compose ps` and check all five services. Visit [API health](http://127.0.0.1:8080/api/health/) and run `docker compose exec backend python manage.py migrate --check`.
2. Create a guest account. Sign out and back in before expiry. Check that the deadline stays fixed.
3. With a populated catalog and provider key, search a known category. Repeat the query and check for a single active history entry.
4. Compare products and save a note. Reload, then verify access with another guest and isolation with a registered account.

## AI evaluation

Use the backend virtual environment and a development catalog matching the examples. Hosted requests require credentials and may incur charges.

| Script under [tests/ai](../allforoneforall/tests/ai/) | Review |
| --- | --- |
| `query_filters/run_test.py` | Category selection and filters |
| `product_qa/run_test.py` | Responses against reviewed examples |
| `embeddings/run_test.py` | Hosted embedding candidates on labeled feature pairs |

Each suite pairs `golden_dataset.json` with a generated `results/latest.json`. Investigate individual failures before adjusting prompts or thresholds. Hosted embedding results do not establish the accuracy of the local FastEmbed model.
