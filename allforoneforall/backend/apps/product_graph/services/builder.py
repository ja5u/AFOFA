"""Build an embedding-driven category graph for the requested 50-result page."""

from __future__ import annotations

import logging
from typing import Any

import numpy as np
from django.conf import settings
from django.db import connection

logger = logging.getLogger("afofa.ai")


def _load_product_vectors(product_ids: list[str]) -> dict[str, np.ndarray]:
    if not product_ids:
        return {}
    try:
        with connection.cursor() as cursor:
            cursor.execute(
                """SELECT product_id, AVG(embedding)::text
                     FROM product_feature_embeddings
                    WHERE product_id = ANY(%s) AND embedding_model = %s
                    GROUP BY product_id""",
                [product_ids, settings.EMBEDDING_MODEL],
            )
            rows = cursor.fetchall()
    except Exception as exc:
        logger.warning("embedding_graph_query_skipped", extra={"ai_error_type": type(exc).__name__})
        return {}

    vectors: dict[str, np.ndarray] = {}
    for product_id, raw_vec in rows:
        if not raw_vec:
            continue
        arr = np.fromstring(str(raw_vec).strip("[]"), sep=",", dtype=np.float32)
        if arr.size == 0:
            continue
        norm = float(np.linalg.norm(arr))
        if norm > 0:
            vectors[str(product_id)] = arr / norm
    return vectors


def attach_embedding_graph_data(products: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Merge similar feature profiles and emit a tree for each compact group."""
    if len(products) < 2:
        return []
    ids = [str(row["product_id"]) for row in products]
    vectors = _load_product_vectors(ids)
    features = [
        {entry["name"].strip().casefold()
         for entry in ((row.get("details") or {}).get("features") or {}).get("catalog_entries") or []
         if isinstance(entry, dict) and (entry.get("name") or "").strip()}
        for row in products
    ]
    scores = np.zeros((len(ids), len(ids)))
    for i, left in enumerate(features):
        for j in range(i):
            right = features[j]
            if not left or not right:
                continue
            overlap = 2 * len(left & right) / (len(left) + len(right))
            a, b = vectors.get(ids[i]), vectors.get(ids[j])
            score = overlap
            if a is not None and b is not None:
                # Average vectors can be close even when few capabilities overlap.
                score = (overlap + float(np.clip(a @ b, 0, 1))) / 2
            scores[i, j] = scores[j, i] = score

    groups = [[i] for i in range(len(ids))]
    edges = []
    # Average linkage avoids joining two groups through one unusually strong pair.
    while True:
        best = None
        highest = settings.EMBEDDING_MATCH_CUTOFF
        for i, left in enumerate(groups):
            for j in range(i):
                right = groups[j]
                if len(left) + len(right) > 9:
                    continue
                mean = sum(scores[a, b] for a in left for b in right) / (len(left) * len(right))
                if mean >= highest and (best is None or mean > highest):
                    highest, best = mean, (i, j)
        if best is None:
            break
        i, j = best
        a, b = max(((a, b) for a in groups[i] for b in groups[j]), key=lambda pair: scores[pair])
        edges.append({"source": ids[a], "target": ids[b],
                      "similarity": round(float(scores[a, b]), 3), "kind": "similar"})
        groups[j].extend(groups.pop(i))
    return edges

