# Debugging AFOFA

[Project home](../../README.md) · [Test setup](../testing/run.md) · [Test results](../testing/strategy.md)

A useful diagnosis explains which observation separated two plausible causes. These cases show where to look, which evidence to compare and how to check the current behavior.

| Symptom | Diagnostic question | Evidence |
| --- | --- | --- |
| [Company-size chart totals 244%](chart-extraction.md) | Which part of each bar represents the value? | Saved DOM geometry, jsdom and exact percentage assertions |
| [Repeated searches create duplicate history](workspace.md#repeated-searches) | Does the API return the original session ID? | Django REST Framework APIClient, PostgreSQL and a mocked interpreter |
| [A count fills chat with product buttons](workspace.md#counts-and-citations) | Do the IDs describe the question's scope or support a cited answer? | Python mocks, response mapping and React Testing Library |
| [Guest credentials disappear](runtime.md#temporary-login) | Did the server reject the request or did the browser reload? | Playwright, response status and cross-tab event handling |
| [Fresh migration cannot find products](runtime.md#database-startup) | Which component creates the missing table? | PostgreSQL error, Django migration and Docker initialization SQL |
| [Large initial JavaScript download](runtime.md#frontend-performance) | Which resources must the homepage load? | Vite build output and browser request inspection |

## Evidence and limitations

These are retrospectives. The first Git commit, `db60b9d`, already includes the corrected application code. The examples describe reported symptoms and show how to verify the current implementation. Older measurements come from development runs. The repository has no pre-fix revision for a direct comparison.

On 16 December 2026 the focused checks passed locally. They covered 12 JavaScript extraction cases, four workspace component tests and four selected backend tests against disposable PostgreSQL. The production build also completed. The browser login and fresh database checks described below were performed during earlier setup and testing.

## How to investigate a similar report

1. Record one failing input, expected output and observed output. Use a synthetic account or a saved fixture where possible.
2. Compare adjacent steps. For example, compare the API's session ID with the ID rendered in history before changing how React stores sessions.
3. Choose a check that could disprove the suspected cause. A successful HTTP response can rule out a rejected login while leaving client navigation under investigation.
4. Recheck the original case and a counterexample. Search reuse must work within one workspace while the same query in another workspace stays private.
5. Keep a reproducible test or diagnostic command. Omit passwords, session cookies, authorization headers and private user data from reports.

## Read the right logs

Start with the time of failure, workspace type, endpoint and HTTP status. Compare the browser Network panel with service logs from the same interval.

```sh
docker compose ps
docker compose logs --since 10m frontend backend worker
docker compose exec backend python manage.py showmigrations
```

For a linked Railway project use `railway service list` and `railway logs -s backend --lines 50`. Switch to `frontend` for proxy errors or `worker` for Celery tasks. Redact secrets, request bodies and user identifiers before sharing output.

| Observation | Next check |
| --- | --- |
| Health works but no products appear | Compare category membership counts with [the import queries](../data/catalog.md). A category may exist without products. |
| Intermittent 502 after deployment | Look for refused upstream connections. Compare the resolved IP family, service name and port with the Gunicorn bind address. Check [Nginx](../../allforoneforall/frontend/nginx.conf). |
| Hosted search fails but direct graph requests work | Compare `ai_flow`, `ai_model`, `ai_outcome` and `ai_error_type`. A schema validation failure can occur even with available credits. Re-run a reviewed query example. |
| Products exist but vectors are missing | Check for named features with descriptions, the worker queue, matching database URLs, broker configuration and model availability. Verify per-model counts before backfilling. |
| A collection stops progressing | Compare category checkpoints with page attempts, outstanding staged batches and Beat logs. Never clear Redis to diagnose a pending page. |

[Python logging](../../allforoneforall/backend/common/logging.py) formats application events as JSON. Use `DEBUG` for detailed diagnostics, `INFO` for normal operations, `WARNING` for recoverable problems and `ERROR` for failures. Available AI fields include duration, model, prompt version, error type and token counts when supplied. These events provide request diagnostics without a dedicated LLM tracing service. Credential events and scrape attempts are [database records](../data/schema.md). Keep passwords, tokens and API keys out of all three.
