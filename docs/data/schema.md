# PostgreSQL data schema

[Documentation index](../../README.md)

## Scope

This document defines five tables for storing extracted product data and tracking the initial category scrape. Product details are extracted directly to structured JSON and stored in PostgreSQL as `JSONB`.

The schema covers the initial collection and its page-level retries. Product refreshes and category discovery during refresh remain future work; this design does not add refresh scheduling or refresh history.

## Table relationships

```text
categories 1 ─── 0..1 category_scrape_progress
categories 1 ─── many scrape_attempts
products   many ─── many categories, linked by product_categories
```

`category_scrape_progress` is the quick per-category summary. `scrape_attempts` is the detailed record for each page attempt and is the source of truth for page-level success and retry decisions.

## 1. `products`

One row per unique Capterra product. The detailed extraction is stored as JSONB so nested or changing product sections do not require a new relational table for every section.

| Column | PostgreSQL type | Null? | Key | Meaning |
|---|---|---:|---|---|
| `product_id` | `TEXT` | No | Primary key | Capterra product ID; stored as text to preserve the source identifier exactly. |
| `name` | `TEXT` | No |  | Product name. |
| `slug` | `TEXT` | No |  | Product URL slug. |
| `product_url` | `TEXT` | No |  | Canonical Capterra product URL. |
| `product_details` | `JSONB` | No |  | Extracted product sections, described below. |
| `scraped_at` | `TIMESTAMPTZ` | No |  | Time of the most recent successful product extraction. |

`product_details` holds the structured product-specific fields, such as overview, pricing, features, integrations, audience charts, support/training, alternatives, and pros/cons. Category-listing metadata does not belong here when it describes the product's appearance in a particular category.

## 2. `categories`

One row per category source URL.

| Column | PostgreSQL type | Null? | Key | Meaning |
|---|---|---:|---|---|
| `category_id` | `BIGINT` | No | Primary key | Internal category identifier. |
| `name` | `TEXT` | No |  | Human-readable category name. |
| `slug` | `TEXT` | No | Unique | URL-derived category slug. |
| `category_url` | `TEXT` | No | Unique | Capterra category page URL. |
| `source_position` | `INTEGER` | No |  | Stable order assigned when the category is added. |
| `is_active` | `BOOLEAN` | No |  | Whether the initial scraper should include this category. |

## 3. `product_categories`

The join table linking products to categories. It has no product ratings, review counts, or first/last-seen timestamps: those are not required for this relationship in the agreed current scope.

| Column | PostgreSQL type | Null? | Key | Meaning |
|---|---|---:|---|---|
| `product_id` | `TEXT` | No | Primary key part; foreign key to `products.product_id` | Linked product. |
| `category_id` | `BIGINT` | No | Primary key part; foreign key to `categories.category_id` | Linked category. |

The composite primary key (`product_id`, `category_id`) prevents the same product-category association from being inserted twice. A product listed in two categories has two rows, one for each category.

## 4. `category_scrape_progress`

One summary row per category for the initial collection.

| Column | PostgreSQL type | Null? | Key | Meaning |
|---|---|---:|---|---|
| `category_id` | `BIGINT` | No | Primary key; foreign key to `categories.category_id` | Category this progress row describes. |
| `status` | `TEXT` | No |  | Overall initial-scrape state: `NOT_STARTED`, `IN_PROGRESS`, `COMPLETED`, `PARTIAL`, or `PAUSED`. |
| `total_pages` | `INTEGER` | Yes |  | Page count discovered from the category listing. Unknown until discovered. |
| `pages_completed` | `INTEGER` | No |  | Number of distinct category pages with a successful attempt; do not count retries as extra pages. |
| `next_page_to_scrape` | `INTEGER` | No |  | Page cursor for the round-robin sweep. Failures may leave a gap behind this cursor and are retried after first attempts. |
| `updated_at` | `TIMESTAMPTZ` | No |  | When this summary was last updated. |

`pages_completed` is a summary count. It does not identify gaps: for example, 11 completed pages out of 12 does not say which page is missing. Use `scrape_attempts` for page-by-page status and retry eligibility.

## 5. `scrape_attempts`

One row per attempt to scrape one category page. Each retry inserts a new row, preserving the preceding attempt and its error.

| Column | PostgreSQL type | Null? | Key | Meaning |
|---|---|---:|---|---|
| `attempt_id` | `BIGINT` | No | Primary key | Unique attempt identifier. |
| `category_id` | `BIGINT` | No | Foreign key to `categories.category_id` | Category whose page was attempted. |
| `page_number` | `INTEGER` | No |  | Category listing page number. |
| `attempt_number` | `INTEGER` | No |  | Try number for that page; the first try is 1. |
| `status` | `TEXT` | No |  | `RUNNING`, `SUCCEEDED`, `FAILED`, `INTERRUPTED`, or `SAMPLED`. |
| `error_type` | `TEXT` | Yes |  | Failure classification such as `TIMEOUT`, `PAGE_LOAD`, `BLOCKED`, `PARSE_ERROR`, or `UNKNOWN`. |
| `error_message` | `TEXT` | Yes |  | Human-readable failure details. Empty on success. |
| `http_status` | `INTEGER` | Yes |  | HTTP response code, when available. |
| `products_found` | `INTEGER` | Yes |  | Number of product cards discovered on that page. |
| `products_saved` | `INTEGER` | Yes |  | Number of product records successfully saved from that attempt. |
| `product_ids` | `JSONB` | No |  | Product IDs observed on this page; supports overlap detection against the previous page. |
| `reached_end` | `BOOLEAN` | No |  | Whether the page confirms the category listing has ended. |
| `started_at` | `TIMESTAMPTZ` | No |  | Attempt start time. |
| `finished_at` | `TIMESTAMPTZ` | Yes |  | Attempt end time; null while running. |
| `retry_at` | `TIMESTAMPTZ` | Yes |  | Earliest time this failed/interrupted page may be retried; null if no retry is scheduled. |

