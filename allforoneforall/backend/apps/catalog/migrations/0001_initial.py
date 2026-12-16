# Generated for the catalog's first application-managed table.

from django.db import migrations, models
import django.db.models.deletion
import pgvector.django


class Migration(migrations.Migration):
    initial = True

    dependencies = []

    operations = [
        pgvector.django.VectorExtension(),
        migrations.CreateModel(
            name="Product",
            fields=[
                ("product_id", models.TextField(primary_key=True, serialize=False)),
                ("product_details", models.JSONField()),
            ],
            options={"db_table": "products", "managed": False},
        ),
        migrations.CreateModel(
            name="ProductFeatureEmbedding",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("feature_index", models.PositiveIntegerField()),
                ("feature_name", models.TextField()),
                ("feature_description", models.TextField()),
                ("embedding_model", models.CharField(max_length=200)),
                ("embedding", pgvector.django.VectorField(dimensions=384)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("product", models.ForeignKey(
                    db_column="product_id",
                    on_delete=django.db.models.deletion.CASCADE,
                    related_name="feature_embeddings",
                    to="app_catalog.product",
                )),
            ],
            options={"db_table": "product_feature_embeddings"},
        ),
        migrations.AddConstraint(
            model_name="productfeatureembedding",
            constraint=models.UniqueConstraint(
                fields=("product", "feature_index", "embedding_model"),
                name="uq_product_feature_embedding_model",
            ),
        ),
        migrations.AddIndex(
            model_name="productfeatureembedding",
            index=models.Index(fields=["product", "embedding_model"], name="idx_pfe_product_model"),
        ),
    ]
