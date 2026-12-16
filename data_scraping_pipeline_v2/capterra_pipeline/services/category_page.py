from __future__ import annotations

from dataclasses import asdict

from ..domain.errors import BlockedError, ParseError, PermanentFetchError, TransientFetchError
from ..domain.models import ProductCard
from ..infra.fetcher import PlaywrightFetcher


def _records_by_id(value) -> dict[str, dict]:
    if isinstance(value, dict):
        return {str(pid): record for pid, record in value.items() if isinstance(record, dict)}
    records = {}
    for record in value or []:
        if not isinstance(record, dict):
            continue
        pid = record.get("identity", {}).get("product_id")
        if pid:
            records[str(pid)] = record
    return records


def _error_details(exc):
    detail = f"{type(exc).__name__}: {exc}"
    text = str(exc).lower()
    error_type = ("BLOCKED" if isinstance(exc, BlockedError) else
                  "TIMEOUT" if "timeout" in type(exc).__name__.lower() or "timeout" in text else
                  "PARSE_ERROR" if isinstance(exc, ParseError) or any(
                      marker in text for marker in ("incomplete", "unexpected product", "no products", "parse")) else
                  "PAGE_LOAD" if isinstance(exc, (TransientFetchError, PermanentFetchError)) else "UNKNOWN")
    http_status = next((int(token) for token in str(exc).split() if token.isdigit() and
                        int(token) in (403, 404, 408, 429, 500, 502, 503, 504)), None)
    return detail, error_type, http_status


def _commit(repo, attempt, category, number, cards, paths, total, reached_end, error,
            sampled, records, stager, retry_at_for_error):
    detail = error_type = http_status = None
    if error is not None:
        detail, error_type, http_status = _error_details(error)
    retry_at = retry_at_for_error(error) if error is not None and retry_at_for_error else None

    staged = None
    if stager is not None:
        payload = {
            "attempt_id": attempt,
            "category_id": category.id,
            "page": number,
            "cards": [asdict(card) for card in cards],
            "valid_product_ids": list(paths),
            "records": records,
            "total": total,
            "reached_end": bool(reached_end),
            "error": detail,
            "error_type": error_type,
            "http_status": http_status,
            "sampled": bool(sampled),
            "retry_at": retry_at.isoformat() if retry_at else None,
        }
        staged = stager.stage(payload)
    try:
        kwargs = dict(pass_id=None, records=records, error_type=error_type,
                      http_status=http_status)
        if stager is not None:
            kwargs["retry_at"] = retry_at
        repo.finish_page_attempt(attempt, category.id, number, cards, paths, total,
                                 reached_end, detail, sampled=sampled, **kwargs)
    except Exception:
        if staged is not None:
            stager.release(staged)
        raise
    if staged is not None:
        stager.acknowledge(staged)


def collect_page(repo, store, category, number, fetch, pass_id=None, known_total=None,
                 attempt_id=None, stager=None, retry_at_for_error=None):
    """Fetch a page, stage its records, and checkpoint the page atomically in the repo."""
    previous = repo.page_history(category.id, number, completed_only=True, pass_id=pass_id)
    if previous:
        return previous[0]["total_pages"], bool(previous[0]["reached_end"])
    if attempt_id is None:
        attempt = repo.start_page_attempt(category.id, number, pass_id)
    else:
        attempt = repo.start_page_attempt(category.id, number, pass_id, attempt_id=attempt_id)
    cards, paths, total = [], {}, None
    result = {}
    records = {}
    end = False
    sampled = False
    error = None

    try:
        saved = repo.saved_ids(category.id, pass_id)
        cards, total, result = fetch(category.url, number, saved)
        records = _records_by_id(result.get("records", []))
        by_id = {card.product_id: card for card in cards}
        for pid, record in records.items():
            if pid not in by_id or pid in paths:
                raise ParseError(f"Unexpected product ID {pid} on page {number}")
            previous_product = repo.get_product(category.id, pid) if pass_id is not None else None
            # PostgreSQL stores the canonical product JSON in JSONB; SQLite keeps
            # its existing per-product JSON artifact behavior.
            paths[pid] = (store.save_record(category.slug, by_id[pid], record,
                                            previous_product.file_path if previous_product else None)
                          if store is not None else None)
        if fetch_error := result.get("error"):
            PlaywrightFetcher._check_status(fetch_error["status"], fetch_error["url"])
            raise TransientFetchError(f"{fetch_error['url']}: {fetch_error['message']}")
        if not cards and (number == 1 or known_total and number <= known_total):
            raise ParseError(f"No products on expected page {number} of {category.url}")
        if by_id.keys() - saved - paths.keys():
            raise ParseError("Browser returned an incomplete listing page")
        end = not cards or (total is not None and number >= total)
        if cards and total is None and number > 1 and by_id.keys() == repo.previous_page_ids(category.id, number, pass_id):
            if result.get("has_next"):
                raise ParseError(f"Repeated product list on page {number} with an enabled Next link")
            end = True
        sampled = bool(result.get("sample_limited", False))
    except Exception as exc:
        error = exc

    _commit(repo, attempt, category, number, cards, paths, total, end, error,
            sampled, records, stager, retry_at_for_error)
    if error is not None:
        raise error
    return total, end
