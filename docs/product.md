# Product walkthrough

[Project home](../README.md) · [Architecture](architecture.md) · [API guide](api.md)

AFOFA helps someone move from a software requirement to a shortlist they can explain. The example below uses 3D Architecture. Available categories, product names and answers depend on the imported catalog.

## A five-minute demo

1. Choose guest access or sign in. Search for **3D Architecture Software** in the demo catalog.
2. Confirm the category and open a product. Compare it with another tool, then ask ALi “How many products are on this page?”
3. Save a note, return to history and reopen the search. Check that the note and selection are still there.

The initial Railway import contained 1,002 distinct products across 10 populated categories. The category directory had 1,001 entries, so some valid categories return empty graphs. [Check current membership counts](data/catalog.md) before diagnosing an empty result.

## 1. Choose a workspace

| Access | Who can see the work | What happens on return |
| --- | --- | --- |
| Register with name, email and password | The signed-in account | Signing in again restores its available history |
| Create a temporary account | Everyone using temporary access | New credentials reopen the same shared workspace |

A temporary account displays its generated username and password when created. The 30-minute clock starts immediately. Signing out early allows another login with the same credentials until the original deadline. At expiry, the interface returns to sign-in and the server rejects the credentials. The shared work remains available to other guests.

## 2. Review the search

Enter a request such as “3D Architecture software with a free version and a free trial.” Review the wording, categories and conditions before confirming. A free trial and an ongoing free version are separate conditions.

An active session with the same normalized original or confirmed query reopens in the current workspace. To explore a different requirement, submit a new query. Deleting a search removes its associated conversation and notes. In the guest workspace this affects other guests too.

## 3. Read the graph

Each category has its own graph and page position. A standard page holds up to 50 products. Compare two signals when deciding what to investigate.

| Signal | What it tells you |
| --- | --- |
| Matched criteria | How many of your requested conditions the available data supports |
| Nearby nodes and similarity links | Which products share capabilities with each other |
| Node size | Reported feature count |
| Free and trial badges | Which pricing options the catalog explicitly reports |
| Listed alternatives | Which alternatives the selected product record names |

A feature-rich product may still miss your most important requirement. Hover for a preview, then open the product card to check features, pricing, integrations, support and audience data. Treat **N/A** as unknown. A missing value cannot establish that a product lacks a feature.

## 4. Build a shortlist

Select up to ten products, open **Compare View** and choose the fields that matter. For the architecture example, compare trial availability, starting price and deployment options before looking at broader feature coverage.

Ask **ALi** a focused question such as “Which of these tools offer neither a free version nor a trial?” Check that the current graph contains the products you mean. A count can refer to the visible selection, which may be smaller than the entire category.

Save a useful response to **Notes**, add your own conclusions or import notes. Export any work you need beyond the seven-day search history window.

## 5. Reach the vendor

**Contact** opens a previously confirmed destination when available. Otherwise AFOFA searches for a candidate using the product name. Verify the destination before confirming it. Confirmation saves the URL for other users. Search results can be wrong, and confirmation is a user judgment.

## Data boundaries

Search results come from stored catalog records. Hosted AI requests can include query text, relevant conversation context and selected product facts. Contact discovery sends the product name to an external search service. Avoid entering confidential material into prompts or the shared workspace.

## What is available today

Graph pages are generated on demand. Reopening a search reads current catalog records using the saved search state. The seven-day history window is independent of the 30-minute guest login. Deep Analysis and automatic collection refresh remain placeholders. Background preparation of subsequent graph pages is future work.
