# Architecture and data flow

[Project home](../README.md) · [API guide](api.md) · [Catalog import](data/catalog.md)

## Technology and responsibilities

| Layer | Technology | Responsibility |
| --- | --- | --- |
| Browser | React, TypeScript, Vite, GSAP and Three.js | Render the search workspace, interactive graph and animations. Vite builds static assets. |
| Web entry point | Nginx | Serve the SPA and proxy same-origin API requests. The browser never receives the database connection or provider key. |
| Application | Python, Django, Django REST Framework and Gunicorn | Authenticate sessions, check permissions, validate requests, rank products and save work. |
| Language workflows | LangChain, LangGraph and OpenRouter | Build prompts, parse typed responses and coordinate retrieval and answering. |
| Similarity | FastEmbed and pgvector | Generate local feature-description vectors and search them alongside relational and JSONB facts. |
| Background work | Celery and Redis | Deliver product IDs to the embedding worker. The collector also runs its own worker and Beat scheduler. |
| Collection | Camoufox, Playwright, JavaScript and Python | Read category pages, validate product sections and checkpoint page batches. |

## Runtime boundaries

The web stack runs five containers from four images. Gunicorn and Celery share a Python image and run different commands. Nginx serves the compiled React application and proxies requests under `/api/`. The scraper has its own lifecycle and storage configuration.

```mermaid
flowchart LR
  Browser -->|HTTP| Web
  subgraph Compose
    Web[Nginx + React assets] -->|/api/| API[Django + Gunicorn]
    API -->|SQL| DB[(PostgreSQL + pgvector)]
    Queue[(Redis)] -->|embeddings| Worker[Celery worker]
    Worker -->|Read features and write vectors| DB
    Backfill[Management command] --> Queue
  end
  API -->|Language tasks| LLM[OpenRouter]
  API -->|Contact discovery| Search[Web search]
  Collector[Separate collection pipeline] --> Source[(Source catalog)]
  Source -. Prepared catalog import .-> DB
  Collector -. When configured to share the broker .-> Queue
```

## From request to ranked results

1. **Resolve the workspace.** Django authenticates the session cookie. The server selects the registered owner's private records or the shared temporary scope. It checks active searches for a normalized query match before calling a model.
2. **Interpret the query.** The [retriever](../allforoneforall/backend/apps/assistant/retrievers/product_catalog.py) narrows large category lists using text and embedding similarity. The [query workflow](../allforoneforall/backend/apps/assistant/chains/query_parser.py) uses LangChain prompts and LangGraph orchestration to produce a corrected query, category names and structured conditions. The user reviews these before creating a search.
3. **Rank within each category.** The [ranking service](../allforoneforall/backend/apps/search/services/product_search.py) evaluates the requested conditions against stored facts. It sorts by match count, category relevance, feature count and finally name. Only then does it slice the page. With three conditions, a product matching two outranks one matching only one, regardless of its feature count.
4. **Build the graph.** The API returns the first page for each category. Subsequent graph requests identify the category and page. A page contains up to 50 products. The API can combine two consecutive pages. Saved graph state records page positions and product IDs for later requests.
5. **Answer follow-ups.** The API intersects submitted product IDs with IDs from pages visited in this session. The [Q&A workflow](../allforoneforall/backend/apps/assistant/workflows/product_qa_flow.py) answers scope counts directly and routes conversation separately and uses retrieved catalog evidence for product questions. Non-count questions use up to 50 products and up to six recent context messages.

## What the AI can decide

A query such as “3D architecture tools with a free trial” first goes to the interpretation workflow. For a large directory, the retriever selects up to 40 category candidates using lexical and semantic matches. The model proposes a category and a condition such as `pricing.free_trial equals true`. After confirmation, application code evaluates the conditions and orders the products. Unsupported requests do not create new database fields.

For product questions, LangGraph runs **plan → retrieve → answer**. The plan selects the requested operation. Retrieval restricts evidence to the permitted products and reads structured facts or relevant feature descriptions. Some questions can be answered directly. For generated product answers the workflow checks evidence before returning the answer. Unknown values must stay distinct from explicit negatives. See [question planning](../allforoneforall/backend/apps/assistant/chains/product_question.py), [provider configuration](../allforoneforall/backend/apps/assistant/providers.py) and [answer verification](../allforoneforall/backend/apps/assistant/workflows/product_qa_flow.py).

