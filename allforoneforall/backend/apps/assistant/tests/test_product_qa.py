from unittest.mock import patch

from django.test import SimpleTestCase
from pydantic import ValidationError

from apps.assistant.chains.product_question import QuestionPlan
from apps.assistant.schemas import Citation, ProductAnswer
from apps.assistant.workflows import product_qa_flow as qa


def product(i, version=False, trial=False):
    return {"product_id": str(i), "name": f"Tool {i}", "details": {
        "pricing": {"free_version": version, "free_trial": trial},
        "support_and_training": {"support": [{"label": "Phone Support", "available": True}]},
        "features": {"catalog_entries": [{"name": "Drawing", "points": ["Edit a drawing"]}]},
    }}


def plan(**kwargs):
    return QuestionPlan(**{"scope": "current", "action": "list", "conditions": [], "topics": [], **kwargs})


NEITHER = plan(conditions=[{"field": field, "operator": "no"} for field in ("free_version", "free_trial")])
QUESTION = "which tools does not have neither free version nor trial"


class ProductQATests(SimpleTestCase):
    def test_identity_fallback_does_not_swallow_catalog_questions(self):
        for question in ("what is ur name", "What's your name?", "Hey ALi, who are you?"):
            reply = self.ask(question)
            self.assertIn("ALi", reply.answer)
            self.assertFalse(reply.citations)
        self.planner.assert_not_called()
        self.load.assert_not_called()
        self.assertIsNone(qa._assistant_reply("Hi, which products have a free trial?"))

    def setUp(self):
        self.route = self.enterContext(patch.object(qa, "conversation_reply", return_value=None))
        self.load = self.enterContext(patch.object(qa, "products_by_ids"))
        self.load.return_value = [product(1), product(2, trial=True), product(3, version=None)]
        self.planner = self.enterContext(patch.object(qa, "plan_question", return_value=NEITHER))
        self.search = self.enterContext(patch.object(qa, "matching_product_ids_for_text", return_value=[]))
        self.model = self.enterContext(patch.object(qa, "chat_model"))
        self.prompt = self.enterContext(patch.object(qa, "QA_PROMPT"))
        self.invoke = self.prompt.__or__.return_value.invoke
        self.enterContext(patch.object(qa, "log_ai_request"))

    def ask(self, question=QUESTION, history=None):
        return qa.answer_product_question(question, [p["product_id"] for p in self.load.return_value], history)[0]

    def test_neither_excludes_unknown_and_does_not_embed(self):
        result = self.ask()
        self.assertEqual([c.product_id for c in result.citations], ["1"])
        self.assertIn("1 of 3", result.answer)
        self.assertIn("Insufficient information for 1", result.answer)
        self.search.assert_not_called()
        self.model.assert_not_called()
        self.route.assert_not_called()

    def test_conversation_skips_catalog_and_embeddings(self):
        self.route.return_value = "I'm doing well, thanks!"
        answer = self.ask("how are you")
        self.assertIsInstance(answer, qa.ConversationAnswer)
        self.assertEqual(answer.answer, self.route.return_value)
        self.assertFalse(answer.citations)
        self.load.assert_not_called()
        self.planner.assert_not_called()
        self.search.assert_not_called()

    def test_greeting_with_product_question_keeps_catalog_scope(self):
        result = self.ask("Hi, which tools offer neither a free version nor a trial?")
        self.assertEqual([c.product_id for c in result.citations], ["1"])
        self.route.assert_called_once()
        self.load.assert_called_once()

    def test_scope_count_is_distinct_and_does_not_need_a_model(self):
        ids = [str(i) for i in range(75)] + ["2"]
        for question in ("how many products we have", "How many tools are there?", "Count the products"):
            result, _ = qa.answer_product_question(question, ids)
            self.assertIn("75 products", result.answer)
        self.planner.assert_not_called()
        self.load.assert_not_called()
        self.search.assert_not_called()
        self.assertFalse(qa.is_scope_count("How many products have a free trial?"))

    def test_full_graph_count(self):
        self.load.return_value = [product(i) for i in range(50)]
        self.planner.return_value = NEITHER.model_copy(update={"action": "count"})
        result = self.ask("How many tools offer neither a free version nor a trial?")
        self.assertEqual(len(result.citations), 50)
        self.assertIn("50 of 50", result.answer)

    def test_follow_up_is_scoped_to_previous_answer_and_current_ids(self):
        self.planner.return_value = plan(scope="previous", conditions=[
            {"field": "support", "operator": "yes", "value": "Phone Support"}])
        history = [{"role": "assistant", "text": "prior", "product_ids": ["1", "999"]}] * 8
        result = self.ask("Which of those offer assistance over the telephone?", history)
        self.assertEqual([c.product_id for c in result.citations], ["1"])
        sent = self.planner.call_args.args[2]
        self.assertEqual(len(sent), 6)
        self.assertEqual(sent[-1]["product_ids"], ["1"])

    def test_unknown_reference_never_widens_scope(self):
        for request in (plan(scope="previous"), plan(scope="named", names=["Unknown"])):
            self.planner.return_value = request
            self.assertTrue(self.ask("Summarize them").not_in_catalog)
        self.search.assert_not_called()

    def test_hybrid_retrieval_filters_before_vector_search(self):
        self.planner.return_value = plan(action="answer", feature_query="drawing",
            conditions=[{"field": "free_trial", "operator": "yes"}])
        self.invoke.return_value = {"parsed": ProductAnswer(answer="Tool 2 can edit drawings.", citations=[
            Citation(product_id="2", product_name="Tool 2", field="features.catalog_entries", evidence="Edit a drawing")
        ])}
        result = self.ask("Can I edit drawings with a free trial?")
        self.search.assert_called_once_with(["2"], "drawing", limit=40)
        self.assertIn("Edit a drawing", self.invoke.call_args.args[0]["evidence"])
        self.assertFalse(result.not_in_catalog)

    def test_answer_with_unverified_evidence_is_rejected(self):
        self.planner.return_value = plan(action="answer", topics=["support"])
        self.invoke.return_value = {"parsed": ProductAnswer(answer="24/7 phone support.", citations=[
            Citation(product_id="1", product_name="Tool 1", field="support_and_training.support",
                     evidence="24/7 phone support")
        ])}
        result = self.ask("What support is available?")
        self.assertTrue(result.not_in_catalog)
        self.assertNotIn("24/7", result.answer)
        self.assertFalse(result.citations)

    def test_unsupported_question_does_not_call_answer_model(self):
        self.planner.return_value = plan(action="unsupported")
        self.assertTrue(self.ask("Last year's revenue?").not_in_catalog)
        self.model.assert_not_called()

    def test_no_arbitrary_filter_fields(self):
        with self.assertRaises(ValidationError):
            plan(conditions=[{"field": "unknown", "operator": "yes"}])

    def test_named_integration_uses_catalog(self):
        self.load.return_value[0]["details"]["integrations"] = [{"name": "Calendar"}]
        result = self.ask("Does Tool 1 list Calendar as an integration?")
        self.assertIn("Calendar integration: Yes", result.answer)
        self.assertEqual(result.citations[0].field, "integrations")
        self.planner.assert_not_called()

    def test_follow_up_with_provider_offline(self):
        self.planner.side_effect = RuntimeError("offline")
        result = self.ask("Which of those have phone support?", [
            {"role": "assistant", "text": "Matches", "product_ids": ["2"]},
        ])
        self.assertEqual([c.product_id for c in result.citations], ["2"])
        self.planner.assert_not_called()

