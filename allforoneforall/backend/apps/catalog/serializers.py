"""Translate scraper JSON records into the stable shape consumed by the UI."""

import math


def _items(value):
    return value if isinstance(value, list) else []


def to_product_record(row: dict, index: int = 0, total: int = 1) -> dict:
    raw = row.get("details") if isinstance(row.get("details"), dict) else {}
    identity = raw.get("identity") if isinstance(raw.get("identity"), dict) else {}
    overview = raw.get("overview") if isinstance(raw.get("overview"), dict) else {}
    pricing = raw.get("pricing") if isinstance(raw.get("pricing"), dict) else {}
    start = pricing.get("starting_price") if isinstance(pricing.get("starting_price"), dict) else {}
    features = raw.get("features") if isinstance(raw.get("features"), dict) else {}
    feature_entries = []
    for item in _items(features.get("catalog_entries")):
        if not isinstance(item, dict):
            continue
        points = _items(item.get("points"))
        feature_entries.append({"name": item.get("name") or "", "description": " ".join(map(str, points)), "points": points})
    who = raw.get("who_uses") if isinstance(raw.get("who_uses"), dict) else None
    company = (who or {}).get("company_size") or {}
    support = raw.get("support_and_training") if isinstance(raw.get("support_and_training"), dict) else {}
    integrations = [item.get("name", "") if isinstance(item, dict) else str(item)
                    for item in _items(raw.get("integrations"))]
    plans = []
    for item in _items(pricing.get("plans")):
        if not isinstance(item, dict):
            continue
        amount = item.get("price") if isinstance(item.get("price"), dict) else {}
        plans.append({
            "name": item.get("name") or "Plan",
            "price_label": amount.get("label") or "N/A",
            "amount": amount.get("amount"),
            "currency_symbol": amount.get("currency_symbol"),
            "billing_basis": " / ".join(_items(amount.get("billing_basis"))),
            "inclusions": _items(item.get("inclusions")),
        })
    alternatives = []
    for item in _items(raw.get("alternatives")):
        if isinstance(item, dict):
            alternatives.append({
                "name": item.get("name", ""), "url": item.get("url"),
                "starting_price_label": (item.get("starting_price") or {}).get("label")
                    if isinstance(item.get("starting_price"), dict) else None,
                "starting_price_billing": (item.get("starting_price") or {}).get("billing_basis", [])
                    if isinstance(item.get("starting_price"), dict) else [],
                "listed_pricing_options": _items(item.get("listed_pricing_options")),
            })
    angle = 2 * math.pi * index / max(total, 1) - math.pi / 2
    emb_pos = row.get("embedding_position")
    position = emb_pos if isinstance(emb_pos, dict) and "x" in emb_pos and "y" in emb_pos else {
        "x": round(50 + math.cos(angle) * 37),
        "y": round(50 + math.sin(angle) * 34),
    }
    return {
        "identity": {
            "product_id": row["product_id"], "name": row["name"],
            "url": row.get("product_url") or identity.get("url", ""),
        },
        "category": row["category"],
        "position": position,
        "embedding_neighbors": row.get("embedding_neighbors"),
        "matchedConditions": [str(i) for i in row.get("matched_conditions", [])],
        "overview": {"what_is": _items(overview.get("what_is")), "use_cases": _items(overview.get("use_cases"))},
        "pricing": {
            "free_trial": pricing.get("free_trial"), "free_version": pricing.get("free_version"),
            "starting_price_label": start.get("label") or "N/A",
            "starting_price_amount": start.get("amount"), "starting_price_billing": _items(start.get("billing_basis")),
            "plans": plans, "links": _items(pricing.get("links")),
        },
        "features": {
            "reported_feature_count": features.get("reported_feature_count") or len(feature_entries),
            "captured_feature_count": features.get("captured_feature_count") or len(feature_entries),
            "summary_points": _items(features.get("summary_points")), "catalog_entries": feature_entries,
        },
        "integrations": integrations,
        "integration_links": _items(raw.get("integrations")),
        "integration_coverage": raw.get("integration_coverage"),
        "support_and_training": {key: _items(support.get(key)) for key in ("support", "training", "deployment", "typical_users")},
        "who_uses": None if who is None else {
            "intro": who.get("intro"),
            "company_size": [{"label": name, "percent": pct} for name, pct in (company.get("values_percent") or {}).items()],
            "company_size_reviews": company.get("reviews"),
            "top_industries": _items((who.get("top_industries") or {}).get("items")),
            "top_industries_reviews": (who.get("top_industries") or {}).get("reviews"),
            "top_job_functions": _items((who.get("top_job_functions") or {}).get("items")),
            "top_job_functions_reviews": (who.get("top_job_functions") or {}).get("reviews"),
        },
        "pros_and_cons": raw.get("pros_and_cons"),
        "alternatives": alternatives,
        "source": raw.get("source"),
    }
