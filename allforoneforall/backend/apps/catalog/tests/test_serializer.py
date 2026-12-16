from django.test import SimpleTestCase

from apps.catalog.serializers import to_product_record


class ProductSerializerTests(SimpleTestCase):
    def test_maps_stored_product_fields_to_frontend_contract(self):
        record = to_product_record({
            "product_id": "p1", "name": "Example", "product_url": "https://vendor.example",
            "category": "Project Management", "details": {
                "identity": {"product_id": "p1", "name": "Example"},
                "pricing": {"free_trial": True, "free_version": False,
                            "starting_price": {"label": "$10", "amount": 10, "billing_basis": ["per month"]}},
                "features": {"reported_feature_count": 1, "catalog_entries": [{"name": "Timeline", "points": ["View work"]}]},
                "integrations": [{"name": "Slack", "url": "https://example.test/slack"}],
            },
        })
        self.assertEqual(record["identity"]["name"], "Example")
        self.assertEqual(record["pricing"]["starting_price_amount"], 10)
        self.assertEqual(record["features"]["catalog_entries"][0]["name"], "Timeline")
        self.assertEqual(record["integrations"], ["Slack"])
