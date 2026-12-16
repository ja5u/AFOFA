"""Celery tasks for asynchronous feature embedding."""

from celery import shared_task

from apps.catalog.services.embeddings import embed_product_features as embed_product_features_service


@shared_task(
    bind=True,
    name="app_catalog.embed_product_features",
    acks_late=True,
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_jitter=True,
    max_retries=5,
)
def embed_product_features(self, product_id: str) -> dict[str, int | str]:
    return embed_product_features_service(product_id)
