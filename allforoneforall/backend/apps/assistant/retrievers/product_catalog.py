"""Read product and category facts from the scraper-owned PostgreSQL schema."""

import re
import json
from functools import lru_cache

from django.db import connection


def _decode_product_details(raw) -> dict:
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str):
        try:
            decoded = json.loads(raw)
        except (TypeError, ValueError):
            return {}
        return decoded if isinstance(decoded, dict) else {}
    return {}


def list_categories() -> list[dict[str, str]]:
    with connection.cursor() as cursor:
        cursor.execute("SELECT name, slug FROM categories WHERE is_active = TRUE ORDER BY source_position")
        return [{"name": row[0], "slug": row[1]} for row in cursor.fetchall()]


@lru_cache(maxsize=1)
def _category_vectors(category_keys: tuple[tuple[str, str], ...]):
    """Cache local vectors for category labels so model prompts need only likely choices."""
    from apps.catalog.services.embeddings import _model

    labels = [name for name, _slug in category_keys]
    return list(_model().embed(labels, batch_size=64))


def rank_category_candidates(query: str, categories: list[dict[str, str]], limit: int = 40) -> list[dict[str, str]]:
    """Shortlist category labels lexically and semantically before calling the hosted LLM."""
    if len(categories) <= limit:
        return categories

    def normalized(text: str) -> str:
        return " ".join(re.findall(r"[a-z0-9]+", text.casefold()))

    stop_words = {"a", "an", "and", "for", "i", "in", "is", "me", "of", "on", "or", "software", "the", "to", "with"}
    query_key = normalized(query)
    query_tokens = set(query_key.split()) - stop_words
    exact = []
    lexical = []
    for item in categories:
        name_key = normalized(item["name"])
        core_key = re.sub(r"\s+software$", "", name_key)
        if core_key and core_key in query_key:
            exact.append(item)
        name_tokens = set(core_key.split()) - stop_words
        overlap = len(query_tokens & name_tokens)
        if overlap:
            lexical.append((overlap / max(1, len(name_tokens)), overlap, item))
    lexical.sort(key=lambda row: (-row[0], -row[1], row[2]["name"].casefold()))

    keys = tuple((item["name"], item["slug"]) for item in categories)
    from apps.catalog.services.embeddings import _model

    model = _model()
    query_vector = next(model.query_embed(query))
    query_vector = query_vector.tolist() if hasattr(query_vector, "tolist") else query_vector
    vectors = _category_vectors(keys)
    query_norm = sum(value * value for value in query_vector) ** 0.5 or 1.0
    semantic = []
    for item, vector in zip(categories, vectors, strict=True):
        vector_values = vector.tolist() if hasattr(vector, "tolist") else vector
        vector_norm = sum(float(value) ** 2 for value in vector_values) ** 0.5 or 1.0
        similarity = sum(float(left) * float(right) for left, right in zip(query_vector, vector_values, strict=True)) / (query_norm * vector_norm)
        semantic.append((similarity, item))
    semantic.sort(key=lambda row: (-row[0], row[1]["name"].casefold()))

    candidates: dict[str, dict[str, str]] = {}
    for item in exact:
        candidates[item["slug"]] = item
    for _ratio, _overlap, item in lexical[: max(0, limit // 2)]:
        candidates[item["slug"]] = item
    for _similarity, item in semantic[: max(0, limit - len(candidates))]:
        candidates[item["slug"]] = item
    return list(candidates.values())


def products_for_category(slug: str) -> list[dict]:
    with connection.cursor() as cursor:
        cursor.execute(
            """SELECT c.name, c.slug, p.product_id, p.name, p.slug, p.product_url,
                      p.product_details
                 FROM categories c
                 JOIN product_categories pc USING (category_id)
                 JOIN products p USING (product_id)
                WHERE c.slug = %s AND c.is_active = TRUE
                ORDER BY p.name, p.product_id""",
            [slug],
        )
        return [
            {
                "category": row[0], "category_slug": row[1], "product_id": row[2],
                "name": row[3], "slug": row[4], "product_url": row[5],
                "details": _decode_product_details(row[6]),
            }
            for row in cursor.fetchall()
        ]


def products_by_ids(product_ids: list[str]) -> list[dict]:
    if not product_ids:
        return []
    with connection.cursor() as cursor:
        cursor.execute(
            """SELECT c.name, c.slug, p.product_id, p.name, p.slug, p.product_url,
                      p.product_details
                 FROM products p
                 JOIN product_categories pc USING (product_id)
                 JOIN categories c USING (category_id)
                WHERE p.product_id = ANY(%s)
                ORDER BY p.name, c.name""",
            [product_ids],
        )
        seen: set[str] = set()
        rows = []
        for row in cursor.fetchall():
            if row[2] in seen:
                continue
            seen.add(row[2])
            rows.append({
                "category": row[0], "category_slug": row[1], "product_id": row[2],
                "name": row[3], "slug": row[4], "product_url": row[5],
                "details": _decode_product_details(row[6]),
            })
        return rows


def matching_product_ids_for_text(product_ids: list[str], text: str, limit: int = 30) -> list[dict]:
    """Return the nearest stored feature descriptions for a Q&A query."""
    if not product_ids or not text.strip():
        return []

    from apps.catalog.services.embeddings import _model
    from django.conf import settings

    vector = next(_model().query_embed(text)).tolist()
    vector_literal = "[" + ",".join(str(float(value)) for value in vector) + "]"
    with connection.cursor() as cursor:
        cursor.execute(
            """SELECT product_id, feature_name, feature_description,
                      1 - (embedding <=> %s::vector) AS similarity
                 FROM product_feature_embeddings
                WHERE product_id = ANY(%s) AND embedding_model = %s
                ORDER BY embedding <=> %s::vector
                LIMIT %s""",
            [vector_literal, product_ids, settings.EMBEDDING_MODEL, vector_literal, limit],
        )
        return [
            {"product_id": row[0], "feature_name": row[1],
             "feature_description": row[2], "similarity": float(row[3])}
            for row in cursor.fetchall()
        ]


def semantic_scores_for_text(product_ids: list[str], text: str) -> dict[str, float]:
    if not product_ids or not text.strip():
        return {}
    from apps.catalog.services.embeddings import _model
    from django.conf import settings

    vector = next(_model().query_embed(text)).tolist()
    vector_literal = "[" + ",".join(str(float(value)) for value in vector) + "]"
    with connection.cursor() as cursor:
        cursor.execute(
            """SELECT product_id, MAX(1 - (embedding <=> %s::vector)) AS similarity
                 FROM product_feature_embeddings
                WHERE product_id = ANY(%s) AND embedding_model = %s
                GROUP BY product_id""",
            [vector_literal, product_ids, settings.EMBEDDING_MODEL],
        )
        return {row[0]: float(row[1]) for row in cursor.fetchall()}