### How the scheduler uses attempts

- A page with no attempt is eligible for its first scrape when the page is within the category's known range (or is the next page to discover).
- A successful latest attempt means that page is complete.
- A failed latest attempt with a future `retry_at` is waiting; when `retry_at` is reached, it becomes eligible for retry.
- A failed latest attempt with `retry_at` null is terminal for automatic retries, such as after the retry limit is exhausted.
- When the scheduler claims a retry, it inserts a new `RUNNING` attempt. That new row becomes the latest attempt, preventing the same retry from being claimed twice.
- `attempt_number` is checked against the configured retry limit. The initial try is not a retry; a limit of 3 retries permits attempts 1 through 4.
- `BLOCKED` is recorded as an `error_type`; the scheduler also pauses new claims during the site-wide cooldown.

### Example

Category 12 has 12 pages. Pages 1–4 succeeded. Page 5 timed out once and is scheduled to retry. The progress summary has `total_pages = 12`, `pages_completed = 4`, and `status = IN_PROGRESS`. The attempts table has successful rows for pages 1–4 and a failed row for page 5 with `error_type = TIMEOUT` and a future `retry_at`. When page 5 is retried, a second attempt row is inserted; the first failure remains available for error tracing.

## Data ownership summary

| Data | Stored in |
|---|---|
| Unique product identity and latest extracted product JSON | `products` |
| Category identity and source URL | `categories` |
| Product-to-category membership | `product_categories` |
| Fast category-level progress summary | `category_scrape_progress` |
| Page-level attempt history, errors, and retry timing | `scrape_attempts` |

## Feature vectors

The Django application migration also creates `product_feature_embeddings` and enables the PostgreSQL `vector` extension. This table is managed by the application backend rather than the scraper's five-table schema.

| Column | PostgreSQL type | Meaning |
|---|---|---|
| `id` | `BIGINT` | Row identifier. |
| `product_id` | `TEXT` foreign key to `products.product_id` | Product that owns the feature. |
| `feature_index` | `INTEGER` | Position of the feature in `product_details.features.catalog_entries`; distinguishes repeated names. |
| `feature_name` | `TEXT` | Captured feature heading, stored as metadata. |
| `feature_description` | `TEXT` | Captured feature points joined into text; this is the text embedded. |
| `embedding_model` | `VARCHAR(200)` | Model identifier used to create the vector. |
| `embedding` | `VECTOR(384)` | Feature-description vector from `sentence-transformers/all-MiniLM-L6-v2`. |
| `created_at`, `updated_at` | `TIMESTAMPTZ` | Row timestamps. |

There is one row per described feature and model. Empty feature descriptions are skipped. A cosine HNSW index supports nearest-feature lookups; the product/model index supports listing a product's vectors. The [embedding service](../../allforoneforall/backend/apps/catalog/services/embeddings.py) reuses unchanged vectors, upserts changed rows and removes obsolete feature indices for the active model. Other model-version rows are retained.

## Credential audit events

The Django application creates `credential_audit_logs` for credential lifecycle events that need to be queried later. It stores only an opaque credential UUID and event metadata; it never stores passwords, API keys, tokens, or raw credential values.

| Column | PostgreSQL type | Meaning |
|---|---|---|
| `id` | `BIGINT` | Event row identifier. |
| `credential_id` | `UUID` | Opaque identifier for the credential record. |
| `event` | `VARCHAR(24)` | `issued`, `used`, `expired`, or `revoked`. |
| `occurred_at` | `TIMESTAMPTZ` | When the event was recorded. |


The [account views](../../allforoneforall/backend/apps/accounts/views.py) record issuance and use. [Expiry handling](../../allforoneforall/backend/apps/accounts/authentication.py) records detected expiration. The schema also allows `revoked`. Runtime diagnostic logs are separate.

## Application tables and access

Django migrations own the application tables. The [collector SQL](../../data_scraping_pipeline_v2/capterra_pipeline/infra/postgres_schema.sql) owns the five initial tables above. Create those before running migrations. A catalog-only import omits progress rows. Starting collection initializes missing checkpoints.

| Model or table | Stored fields and relationships |
| --- | --- |
| Django user and [Account](../../allforoneforall/backend/apps/accounts/models.py) | Django stores the password hash. The one-to-one account has a public UUID, preferences and optional expiry. A non-null expiry identifies a guest. |
| `django_session` | Server-side login state referenced by the browser session cookie. A login and a saved product search have separate lifetimes. |
| [product_search_sessions](../../allforoneforall/backend/apps/sessions/models.py) | Search UUID, owner, workspace, original and confirmed text, category and condition lists, graph state, comparison IDs, notes and timestamps. Private searches are owner-scoped. Guests share the temporary scope. |
| `session_messages` | Search foreign key, role, text and product references. Deleting the search cascades to its messages. |
| [product_contacts](../../allforoneforall/backend/apps/contacts/models.py) | Confirmed contact destination associated with a product and shared across workspaces. |
