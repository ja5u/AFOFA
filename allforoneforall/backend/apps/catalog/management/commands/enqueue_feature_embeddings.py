"""Queue feature embeddings for catalog products that are missing the active model."""

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db.models import Exists, OuterRef

from apps.catalog.models import Product, ProductFeatureEmbedding
from apps.catalog.tasks import embed_product_features


class Command(BaseCommand):
    help = "Queue background embedding jobs for products not embedded by the active model."

    def add_arguments(self, parser):
        parser.add_argument("--all", action="store_true", help="Re-embed every product for this model.")

    def handle(self, *args, **options):
        existing = ProductFeatureEmbedding.objects.filter(
            product_id=OuterRef("product_id"),
            embedding_model=settings.EMBEDDING_MODEL,
        )
        products = Product.objects.all()
        if not options["all"]:
            products = products.annotate(has_embeddings=Exists(existing)).filter(has_embeddings=False)

        queued = 0
        for product_id in products.values_list("product_id", flat=True).iterator(chunk_size=500):
            embed_product_features.apply_async(args=[product_id], queue="embeddings")
            queued += 1
        self.stdout.write(self.style.SUCCESS(f"Queued {queued} product embedding jobs."))
