"""Catalog models backed by the scraper's PostgreSQL product store."""

from django.db import models
from pgvector.django import HnswIndex, VectorField


class Product(models.Model):
    """Read-only mapping to the product table written by the scraping pipeline."""

    product_id = models.TextField(primary_key=True)
    product_details = models.JSONField()

    class Meta:
        managed = False
        db_table = "products"


class ProductFeatureEmbedding(models.Model):
    """One description-only vector for each captured product feature and model."""

    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        db_column="product_id",
        related_name="feature_embeddings",
    )
    feature_index = models.PositiveIntegerField()
    feature_name = models.TextField()
    feature_description = models.TextField()
    embedding_model = models.CharField(max_length=200)
    embedding = VectorField(dimensions=384)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "product_feature_embeddings"
        constraints = [
            models.UniqueConstraint(
                fields=("product", "feature_index", "embedding_model"),
                name="uq_product_feature_embedding_model",
            ),
        ]
        indexes = [
            models.Index(fields=("product", "embedding_model"), name="idx_pfe_product_model"),
            HnswIndex(
                fields=("embedding",),
                name="idx_pfe_embedding_hnsw",
                opclasses=("vector_cosine_ops",),
                m=16,
                ef_construction=64,
            ),
        ]
