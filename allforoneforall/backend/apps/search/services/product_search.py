"""Deterministic filtering and N, N-1, ... ranking over catalog facts."""

import re

from django.conf import settings

from apps.assistant.retrievers.product_catalog import products_for_category, semantic_scores_for_text


def _normal(value) -> str:
    normalized = " ".join(str(value or "").casefold().replace("&", "and").split())
    return re.sub(r"\bbusinesses\b", "business", normalized)


def _feature_count(details: dict) -> int:
    features = details.get("features") or {}
    return int(features.get("reported_feature_count") or len(features.get("catalog_entries") or []))


def _field_values(product: dict, field: str) -> list:
    details = product["details"] if isinstance(product.get("details"), dict) else {}
    if field == "identity.name":
        return [product["name"]]
    if field == "features.catalog_entries":
        result = []
        for item in (details.get("features") or {}).get("catalog_entries") or []:
            if isinstance(item, dict):
                result.extend([item.get("name", ""), *(item.get("points") or [])])
        return result
    if field == "integrations":
        return [item.get("name", "") if isinstance(item, dict) else item
                for item in details.get("integrations") or []]
    if field.startswith("support_and_training."):
        section = field.rsplit(".", 1)[1]
        items = (details.get("support_and_training") or {}).get(section) or []
        return [item.get("label", "") for item in items if isinstance(item, dict) and item.get("available") is True]
    who = details.get("who_uses") or {}
    if field == "who_uses.company_size.values_percent":
        return list(((who.get("company_size") or {}).get("values_percent") or {}).keys())
    if field == "who_uses.top_industries.items":
        return [x.get("label", "") for x in ((who.get("top_industries") or {}).get("items") or []) if isinstance(x, dict)]
    if field == "who_uses.top_job_functions.items":
        return [x.get("label", "") for x in ((who.get("top_job_functions") or {}).get("items") or []) if isinstance(x, dict)]
    return []


def _matches(product: dict, condition: dict, semantic_score: float | None = None) -> bool:
    field, operator, value = condition["field"], condition["operator"], condition["value"]
    details = product["details"] if isinstance(product.get("details"), dict) else {}
    if operator == "semantic_match" and semantic_score is not None:
        return semantic_score >= settings.EMBEDDING_MATCH_CUTOFF
    if field in {"pricing.free_trial", "pricing.free_version"}:
        expected = _normal(value) in {"true", "yes", "available"}
        actual = (details.get("pricing") or {}).get(field.rsplit(".", 1)[1])
        return actual is expected
    if field == "pricing.starting_price.amount":
        price = (details.get("pricing") or {}).get("starting_price") or {}
        actual = price.get("amount")
        if actual is None:
            return False
        try:
            expected = float(re.sub(r"[^0-9.]", "", value))
            return actual <= expected if operator == "lte" else actual >= expected
        except (TypeError, ValueError):
            return False
    if operator in {"available", "unavailable"} and field.startswith("support_and_training."):
        section = field.rsplit(".", 1)[1]
        items = (details.get("support_and_training") or {}).get(section) or []
        target = _normal(value)
        expected_availability = operator == "available"
        return any(
            _normal(item.get("label")) == target and item.get("available") is expected_availability
            for item in items if isinstance(item, dict)
        )
    values = [_normal(item) for item in _field_values(product, field)]
    needle = _normal(value)
    if not needle:
        return False
    if operator == "equals":
        return any(item == needle for item in values)
    return any(needle in item or item in needle for item in values if item)


def _category_relevance(product: dict) -> int:
    """Rank core category products ahead of tangential multi-category listings."""
    category_name = str(product.get("category") or "")
    cat_core = re.sub(r"\s+software$", "", _normal(category_name)).strip()
    if not cat_core:
        return 0
    details = product["details"] if isinstance(product.get("details"), dict) else {}
    overview = details.get("overview") if isinstance(details.get("overview"), dict) else {}
    if not overview:
        return 0

    name_norm = _normal(product.get("name") or "")
    use_cases = [
        _normal(item.get("name"))
        for item in (overview.get("use_cases") or [])
        if isinstance(item, dict) and item.get("name")
    ]
    what_is = _normal(" ".join(str(x) for x in (overview.get("what_is") or [])[:2]))
    tokens = [tok for tok in cat_core.split() if len(tok) > 1]

    in_name = cat_core in name_norm or (bool(tokens) and all(tok in name_norm for tok in tokens))
    in_what_is = cat_core in what_is or (bool(tokens) and all(tok in what_is for tok in tokens))
    uc_index = next(
        (idx for idx, uc in enumerate(use_cases) if cat_core == uc or cat_core in uc or uc in cat_core),
        None,
    )

    # Multi-category enterprise suites listing 12+ domains without naming this category drop lower.
    if len(use_cases) > 12 and not in_name and not in_what_is:
        return 1
    if in_name or in_what_is or (uc_index is not None and uc_index <= 1 and len(use_cases) <= 10):
        return 3
    if uc_index is not None:
        return 2
    return 1


def search_category(slug: str, conditions: list[dict], page: int = 1, page_size: int = 50,
                    combine_two_pages: bool = False) -> dict:
    if page < 1:
        raise ValueError("Page must be at least 1.")
    page_size = min(max(1, page_size), 50)
    rows = products_for_category(slug)
    product_ids = [row["product_id"] for row in rows]
    semantic_scores: dict[tuple[str, int], float] = {}
    for index, condition in enumerate(conditions):
        if condition["operator"] == "semantic_match" and product_ids:
            scores = semantic_scores_for_text(product_ids, condition["value"])
            semantic_scores.update({(pid, index): score for pid, score in scores.items()})

    ranked = []
    for row in rows:
        matched = [
            index for index, condition in enumerate(conditions)
            if _matches(row, condition, semantic_scores.get((row["product_id"], index)))
        ]
        row["matched_conditions"] = matched
        row["feature_count"] = _feature_count(row["details"])
        row["category_relevance"] = _category_relevance(row)
        ranked.append(row)
    ranked.sort(
        key=lambda row: (
            -len(row["matched_conditions"]),
            -row["category_relevance"],
            -row["feature_count"],
            row["name"].casefold(),
        )
    )
    actual_size = page_size * (2 if combine_two_pages else 1)
    start = (page - 1) * page_size
    total = len(ranked)
    selected = ranked[start:start + actual_size]
    return {
        "category": rows[0]["category"] if rows else slug.replace("_", " ").title(),
        "category_slug": slug,
        "page": page,
        "page_size": actual_size,
        "total_products": total,
        "total_pages": (total + page_size - 1) // page_size,
        "products": selected,
    }
