"""Test category resolution and exact stored-field mapping for query filters."""

import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
APP_ROOT = HERE.parents[2]
WORKSPACE_ROOT = APP_ROOT.parent
BACKEND_ROOT = APP_ROOT / "backend"
DATASET = HERE / "golden_dataset.json"
RESULTS = HERE / "results"
sys.path.insert(0, str(BACKEND_ROOT))
from apps.assistant.schemas import FILTER_FIELDS


def load_env():
    for env_path in (APP_ROOT / ".env", APP_ROOT / "backend" / ".env", WORKSPACE_ROOT / ".env"):
        if not env_path.exists():
            continue
        for raw in env_path.read_text(encoding="utf-8-sig").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key, value = key.strip().removeprefix("export ").strip(), value.strip()
            if value[:1] == value[-1:] and value[:1] in ("'", '"'):
                value = value[1:-1]
            os.environ.setdefault(key, value)


def load_categories():
    sys.path.insert(0, str(BACKEND_ROOT))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    import django
    django.setup()
    from apps.assistant.retrievers.product_catalog import list_categories
    return list_categories()


def request_filters(allowed_categories, query):
    sys.path.insert(0, str(BACKEND_ROOT))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    import django
    django.setup()
    from apps.assistant.chains.query_parser import interpret_search
    result = interpret_search(query, categories=allowed_categories)
    return {
        "corrected_query": result.corrected_query,
        "categories": result.categories,
        "filters": [item.model_dump() for item in result.conditions],
    }


def norm(value):
    text = str(value).strip().casefold().replace("&", " and ")
    text = re.sub(r"\s+", " ", text)
    return re.sub(r"\bbusinesses\b", "business", text)


def evaluate(actual, case):
    expected_categories = case.get("expected_categories", [case.get("expected_category", "")])
    actual_categories = actual.get("categories", [actual.get("category", "")])
    category_ok = [norm(value) for value in actual_categories] == [norm(value) for value in expected_categories]
    actual_filters = [
        (item.get("field"), item.get("operator"), norm(item.get("value", "")))
        for item in actual.get("filters", [])
    ]
    expected_filters = [
        (item["field"], item["operator"], norm(item["value"]))
        for item in case["expected_filters"]
    ]
    matched = [expected for expected in expected_filters if any(
        expected[0] == got[0] and expected[1] == got[1] and
        (expected[2] in got[2] or got[2] in expected[2]) for got in actual_filters
    )]
    unexpected = [got for got in actual_filters if not any(
        expected[0] == got[0] and expected[1] == got[1] and
        (expected[2] in got[2] or got[2] in expected[2]) for expected in expected_filters
    )]
    return {
        "category_match": category_ok,
        "expected_filter_count": len(expected_filters),
        "matched_filter_count": len(matched),
        "unexpected_filters": [{"field": f, "operator": op, "value": val} for f, op, val in unexpected],
        "passed": category_ok and len(matched) == len(expected_filters) and not unexpected,
    }


def main():
    load_env()
    allowed_categories = load_categories()
    golden = json.loads(DATASET.read_text(encoding="utf-8"))
    sys.path.insert(0, str(BACKEND_ROOT))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    import django
    django.setup()
    from django.conf import settings
    report = {
        "model": settings.LLM_MODEL,
        "allowed_category_count": len(allowed_categories),
        "allowed_filter_fields": FILTER_FIELDS,
        "ran_at_utc": datetime.now(timezone.utc).isoformat(),
        "cases": [],
    }
    for case in golden["cases"]:
        row = {"id": case["id"], "query": case["query"],
               "expected_categories": case.get("expected_categories", [case.get("expected_category", "")]),
               "expected_filters": case["expected_filters"]}
        try:
            row["actual"] = request_filters(allowed_categories, case["query"])
            row["evaluation"] = evaluate(row["actual"], case)
            state = "PASS" if row["evaluation"]["passed"] else "FAIL"
        except Exception as exc:
            row["error"] = str(exc)[:1200]
            state = "ERROR"
        report["cases"].append(row)
        print(f"{case['id']}: {state}")
    report["passed"] = sum(bool(row.get("evaluation", {}).get("passed")) for row in report["cases"])
    report["total"] = len(report["cases"])
    RESULTS.mkdir(exist_ok=True)
    result_path = RESULTS / "latest.json"
    result_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Result: {report['passed']}/{report['total']}; saved to {result_path}")
    return 0 if report["passed"] == report["total"] else 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (RuntimeError, OSError, json.JSONDecodeError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        raise SystemExit(1)
