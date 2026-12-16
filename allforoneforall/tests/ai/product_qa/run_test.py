"""Evaluate the implemented LangGraph catalog Q&A flow against reviewed examples."""

import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
APP_ROOT = HERE.parents[2]
BACKEND_ROOT = APP_ROOT / "backend"
DATASET = HERE / "golden_dataset.json"
RESULTS = HERE / "results"


def load_env():
    for env_path in (BACKEND_ROOT / ".env", APP_ROOT / ".env", APP_ROOT.parent / ".env"):
        if not env_path.exists():
            continue
        for raw in env_path.read_text(encoding="utf-8-sig").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            value = value.strip().strip("\"'")
            os.environ.setdefault(key.strip().removeprefix("export "), value)


def main():
    load_env()
    sys.path.insert(0, str(BACKEND_ROOT))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    import django
    django.setup()
    from django.conf import settings
    from apps.assistant.workflows.product_qa_flow import answer_product_question

    dataset = json.loads(DATASET.read_text(encoding="utf-8"))
    report = {"model": settings.LLM_MODEL, "ran_at_utc": datetime.now(timezone.utc).isoformat(), "cases": []}
    for case in dataset["cases"]:
        row = {key: case[key] for key in ("id", "question", "expected_fields", "expected_product_ids", "answerable")}
        try:
            answer, _ = answer_product_question(case["question"], case["product_ids"])
            fields = {citation.field for citation in answer.citations}
            product_ids = {citation.product_id for citation in answer.citations}
            expected_fields = set(case["expected_fields"])
            expected_products = set(case["expected_product_ids"])
            if case["answerable"]:
                passed = bool(fields & expected_fields) and expected_products.issubset(product_ids) and not answer.not_in_catalog
            else:
                passed = answer.not_in_catalog and not answer.citations
            row.update({
                "answer": answer.answer,
                "not_in_catalog": answer.not_in_catalog,
                "citations": [item.model_dump() for item in answer.citations],
                "passed": passed,
            })
        except Exception as exc:
            row.update({"error": f"{type(exc).__name__}: {str(exc)[:500]}", "passed": False})
        report["cases"].append(row)
        print(f"{case['id']}: {'PASS' if row['passed'] else 'FAIL'}")

    report["passed"] = sum(bool(row["passed"]) for row in report["cases"])
    report["total"] = len(report["cases"])
    RESULTS.mkdir(exist_ok=True)
    result_path = RESULTS / "latest.json"
    result_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Result: {report['passed']}/{report['total']}; saved to {result_path}")
    return 0 if report["passed"] == report["total"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
