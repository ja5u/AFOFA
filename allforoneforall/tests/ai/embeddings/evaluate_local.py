"""Evaluate the application's actual embedding model on labeled description pairs."""
import json
import os
import sys
from pathlib import Path

import django
from run_test import cosine, metrics

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "backend"))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
django.setup()

from django.conf import settings
from apps.catalog.services.embeddings import _model


def main():
    pairs = json.loads((HERE / "golden_dataset.json").read_text(encoding="utf-8"))["pairs"]
    texts = [row[key] for row in pairs for key in ("description_a", "description_b")]
    vectors = list(_model().embed(texts))
    if len(vectors) != len(texts) or any(len(v) != settings.EMBEDDING_DIMENSIONS for v in vectors):
        raise ValueError("Unexpected embedding count or dimension")
    scores = [float(cosine(a.tolist(), b.tolist())) for a, b in zip(vectors[::2], vectors[1::2])]
    cutoff = settings.EMBEDDING_MATCH_CUTOFF
    report = {
        "model": settings.EMBEDDING_MODEL,
        "cutoff": cutoff,
        "metrics": metrics(scores, [row["label"] for row in pairs], cutoff),
        "errors": [row["id"] for row, score in zip(pairs, scores)
                   if (score >= cutoff) != (row["label"] == "similar")],
    }
    output = HERE / "results" / "local.json"
    output.parent.mkdir(exist_ok=True)
    output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(report)


if __name__ == "__main__":
    main()
