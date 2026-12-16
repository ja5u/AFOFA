from django.test import SimpleTestCase
from django.urls import reverse


class AssistantURLTests(SimpleTestCase):
    def test_assistant_api_routes_match_frontend_prefix(self):
        self.assertEqual(reverse("assistant-interpret"), "/api/assistant/interpret/")
        self.assertEqual(reverse("assistant-session-create"), "/api/assistant/sessions/create/")
