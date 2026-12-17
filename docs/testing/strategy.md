# Test strategy and evidence

[Documentation index](../../README.md)

[Run the suites](run.md) · [Architecture](../architecture.md)

## How to review a change

Start with the smallest test that can detect the fault. Use the database for ownership and persistence checks, the browser for user-visible behavior and real workers for queue wiring. Keep language-provider calls out of repeatable correctness tests. Run the relevant hosted evaluations separately after a prompt or model change.

| Risk | Evidence | Pass condition |
| --- | --- | --- |
| A guest reads another person's work | [Django access tests](../../allforoneforall/backend/apps/accounts/test_access.py) | Requests for another workspace fail even with a known session ID. |
| Repeating a search consumes another model request | [API regression](../../allforoneforall/backend/tests/api/test_workspace.py) | Case and whitespace variations reuse the active session. The mocked interpreter receives no call. |
| An unsupported answer looks authoritative | [Q&A tests](../../allforoneforall/backend/apps/assistant/tests/test_product_qa.py) | Reject unverified evidence, distinguish unknown flags from explicit negatives and restrict follow-ups to the available scope. |
| A user selects more than ten products | [API tests](../../allforoneforall/backend/tests/api/test_workspace.py) | Reject the eleventh ID and keep the previous selection. |
| Pagination changes the ranking | [Hypothesis properties](../../allforoneforall/backend/tests/property/test_ranking.py) | Across 60 generated examples, preserve every ID once, count only satisfied filters and keep combined pages consistent. |
| Graph suggests an invented connection | [Graph builder](../../allforoneforall/backend/tests/test_graph.py) and [UI tests](../../allforoneforall/frontend/src/features/workspace.test.tsx) | Isolate a product with no supported connection. Limit backend groups to nine. |
| A user submits a duplicate guest request | [Login tests](../../allforoneforall/frontend/src/features/accounts/components/LoginPage.test.tsx) | Disable repeated submissions while a request is pending. |
| A count answer fills chat with product chips | [Workspace tests](../../allforoneforall/frontend/src/features/workspace.test.tsx) | Display the count without inspection buttons when grounded fields are empty. |
| A database write loses a page | [Staging tests](../../data_scraping_pipeline_v2/tests/functional/test_redis_page_stager.py) | Retain the staged batch on failure and acknowledge only after commit. |
| A worker listens on the wrong queue | [Live integration](../../allforoneforall/tests/integration/test_worker.py) | A missing product job returns through Redis after a real PostgreSQL lookup. This does not exercise model inference. |

## Local verification · 16 December 2026

These measurements describe a local run. Re-run before quoting results for a different revision.

| Suite | Observed result |
| --- | --- |
| Django and pytest | 62 passed on disposable PostgreSQL. Combined statement and branch coverage was 69% across backend apps and common code, excluding migrations and tests. |
| Vitest | 7 passed. Frontend statement coverage was 16.17%, branch coverage 10.93%. The suite focuses on sign-in, graph links, notes, chat and comparison gating. |
| Live checks | 2 passed. Edge exercised guest creation, sign-out, re-entry and simulated browser expiry. Celery returned the expected missing-product result. |
| API collection | Five ordered requests passed in Newman, including denial after logout. |
| Collector | 40 Python tests passed, including the parallel PostgreSQL sweep. Four dependency deprecation warnings. JavaScript fixtures passed. |
| Source and dependency checks | Bandit reported no medium or high severity findings at the configured scope. pip-audit and npm audit reported no known vulnerabilities for the scanned dependencies. These checks do not establish application security. |

### Performance baseline

Locust ran against the local Compose stack with five virtual users, a ramp of two users per second, 0.5 to 1.5 seconds between requests and a 15-second limit. Of 63 requests, none failed.

| Endpoint | Requests | Median | Approximate p95 |
| --- | ---: | ---: | ---: |
| GET / | 30 | 5 ms | 18 ms |
| GET /api/auth/session/ | 33 | 9 ms | 31 ms |

These are HTTP response times for HTML and anonymous session initialization. They exclude asset loading, rendering, authenticated search, vector inference and model calls. A longer test against a populated catalog is needed for capacity estimates.

### Local embedding evaluation

The [local evaluator](../../allforoneforall/tests/ai/embeddings/evaluate_local.py) compared ten labeled pairs of feature descriptions with `sentence-transformers/all-MiniLM-L6-v2` at cosine cutoff 0.80.

| True positives | False positives | True negatives | False negatives | Precision | Recall | F1 |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 4 | 0 | 5 | 1 | 1.00 | 0.80 | 0.889 |

The missed pair was `reporting_analytics_semantic_pair`. Nine correct classifications on this small dataset cannot establish overall search accuracy. Product clustering also uses feature-name overlap. Hosted query and answer quality were not measured in this run.

## Remaining gaps

Prioritize a populated-catalog journey from search to saved comparison, a successful embedding write and a real-time multi-user session test. Current checks do not measure browser accessibility or uptime. Review skips, warnings and new security findings before treating a run as complete.
