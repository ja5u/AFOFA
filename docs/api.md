# HTTP API guide

[Project home](../README.md) · [Architecture](architecture.md)

The local API starts at `http://127.0.0.1:8080/api/`. Use JSON, preserve trailing slashes and send cookies with requests.

## Authentication

Start with `GET /api/auth/session/`. Save the returned `csrf` token and send it in `X-CSRFToken` on POST, PATCH and DELETE, including login. Replace the token with the current value after login or logout. Django authenticates subsequent requests with the session cookie.

| Method | Path under `/api/` | Request or purpose |
| --- | --- | --- |
| GET | `health/` | Public liveness check |
| GET | `auth/session/` | Current account, remaining guest time and CSRF token |
| POST | `auth/register/` | `name`, `email`, `password` |
| POST | `auth/temporary/` | Send an empty object. Generated credentials appear once. |
| POST | `auth/login/` | `email` accepts a registered email or guest username. Include `password`. |
| POST | `auth/profile/` | Registered account name and preferences |
| POST | `auth/logout/` | End the current login |

## Search lifecycle

Send `POST /api/assistant/interpret/` with `{"query":"3D Architecture software with a free trial"}`. An existing search returns `session`. Otherwise review the suggested query, categories and filters. Use the exact category names available from `GET /api/assistant/categories/`.

Submit the reviewed values to `POST /api/assistant/sessions/create/`. The following example assumes the named category exists.

```json
{
  "original_query": "3D Architecture software with a free trial",
  "confirmed_query": "3D Architecture software with a free trial",
  "categories": ["3D Architecture Software"],
  "conditions": [{"field": "pricing.free_trial", "operator": "equals", "value": "true"}]
}
```

HTTP 201 returns `session_id`, `session` and `graphs`. A reused search returns HTTP 200 and an empty `graphs` object. Request the saved graph page separately.

| Method | Path under `/api/assistant/` | Purpose |
| --- | --- | --- |
| GET | `sessions/` | Up to 50 active searches in the current workspace |
| GET | `sessions/{id}/` | Search and conversation |
| PATCH | `sessions/{id}/` | Replace `notes` or `compare_ids`, or both. Maximum ten comparison IDs. |
| POST | `sessions/{id}/graphs/` | Send `category_slug`, one-based `page` and optional `combine_two_pages` |
| POST | `sessions/{id}/ask/` | Send `question` and `product_ids` from visited pages |
| DELETE | `sessions/{id}/` | Delete the search and linked messages |

### Ask a question about a graph

Read IDs from `graphs[category_slug].products[].identity.product_id`. Replace the example IDs with IDs from a page visited in this search, then POST to `/api/assistant/sessions/{id}/ask/`.

```json
{"question": "How many products are on this page?", "product_ids": ["example-a", "example-b"]}
```

A scope count uses distinct permitted IDs. Passing two valid IDs asks about two products even if the category has 125. The response includes `answer`, `citations` and `matched_product_ids`. Counts can have empty citations. For an executable authentication sequence, use the [Postman collection](../allforoneforall/tests/postman/AFOFA.postman_collection.json).

## Contact discovery

Send `POST /api/contacts/{product_id}/`. A stored result returns a URL. A newly discovered candidate also includes a signed token. After the user confirms the page, send the token and `"confirmed": true` to `POST /api/contacts/{product_id}/confirm/`. Tokens expire after 30 minutes.

## Troubleshooting

- **400** — Check category names, required fields and product scope.
- **401 or 403** — Check credentials, session expiry, cookies and CSRF.
- **404** — A session may have expired, been deleted or belong to another workspace.
- **429** — Wait before repeating authentication attempts.
- **503** — Check provider configuration and availability.

See [account handlers](../allforoneforall/backend/apps/accounts/views.py), [assistant routes](../allforoneforall/backend/apps/assistant/urls.py) and [contact handlers](../allforoneforall/backend/apps/contacts/views.py).
