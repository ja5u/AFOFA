# AFOFA · AllForOneForAll

AFOFA helps people choose software. Describe a task, review the suggested filters, explore a graph of related products and save a shortlist with comparisons and notes. The assistant, ALi, answers questions about products in the search.

> **Try it** · “I need 3D architecture software with a free trial and email support.”

[Open the Railway demo](https://frontend-production-8ba845c5.up.railway.app/) · [Run locally](docs/operations/docker.md) · [Follow the walkthrough](docs/product.md)

The demo uses a limited catalog and trial hosting. Guests share an editable workspace for their searches. Use a registered account for private work. **A fresh checkout contains no catalog data.** [Import a catalog](docs/data/catalog.md) before testing search.

## Documentation

| Start here | What you’ll find |
| --- | --- |
| [Product walkthrough](docs/product.md) | Login, search, graphs, comparison, chat, notes and vendor contact |
| [Architecture and technology](docs/architecture.md) | Stack, service communication, request flow and code map |
| [HTTP API](docs/api.md) | Cookies, CSRF, request examples, response codes and access rules |
| [Local setup](docs/operations/docker.md) · [Railway deployment](docs/operations/railway.md) | Configuration, startup, verification, backups and redeployment |
| [Collection](docs/data/collection.md) · [Catalog import](docs/data/catalog.md) · [Database schema](docs/data/schema.md) | How products reach the app, how scraping resumes and where data lives |
| [Run tests](docs/testing/run.md) · [Strategy and results](docs/testing/strategy.md) | CI, test commands, coverage, AI evaluation and gaps |
| [Debugging and logs](docs/debugging/README.md) | How to diagnose an issue and reproduce six past investigations |

## Repository layout

| Directory | Contents |
| --- | --- |
| [allforoneforall](allforoneforall/) | React frontend, Django backend and application-level tests |
| [data_scraping_pipeline_v2](data_scraping_pipeline_v2/) | Separate catalog collector and extraction tests |
| [docker](docker/) | PostgreSQL initialization for [Compose](docker-compose.yml) |
| [.github/workflows](.github/workflows/) | GitHub Actions checks |
| [docs](docs/) | All project guides and engineering notes |