## Why a high-ranking product can sit outside a cluster

Ranking measures how closely a product satisfies the request. Graph distance describes similarity between products. A tool can satisfy every requirement and still have a distinctive feature set.

The [graph builder](../allforoneforall/backend/apps/product_graph/services/builder.py) compares normalized feature names using the Dice coefficient, twice the shared feature count divided by the sum of the two feature counts. When both products have vectors, it averages that overlap with the cosine similarity of their mean feature vectors, clipped to the range 0–1. Products lacking feature names receive no positive pair score.

The builder merges groups by mean cross-group similarity, using a default cutoff of 0.80 and a maximum of nine products per group. Each merge contributes its strongest pair as an edge. Listed alternatives come from the product record and have a separate meaning. The threshold is a configurable heuristic, not a probability.

## Data ownership

| Data | Storage and lifetime |
| --- | --- |
| Product facts and category membership | PostgreSQL `products.product_details` stores JSONB. `product_categories` connects each product to one or more categories. |
| Feature vectors | `product_feature_embeddings` stores 384-dimensional vectors by product, feature index and model. The worker caches model files in a named volume. |
| Accounts and sign-in | Django users, account profiles and database-backed sessions. Temporary access ends 30 minutes after creation. |
| Search history | `product_search_sessions` stores conditions, graph state, comparisons and notes. `session_messages` stores chat turns. Queries exclude expired records after seven days. Expiry alone does not erase database rows. |
| Confirmed contacts | `product_contacts` stores a confirmed URL for reuse across workspaces. |
| Audit and diagnostics | `credential_audit_logs` records guest credential events by opaque ID. Runtime and AI diagnostics go to console logs. |
| Queue state | Redis database 0 carries Celery tasks and database 1 stores task results. The separate collector uses Redis database 2 for staged pages by default. |

## Source map

| Location | Main responsibility |
| --- | --- |
| [Frontend features](../allforoneforall/frontend/src/features) | Search, graph, product cards, comparison, notes and access screens |
| [Frontend API client](../allforoneforall/frontend/src/shared/api/assistant.ts) | Cookie-bearing requests, CSRF headers and response mapping |
| [Account backend](../allforoneforall/backend/apps/accounts) | Registration, temporary credentials and session restoration |
| [Assistant views](../allforoneforall/backend/apps/assistant/views.py) | Workspace scoping, search creation, graph requests and conversation storage |
| [Embedding service](../allforoneforall/backend/apps/catalog/services/embeddings.py) | Local FastEmbed inference and vector persistence |
| [Pipeline schema](data/schema.md) | Catalog tables, checkpoints and attempt history |
| [Compose definition](../docker-compose.yml) | Service startup order, health checks, networking and storage |

### Follow a click in the frontend

[App](../allforoneforall/frontend/src/app/App.tsx) restores access and coordinates navigation. [SearchPage](../allforoneforall/frontend/src/features/search/pages/SearchPage.tsx) coordinates the workspace. [ProductGraph](../allforoneforall/frontend/src/features/product-graph/components/ProductGraph.tsx) renders products using [cluster layout](../allforoneforall/frontend/src/features/product-graph/utils/clusterLayout.ts). Selecting a node opens the [detail panel](../allforoneforall/frontend/src/features/products/components/ProductDetailPanel.tsx) and [listed alternatives](../allforoneforall/frontend/src/features/product-graph/components/ListedAlternatives.tsx). [Notes](../allforoneforall/frontend/src/features/notes/components/SessionNotesView.tsx) and [comparison](../allforoneforall/frontend/src/features/compare/components/CompareWorkspaceView.tsx) belong to the selected search.

## Operational trade-offs

Ranking scans the category before pagination. Graph construction compares products in the requested page. Increasing category size affects search cost, while combining pages increases pairwise graph work. The first embedding request can incur a model download. The single backend can briefly return 502 during replacement. See [operations](operations/docker.md) for restart and recovery procedures.
