from unittest.mock import patch

from django.test import SimpleTestCase
from pydantic import ValidationError

from apps.assistant.chains.query_parser import _resolve_categories, interpret_search
from apps.assistant.retrievers import product_catalog
from apps.assistant.schemas import ProductAnswer, SearchCondition, SearchInterpretation


class AssistantSchemaTests(SimpleTestCase):
    def test_search_intent_accepts_only_supported_filter_paths(self):
        result = SearchInterpretation.model_validate({
            "corrected_query": "Project management software with a free trial",
            "categories": ["Project Management"],
            "conditions": [{"field": "pricing.free_trial", "operator": "equals", "value": "true"}],
        })
        self.assertEqual(result.categories, ["Project Management"])
        with self.assertRaises(ValidationError):
            SearchCondition.model_validate({"field": "made_up.field", "operator": "equals", "value": "x"})

    def test_answer_schema_requires_citations_shape(self):
        answer = ProductAnswer.model_validate({
            "answer": "Product A offers phone support.",
            "citations": [{"product_id": "1", "product_name": "Product A", "field": "support_and_training.support", "evidence": "Phone Support"}],
            "not_in_catalog": False,
        })
        self.assertEqual(answer.citations[0].evidence, "Phone Support")

    def test_category_resolution_maps_catalog_alias_without_software_suffix(self):
        categories = [
            {"name": "360 Degree Feedback Software", "slug": "360_degree_feedback_software"},
            {"name": "Help Desk Software", "slug": "help_desk_software"},
        ]
        self.assertEqual(
            _resolve_categories(["360 Degree Feedback", "Help Desk Software"], categories),
            ["360 Degree Feedback Software", "Help Desk Software"],
        )

    @patch("apps.assistant.chains.query_parser._search_graph.invoke")
    def test_exact_category_query_does_not_depend_on_the_language_model(self, invoke):
        categories = [{"name": "3D Architecture Software", "slug": "3d_architecture_software"}]

        result = interpret_search("3D Architecture Software", categories)

        self.assertEqual(result.categories, ["3D Architecture Software"])
        self.assertEqual(result.conditions, [])
        invoke.assert_not_called()

    def test_product_details_are_decoded_from_database_json_text(self):
        self.assertEqual(
            product_catalog._decode_product_details('{"pricing": {"free_trial": true}}'),
            {"pricing": {"free_trial": True}},
        )
        self.assertEqual(product_catalog._decode_product_details("not-json"), {})

    @patch("apps.assistant.retrievers.product_catalog._category_vectors")
    @patch("apps.catalog.services.embeddings._model")
    def test_category_shortlist_keeps_lexical_match_for_indirect_query(self, model_factory, category_vectors):
        categories = [{"name": f"Filler Category {index} Software", "slug": f"filler_{index}"}
                      for index in range(100)]
        categories.append({"name": "360 Degree Feedback Software", "slug": "360_feedback"})

        class FakeEmbeddingModel:
            def query_embed(self, _query):
                yield [0.0, 0.0, 0.0]

        model_factory.return_value = FakeEmbeddingModel()
        category_vectors.return_value = [[0.0, 0.0, 0.0] for _ in categories]

        candidates = product_catalog.rank_category_candidates(
            "confidential peer and manager feedback", categories,
        )

        self.assertLessEqual(len(candidates), 40)
        self.assertIn("360_feedback", {item["slug"] for item in candidates})
