# AFOFA · AllForOneForAll

**Find software by describing the work you need to do.** AFOFA translates a request into editable search criteria, ranks products from a PostgreSQL catalog and maps products with similar features. Each search brings together the graph, comparisons, notes and a catalog-grounded assistant called ALi.

> “I need 3D CAD software with a free trial, a free version and email support.”

Review the suggested category and filters before searching. Products matching all three requirements appear first, followed by those matching two, one or none. Open a node to inspect the evidence, compare up to ten candidates and ask ALi which options meet a particular requirement.

[Product walkthrough](allforoneforall/ALLFORONEFORALL_APPLICATION_OVERVIEW.md) · [Architecture](allforoneforall/PROJECT_STRUCTURE.md) · [Docker operations](docker/README.md) · [Testing](docs/testing.md) · [API guide](docs/api.md)

## Run locally

Use Docker Compose v2 or newer with Linux containers. Run commands from the directory containing `docker-compose.yml`. The following example uses PowerShell and Python 3 for secret generation.

1. If you already have a root `.env`, merge missing settings from [the template](.env.example). For a new checkout, create the file and generate three independent secrets.

```powershell
if (!(Test-Path .env)) {
    Get-Content .env.example | ForEach-Object {
        if ($_ -match '^(DJANGO_SECRET_KEY|POSTGRES_PASSWORD|APP_DB_PASSWORD)=$') {
            $_ + (python -c "import secrets; print(secrets.token_hex(40))")
        } else { $_ }
    } | Set-Content .env -Encoding ascii
}
```

2. Set `OPENROUTER_API_KEY` in `.env` for hosted query interpretation and AI answers. Use a model available to your account. Registration and the health check work without a provider key.
3. Start the services.

```sh
docker compose config --quiet
docker compose up -d --build --wait --wait-timeout 180
docker compose ps
```

Open [AFOFA](http://127.0.0.1:8080/) or check [API health](http://127.0.0.1:8080/api/health/). Only Nginx publishes a host port.

**A fresh deployment starts with an empty catalog.** The repository contains the schema and category source. To search products, [import a prepared catalog](docs/catalog.md). The application never starts a scrape in response to a search.

Use `docker compose down` to stop the stack and retain the named volumes. The [operations guide](docker/README.md) covers backup, restore and HTTPS configuration.

## What runs where

| Component | Responsibility |
| --- | --- |
| React, TypeScript, Vite and Nginx | Serve the interface and proxy same-origin API requests |
| Django REST Framework and Gunicorn | Authenticate users, enforce workspace access and run search and chat workflows |
| LangChain, LangGraph and OpenRouter | Interpret language and answer questions using retrieved catalog facts |
| PostgreSQL 17 and pgvector | Store products, feature vectors, workspaces and search history |
| Redis and Celery | Queue and run feature embedding jobs |
| [Separate collection pipeline](data_scraping_pipeline_v2/README.md) | Prepare the catalog and track collection progress independently of the web stack |

## How the project is tested

The [testing guide](docs/testing.md) covers pytest, PostgreSQL integration, Hypothesis, Vitest, Playwright, Postman and local load checks. The [test strategy and evidence](docs/testing/strategy.md) link product risks to executable tests and distinguish model evaluation from software correctness.

## Debugging case studies

The [debugging portfolio](docs/debugging/README.md) traces six investigations from symptom to verification. Start with [a chart that totaled 244%](docs/debugging/chart-extraction.md), [duplicate searches and chat citations](docs/debugging/workspace.md), or [browser, migration and bundle issues](docs/debugging/runtime.md).

## Access and limitations

- Registered accounts have private workspaces. Temporary credentials expire 30 minutes after creation. **All guests share one editable workspace.** Keep sensitive information out of guest sessions.
- Search history is available for seven days. The catalog reflects the last imported data. Verify vendor pricing and terms before making a decision.
- Deep Analysis, automatic catalog refresh and background preparation of the next graph page are planned. Current graphs are generated on demand.
