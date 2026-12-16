import json
import logging

from django.test import SimpleTestCase

from common.logging import JsonLogFormatter


class JsonLogFormatterTests(SimpleTestCase):
    def test_emits_operational_fields_without_arbitrary_secrets(self):
        record = logging.LogRecord("afofa.ai", logging.INFO, "", 0, "ai_request", (), None)
        record.ai_flow = "query_interpretation"
        record.ai_provider = "openrouter"
        record.ai_credential_id = "openrouter-primary"
        record.password = "must-not-be-logged"
        record.api_key = "must-not-be-logged-either"

        output = JsonLogFormatter().format(record)
        payload = json.loads(output)

        self.assertEqual(payload["ai_flow"], "query_interpretation")
        self.assertEqual(payload["ai_credential_id"], "openrouter-primary")
        self.assertNotIn("password", output)
        self.assertNotIn("api_key", output)
