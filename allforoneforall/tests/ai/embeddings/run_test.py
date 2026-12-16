"""Compare OpenRouter embedding candidates on the labeled description pairs."""

import json
import math
import os
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path


HERE = Path(__file__).resolve().parent
APP_ROOT = HERE.parents[2]
WORKSPACE_ROOT = APP_ROOT.parent
DATASET = HERE / "golden_dataset.json"
RESULTS = HERE / "results"
ENDPOINT = "https://openrouter.ai/api/v1/embeddings"
MODELS = [
    "openai/text-embedding-3-small",
    "qwen/qwen3-embedding-8b",
    "baai/bge-m3",
]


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


def embed(api_key, model, texts):
    payload = {"model": model, "input": texts}
    request = urllib.request.Request(ENDPOINT, data=json.dumps(payload).encode(), headers={
        "Authorization": f"Bearer {api_key}", "Content-Type": "application/json",
        "HTTP-Referer": "https://localhost/allforoneforall-ai-eval", "X-Title": "Embedding evaluation",
    })
    try:
        with urllib.request.urlopen(request, timeout=90) as response:
            result = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "replace")[:800].replace(api_key, "[redacted]")
        raise RuntimeError(f"HTTP {e.code}: {detail}") from None
    except urllib.error.URLError as e:
        raise RuntimeError(f"Network request failed: {getattr(e, 'reason', 'unknown')}") from None
    vectors = result.get("data") or []
    vectors.sort(key=lambda item: item.get("index", 0))
    if len(vectors) != len(texts):
        raise RuntimeError(f"Expected {len(texts)} vectors, got {len(vectors)}.")
    return [row["embedding"] for row in vectors], result.get("usage")


def cosine(left, right):
    dot = sum(a * b for a, b in zip(left, right))
    norm_left = math.sqrt(sum(a * a for a in left))
    norm_right = math.sqrt(sum(b * b for b in right))
    return dot / (norm_left * norm_right) if norm_left and norm_right else 0.0


def metrics(scores, labels, cutoff):
    predicted = [score >= cutoff for score in scores]
    expected = [label == "similar" for label in labels]
    tp = sum(p and y for p, y in zip(predicted, expected))
    fp = sum(p and not y for p, y in zip(predicted, expected))
    fn = sum(not p and y for p, y in zip(predicted, expected))
    tn = sum(not p and not y for p, y in zip(predicted, expected))
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {"true_positive": tp, "false_positive": fp, "false_negative": fn, "true_negative": tn,
            "precision": round(precision, 4), "recall": round(recall, 4), "f1": round(f1, 4),
            "accuracy": round((tp + tn) / len(labels), 4)}


def main():
    load_env()
    api_key = os.getenv("OPENROUTER_API_KEY") or os.getenv("OPENROUTER_KEY")
    if not api_key:
        raise RuntimeError("Add OPENROUTER_API_KEY to the environment or workspace .env.")
    golden = json.loads(DATASET.read_text(encoding="utf-8"))
    pairs = golden["pairs"]
    texts = list(dict.fromkeys(text for pair in pairs for text in (pair["description_a"], pair["description_b"])))
    text_index = {text: i for i, text in enumerate(texts)}
    cutoff = float(golden["similarity_cutoff"])
    report = {
        "provider": "OpenRouter", "cutoff": cutoff, "cutoff_status": "provisional fixed cutoff",
        "text_embedded": golden["embedding_text"], "golden_pair_count": len(pairs),
        "ran_at_utc": datetime.now(timezone.utc).isoformat(), "models": {},
    }
    for model in MODELS:
        entry = {"status": "error"}
        try:
            vectors, usage = embed(api_key, model, texts)
            pair_scores = []
            for pair in pairs:
                score = cosine(vectors[text_index[pair["description_a"]]], vectors[text_index[pair["description_b"]]])
                pair_scores.append({"id": pair["id"], "expected": pair["label"], "similarity": round(score, 6), "predicted": "similar" if score >= cutoff else "different"})
            entry = {
                "status": "ok", "dimensions": len(vectors[0]), "usage": usage,
                "metrics_at_cutoff": metrics([x["similarity"] for x in pair_scores], [x["expected"] for x in pair_scores], cutoff),
                "pairs": pair_scores,
            }
        except Exception as exc:
            entry["error"] = str(exc)[:1200]
        report["models"][model] = entry
        print(f"{model}: {entry['status']}")
    RESULTS.mkdir(exist_ok=True)
    result_path = RESULTS / "latest.json"
    result_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    successful = sum(value["status"] == "ok" for value in report["models"].values())
    print(f"Embedding models succeeded: {successful}/{len(MODELS)}; results saved to {result_path}")
    return 0 if successful else 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (RuntimeError, OSError, json.JSONDecodeError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        raise SystemExit(1)
