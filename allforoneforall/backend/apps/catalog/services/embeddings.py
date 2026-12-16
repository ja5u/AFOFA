"""Build feature-description vectors from the product JSON stored by the scraper."""

from __future__ import annotations

import os
from functools import lru_cache

from django.conf import settings
from django.db import transaction
from django.utils import timezone

os.environ.setdefault("FASTEMBED_CACHE_PATH", str(settings.EMBEDDING_CACHE_DIR))

from fastembed import TextEmbedding

from apps.catalog.models import Product, ProductFeatureEmbedding


@lru_cache(maxsize=1)
def _model() -> TextEmbedding:
    # Kept outside the OS temporary folder so worker restarts do not redownload weights.
    return TextEmbedding(
        model_name=settings.EMBEDDING_MODEL,
        cache_dir=str(settings.EMBEDDING_CACHE_DIR),
    )


def embed_product_features(product_id: str) -> dict[str, int | str]:
    product = Product.objects.filter(product_id=product_id).only("product_id", "product_details").first()
    if product is None:
        return {"product_id": product_id, "embedded": 0, "skipped": 0, "missing": 1}

    entries = product.product_details.get("features", {}).get("catalog_entries", [])
    source_rows: list[tuple[int, str, str]] = []
    for index, feature in enumerate(entries):
        if not isinstance(feature, dict):
            continue
        name = str(feature.get("name") or "").strip()
        points = feature.get("points") or []
        if isinstance(points, str):
            points = [points]
        description = " ".join(str(point).strip() for point in points if str(point).strip())
        # Names remain metadata. The vector represents only the captured description.
        if name and description:
            source_rows.append((index, name, description))

    model_name = settings.EMBEDDING_MODEL
    existing_rows = {
        row.feature_index: row
        for row in ProductFeatureEmbedding.objects.filter(
            product_id=product_id,
            embedding_model=model_name,
        )
    }
    current_indexes = {index for index, _, _ in source_rows}
    rows_to_embed = [
        row for row in source_rows
        if row[0] not in existing_rows or existing_rows[row[0]].feature_description != row[2]
    ]
    indexes_to_embed = {row[0] for row in rows_to_embed}
    vectors = list(_model().embed([row[2] for row in rows_to_embed], batch_size=64)) if rows_to_embed else []
    if len(vectors) != len(rows_to_embed):
        raise RuntimeError(f"Embedding count mismatch for product {product_id}")

    now = timezone.now()
    changed_records = []
    for (index, name, description), vector in zip(rows_to_embed, vectors, strict=True):
        if len(vector) != settings.EMBEDDING_DIMENSIONS:
            raise RuntimeError(
                f"Model {model_name} returned {len(vector)} dimensions; "
                f"database expects {settings.EMBEDDING_DIMENSIONS}"
            )
        changed_records.append(ProductFeatureEmbedding(
            product_id=product_id,
            feature_index=index,
            feature_name=name,
            feature_description=description,
            embedding_model=model_name,
            embedding=vector.tolist(),
            created_at=now,
            updated_at=now,
        ))

    renamed_rows = []
    for index, name, _ in source_rows:
        existing = existing_rows.get(index)
        if existing and existing.feature_name != name and index not in indexes_to_embed:
            existing.feature_name = name
            existing.updated_at = now
            renamed_rows.append(existing)

    # Reuse vectors whose description text is unchanged; remove rows for features no longer present.
    with transaction.atomic():
        active_rows = ProductFeatureEmbedding.objects.filter(
            product_id=product_id,
            embedding_model=model_name,
        )
        if current_indexes:
            active_rows.exclude(feature_index__in=current_indexes).delete()
        else:
            active_rows.delete()
        if changed_records:
            ProductFeatureEmbedding.objects.bulk_create(
                changed_records,
                batch_size=250,
                update_conflicts=True,
                unique_fields=("product", "feature_index", "embedding_model"),
                update_fields=("feature_name", "feature_description", "embedding", "updated_at"),
            )
        if renamed_rows:
            ProductFeatureEmbedding.objects.bulk_update(renamed_rows, ("feature_name", "updated_at"), batch_size=250)

    return {
        "product_id": product_id,
        "embedded": len(changed_records),
        "reused": len(source_rows) - len(rows_to_embed),
        "skipped": len(entries) - len(source_rows),
        "missing": 0,
    }
