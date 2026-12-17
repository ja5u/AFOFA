# Tracing behavior across the API and the interface

[Debugging index](README.md) · [Test setup](../testing/run.md)

## Repeated searches

**Symptom.** Repeating the same query created multiple entries in search history. A duplicated list item and a duplicated database record look identical on screen.

**Discriminating check.** Compare session IDs on the responses to the two requests. An unchanged ID with two list entries points to client rendering. Different IDs direct the investigation to session lookup and creation. The original response trace was not preserved.

**Current behavior.** In the [assistant views](../../allforoneforall/backend/apps/assistant/views.py), `_query_key` folds case and normalizes whitespace. The lookup compares both original and confirmed wording in the caller's active workspace. During creation, PostgreSQL transaction locks serialize requests for the same normalized keys in that workspace.

**Regression evidence.** The [API test](../../allforoneforall/backend/tests/api/test_workspace.py) stores “Find CAD” with confirmed wording “3D Architecture”. Both a whitespace and case variation and the confirmed phrase must return the stored ID. The mocked interpreter must receive zero calls. The [access tests](../../allforoneforall/backend/apps/accounts/test_access.py) check the opposite case. A guest receives a separate ID from the registered owner, and a second guest reuses the shared ID. These sequential tests do not simulate simultaneous submissions.

## Counts and citations

**Symptom.** A question about the number of products produced a short count followed by dozens of product buttons. The buttons also appeared beside a saved user message.

**How to narrow it down.** Compare the answer text, product IDs and grounded fields separately. A count can be correct while the interface still treats every product in the question as a reference. Check a live reply and the same conversation after reloading, because they use different mappings.

**Current behavior.**

- The [Q&A workflow](../../allforoneforall/backend/apps/assistant/workflows/product_qa_flow.py) counts distinct IDs directly for an unfiltered total. “How many products have a free trial?” requires filtering and must take a different path.
- The [saved-session mapper](../../allforoneforall/frontend/src/shared/api/assistant.ts) exposes matched IDs only for assistant messages with grounded fields. The [chat component](../../allforoneforall/frontend/src/features/product-graph/components/GraphChatbot.tsx) checks the same distinction before rendering buttons.
- The [component regression](../../allforoneforall/frontend/src/features/workspace.test.tsx) supplies two IDs with no grounded fields. It checks for “2 products.” and the absence of inspection buttons. The [backend test](../../allforoneforall/backend/apps/assistant/tests/test_product_qa.py) supplies 75 unique IDs and one duplicate and checks that the planner, product loader and semantic search are never called.

These checks establish the current behavior. A generic chatbot error alone is insufficient evidence of a provider quota problem.

## Run the focused checks

Use the development database settings and dependencies in the [testing guide](../testing/run.md). Start each block from the repository root.

```powershell
Set-Location allforoneforall/backend
.\.venv\Scripts\python.exe -m pytest -v tests/api/test_workspace.py apps/accounts/test_access.py apps/assistant/tests/test_product_qa.py -k "repeat or deduplicates or scope_count or access_boundaries"
```

```sh
npm --prefix allforoneforall/frontend test -- src/features/workspace.test.tsx
```
