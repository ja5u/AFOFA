# Testing and evaluation

[Project home](../../README.md) · [API guide](../api.md)

Run each block from the repository root in a new PowerShell session. Use Python 3.12, Node.js 24 and npm to match the Docker builds. See the [test strategy and recorded results](strategy.md) for coverage, limitations and regression cases.

## Backend

Use a development PostgreSQL role with permission to create a test database. Set `DATABASE_URL` in the shell and configure `DJANGO_SECRET_KEY` in the root or backend environment. The Compose database has no published PostgreSQL port. The runtime image excludes tests.

```powershell
Set-Location allforoneforall/backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-test.txt
.\.venv\Scripts\python.exe -m pytest -q --cov --cov-report=term --cov-report=xml:coverage.xml
```

Test settings skip catalog and contact migrations that depend on scraper tables. Check real migrations with the Docker smoke test. The [workspace tests](../../allforoneforall/backend/apps/accounts/test_access.py) exercise CSRF, expiry, guest sharing, duplicate searches and access attempts across accounts.

## Frontend

```powershell
Set-Location allforoneforall/frontend
npm ci
npm run test:coverage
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

Python tests cover scheduling, persistence and retries. Set `TEST_DATABASE_URL` to a disposable PostgreSQL database with permission to create schemas before running pytest to include the five-worker sweep. Otherwise that case skips. JavaScript tests check extraction against fixtures.

## Live integration, browser and API tests

Start the local Compose stack first. The queue test submits a random missing product ID, reads the result and forgets it. The browser test creates a real temporary account in this local stack. It advances browser time to verify the expiry screen. Backend tests separately verify server-side denial after expiry.

```powershell
docker compose up -d --build --wait --wait-timeout 180
$python = "allforoneforall/backend/.venv/Scripts/python.exe"
& $python -m playwright install chromium
& $python -m pytest allforoneforall/tests/e2e allforoneforall/tests/integration -q
```

With Edge installed, set `$env:BROWSER_CHANNEL='msedge'` instead of downloading Chromium. Import the [Postman collection](../../allforoneforall/tests/postman/AFOFA.postman_collection.json) into a clean cookie jar or run `npx --yes newman@6 run allforoneforall/tests/postman/AFOFA.postman_collection.json`. Run requests in order. Each run creates a temporary guest and logs out. Repeated runs may trigger the authentication rate limit.

## Load and advisory checks

Use a separate environment to isolate Locust dependencies. Install backend test dependencies and frontend packages first. The scan checks backend code at medium severity or higher, resolved Python runtime requirements and the npm dependency tree. Advisory lookups require internet access.

```powershell
python -m venv .venv-qa
$qa = ".venv-qa/Scripts/python.exe"
& $qa -m pip install -r allforoneforall/tests/requirements-tools.txt
& $qa allforoneforall/tests/security/checks.py
& $qa -m locust -f allforoneforall/tests/performance/locustfile.py --headless -u 5 -r 2 -t 15s --only-summary
```

## Docker smoke test

1. Run `docker compose ps` and check all five services. Visit [API health](http://127.0.0.1:8080/api/health/) and run `docker compose exec backend python manage.py migrate --check`.
2. Create a guest account. Sign out and back in before expiry. Check that the deadline stays fixed.
3. With a populated catalog and provider key, search a known category. Repeat the query and check for a single active history entry.
4. Compare products and save a note. Reload, then verify access with another guest and isolation with a registered account.

## AI evaluation

Run `allforoneforall/backend/.venv/Scripts/python.exe allforoneforall/tests/ai/embeddings/evaluate_local.py` to evaluate the configured FastEmbed model at the application cutoff. The first run may download weights. The report goes to `embeddings/results/local.json`. Offline pytest checks dataset contracts separately from model accuracy.

Use the backend virtual environment and a development catalog matching the examples. Hosted requests require credentials and may incur charges.

| Script under [tests/ai](../../allforoneforall/tests/ai) | Review |
| --- | --- |
| `query_filters/run_test.py` | Category selection and filters |
| `product_qa/run_test.py` | Responses against reviewed examples |
| `embeddings/run_test.py` | Hosted embedding candidates on labeled feature pairs |

Each suite pairs `golden_dataset.json` with a generated `results/latest.json`. Investigate individual failures before adjusting prompts or thresholds. Hosted embedding results do not establish the accuracy of the local FastEmbed model.

## Continuous integration

[GitHub Actions](../../.github/workflows/ci.yml) runs on pushes and pull requests targeting `main`. It prepares disposable services, builds and tests the frontend, runs the backend suite, uploads coverage reports for seven days, exercises extractor fixtures, runs security checks and starts Compose for browser and worker integration tests. Inspect the first failed step and its service logs. Deployment, live collection, hosted model evaluation and load tests are separate operations.

Use [the evidence matrix](strategy.md) to select a focused regression test. Django `TestCase` and `SimpleTestCase` run under pytest alongside pytest functions. Mocked model calls check application behavior without spending provider credits. They cannot measure model quality.
