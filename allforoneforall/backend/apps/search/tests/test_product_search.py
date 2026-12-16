from unittest.mock import patch

from django.test import SimpleTestCase

from apps.search.services.product_search import _matches, search_category


def product(pid, name, feature_count, free_trial, features=None):
    return {
        "product_id": pid,
        "name": name,
        "category": "Project Management",
        "details": {
            "features": {"reported_feature_count": feature_count, "catalog_entries": features or []},
            "pricing": {"free_trial": free_trial},
            "support_and_training": {"support": [
                {"label": "Phone Support", "available": True},
                {"label": "Email Support", "available": False},
            ]},
        },
    }


class ProductSearchTests(SimpleTestCase):
    def test_boolean_and_text_conditions_use_scraped_fields(self):
        row = product("a", "Tool A", 5, True, [{"name": "Timeline", "points": ["Shared project calendar"]}])
        self.assertTrue(_matches(row, {"field": "pricing.free_trial", "operator": "equals", "value": "true"}))
        self.assertTrue(_matches(row, {"field": "features.catalog_entries", "operator": "contains", "value": "shared project"}))
        self.assertFalse(_matches(row, {"field": "pricing.free_trial", "operator": "equals", "value": "false"}))

    def test_available_and_unavailable_use_explicit_support_flags(self):
        row = product("a", "Tool A", 5, True)
        self.assertTrue(_matches(row, {"field": "support_and_training.support", "operator": "available", "value": "Phone Support"}))
        self.assertTrue(_matches(row, {"field": "support_and_training.support", "operator": "unavailable", "value": "Email Support"}))
        self.assertFalse(_matches(row, {"field": "support_and_training.support", "operator": "unavailable", "value": "Phone Support"}))

    @patch("apps.search.services.product_search.products_for_category")
    def test_ranks_all_requested_conditions_then_partial_matches(self, load_products):
        load_products.return_value = [
            product("a", "A", 2, True),
            product("b", "B", 50, True),
            product("c", "C", 20, False),
        ]
        result = search_category("project_management_software", [
            {"field": "pricing.free_trial", "operator": "equals", "value": "true"},
            {"field": "identity.name", "operator": "equals", "value": "A"},
        ])
        self.assertEqual([item["product_id"] for item in result["products"]], ["a", "b", "c"])
        self.assertEqual(result["products"][0]["matched_conditions"], [0, 1])
        self.assertEqual(result["products"][1]["matched_conditions"], [0])

    @patch("apps.search.services.product_search.products_for_category")
    def test_page_size_is_fifty_and_two_page_combine_is_bounded(self, load_products):
        load_products.return_value = [product(str(i), f"Tool {i}", i, False) for i in range(130)]
        first = search_category("project_management_software", [], page=1)
        combined = search_category("project_management_software", [], page=1, combine_two_pages=True)
        self.assertEqual(first["total_pages"], 3)
        self.assertEqual(len(first["products"]), 50)
        self.assertEqual(len(combined["products"]), 100)
