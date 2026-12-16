"""Evaluate exact conditions on the session's PostgreSQL records before semantic retrieval."""
import json
import operator
import re
from decimal import Decimal, InvalidOperation

from apps.assistant.schemas import Citation, ProductAnswer

OPTIONS = {"support", "training", "deployment", "typical_users"}
COMPARISONS = {"lt": operator.lt, "lte": operator.le, "gt": operator.gt, "gte": operator.ge}


def normal(text):
    return " ".join(re.findall(r"\w+", str(text).casefold()))


def _condition(details, condition):
    """Return (match, source field, evidence). Unknown is never a negative match."""
    field, op, value = condition.field, condition.operator, condition.value.strip()
    pricing = details.get("pricing") or {}
    if field == "price":
        price = pricing.get("starting_price") or {}
        if op not in COMPARISONS:
            raise ValueError("Price needs a comparator")
        try:
            match = COMPARISONS[op](Decimal(str(price.get("amount"))), Decimal(value.lstrip("$€£")))
        except InvalidOperation:
            match = None
        return match, "pricing", price
    if op not in ("yes", "no"):
        raise ValueError("Availability needs a yes or no condition")
    expected = op == "yes"
    if field in ("free_trial", "free_version"):
        actual = pricing.get(field)
        return (actual is expected if isinstance(actual, bool) else None), "pricing", {field: actual}
    target = normal(value)
    if not target:
        raise ValueError("Missing option name")
    if field == "integration":
        for item in details.get("integrations") or []:
            name = item.get("name") if isinstance(item, dict) else item
            if normal(name) == target:
                return expected, "integrations", name
        return None, "integrations", None
    path = "support_and_training." + field
    options = (details.get("support_and_training") or {}).get(field) or []
    for item in options:
        if not isinstance(item, dict):
            continue
        label = normal(item.get("label"))
        if label == target or (len(target) >= 3 and f" {target} " in f" {label} "):
            actual = item.get("available")
            return (actual is expected if isinstance(actual, bool) else None), path, item
    return None, path, None


def filter_records(products, plan):
    matches, citations, unknown = [], [], 0
    for p in products:
        checks = [_condition(p["details"], c) for c in plan.conditions]
        results = [check[0] for check in checks]
        if plan.combine == "any" and checks:
            match = True if True in results else None if None in results else False
        else:
            match = False if False in results else None if None in results else True
        if match is None:
            unknown += 1
        if not match:
            continue
        matches.append(p)
        evidence = {}
        for ok, path, fact in checks:
            if ok:
                evidence.setdefault(path, []).append(fact)
        if not evidence:
            evidence["identity.name"] = [p["name"]]
        for path, facts in evidence.items():
            citations.append(Citation(product_id=p["product_id"], product_name=p["name"], field=path,
                                      evidence=json.dumps(facts, ensure_ascii=False)[:600]))
    return matches, citations, unknown


def list_answer(matches, citations, total, unknown, count_only=False):
    text = f"{len(matches)} of {total} products match."
    if unknown:
        text += f" Insufficient information for {unknown}."
    if matches and not count_only:
        names = ", ".join(p["name"] for p in matches)
        text += "\n" + (names if len(names) <= 3800 else names[:3799] + "…")
    return ProductAnswer(answer=text, citations=citations)


def field_answer(products, plan):
    """Show the actual values, including explicit negatives, for named comparisons."""
    rows, citations = [], []
    for product in products:
        values = []
        for condition in plan.conditions:
            label = condition.value or condition.field.replace("_", " ").capitalize()
            if condition.field == "integration":
                label += " integration"
            if condition.field == "price":
                price = (product["details"].get("pricing") or {}).get("starting_price") or {}
                path, fact = "pricing", price
                value = " · ".join(filter(None, [price.get("label"), *(price.get("billing_basis") or [])]))
            else:
                match, path, fact = _condition(product["details"], condition)
                value = "" if match is None else "Yes" if match == (condition.operator == "yes") else "No"
            if value:
                citations.append(Citation(product_id=product["product_id"], product_name=product["name"],
                                          field=path, evidence=json.dumps(fact, ensure_ascii=False)[:600]))
            values.append(f"{label}: {value or 'N/A'}")
        rows.append(product["name"] + " — " + ", ".join(values))
    text = "\n".join(rows)
    if len(text) > 4000:
        text = text[:3900].rsplit("\n", 1)[0] + "\nSelect fewer products for more detail."
    return ProductAnswer(answer=text, citations=citations, not_in_catalog=not citations)


def facts_for(product, topics, feature_query, hits):
    details = product["details"]
    facts = {}
    for topic in topics:
        if topic in OPTIONS:
            facts["support_and_training." + topic] = (details.get("support_and_training") or {}).get(topic)
        elif topic == "pricing":
            pricing = details.get("pricing") or {}
            facts["pricing"] = {k: pricing[k] for k in ("free_trial", "free_version", "starting_price")
                                if pricing.get(k) is not None}
        elif topic == "plans":
            facts["pricing.plans"] = (details.get("pricing") or {}).get("plans")
        elif topic in ("pros", "cons"):
            facts["pros_and_cons." + topic] = (details.get("pros_and_cons") or {}).get(topic)
        elif topic == "overview":
            facts["overview.what_is"] = (details.get("overview") or {}).get("what_is")
        elif topic in ("integrations", "alternatives"):
            facts[topic] = [i.get("name") if isinstance(i, dict) else i for i in details.get(topic) or []]
        elif topic == "features":
            entries = (details.get("features") or {}).get("catalog_entries") or []
            query = normal(feature_query)
            exact = [f for f in entries if isinstance(f, dict) and normal(f.get("name", ""))
                     and f" {normal(f['name'])} " in f" {query} "]
            facts["features.catalog_entries"] = exact or hits or ([] if query else entries[:8])
        elif topic == "who_uses":
            facts[topic] = details.get(topic)
    return {k: v for k, v in facts.items() if v}

