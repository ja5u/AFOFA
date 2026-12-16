from datetime import timedelta
from uuid import uuid4
from unittest.mock import patch

from django.test import Client, TestCase
from django.utils import timezone

from apps.accounts.models import Account
from apps.sessions.models import ProductSearchSession


class WorkspaceTests(TestCase):
    def setUp(self):
        self.password = "Quartz!Purple87-" + uuid4().hex[:10]

    def auth(self, client, action, **data):
        token = client.get("/api/auth/session/").json()["csrf"]
        return client.post(f"/api/auth/{action}/", data, content_type="application/json",
                           HTTP_X_CSRFTOKEN=token)

    def register(self, client):
        email = f"{uuid4().hex}@example.org"
        response = self.auth(client, "register", email=email, name="Test member", password=self.password)
        self.assertEqual(response.status_code, 200)
        return Account.objects.get(public_id=response.json()["account"]["id"])

    def test_csrf_hashing_logout_and_login(self):
        client = Client(enforce_csrf_checks=True)
        self.assertEqual(client.post("/api/auth/temporary/").status_code, 403)
        account = self.register(client)
        self.assertTrue(account.user.check_password(self.password))
        self.assertNotEqual(account.user.password, self.password)
        old = client.session.session_key
        self.auth(client, "logout")
        self.assertEqual(client.get("/api/assistant/sessions/").status_code, 403)
        self.assertEqual(self.auth(client, "login", email=account.user.email, password="bad").status_code, 401)
        response = self.auth(client, "login", email=account.user.email.upper(), password=self.password)
        self.assertEqual(response.json()["account"]["id"], str(account.public_id))
        self.assertNotEqual(old, client.session.session_key)

    @patch("apps.assistant.views._page", return_value={})
    @patch("apps.assistant.views._category_index", return_value={"tools": {"name": "Tools", "slug": "tools"}})
    def test_server_assigns_and_deduplicates_within_workspace(self, *_):
        owner = self.register(self.client)
        guest, another = Client(), Client()
        self.auth(guest, "temporary")
        self.auth(another, "temporary")
        url = "/api/assistant/sessions/create/"
        data = {"original_query": "tools", "confirmed_query": "tools", "categories": ["Tools"],
                "session_id": str(uuid4()), "workspace": "temporary"}
        def create(client):
            return client.post(url, data, content_type="application/json").json()["session_id"]
        private_id = create(self.client)
        self.assertNotEqual(private_id, data["session_id"])
        self.assertEqual(ProductSearchSession.objects.get(pk=private_id).owner, owner.user)
        data.update(session_id=private_id, workspace="personal")
        shared_id = create(guest)
        self.assertNotEqual(private_id, shared_id)
        self.assertEqual(create(another), shared_id)
        self.assertEqual(create(self.client), private_id)

    def test_access_boundaries(self):
        owner = self.register(self.client)
        private = ProductSearchSession.objects.create(owner=owner.user, workspace="personal")
        shared = ProductSearchSession.objects.create(workspace="temporary")
        legacy = ProductSearchSession.objects.create(workspace="personal")
        guest, other = Client(), Client()
        self.auth(guest, "temporary")
        self.register(other)
        base = "/api/assistant/sessions/"
        for client, forbidden in [(guest, private), (other, private), (self.client, shared),
                                  (self.client, legacy), (guest, legacy)]:
            url = f"{base}{forbidden.pk}/"
            self.assertNotIn(str(forbidden.pk), [row["id"] for row in
                client.get(base, {"workspace": forbidden.workspace}).json()])
            self.assertEqual(client.get(url).status_code, 404)
            self.assertEqual(client.patch(url, {"notes": []}, content_type="application/json").status_code, 404)
            for endpoint in ("graphs/", "ask/"):
                self.assertEqual(client.post(url + endpoint, {}, content_type="application/json").status_code, 404)
            self.assertEqual(client.delete(url).status_code, 404)
        self.assertEqual(self.client.get(f"{base}{private.pk}/").status_code, 200)

    def test_guest_workspace_and_fixed_deadline(self):
        first = self.auth(self.client, "temporary").json()
        creds = first["credentials"]
        account = Account.objects.get(public_id=first["account"]["id"])
        self.assertAlmostEqual((account.expires_at - timezone.now()).total_seconds(), 1800, delta=5)
        shared = ProductSearchSession.objects.create(workspace="temporary")
        url = f"/api/assistant/sessions/{shared.pk}/"
        note = dict(id="n", title="Saved", content="shared", source="manual", createdAt="today")
        self.assertEqual(self.client.patch(url, {"notes": [note], "compare_ids": ["p"]},
                         content_type="application/json").status_code, 204)
        self.auth(self.client, "logout")
        second = self.auth(Client(), "temporary").json()
        for key in ("username", "password"):
            self.assertNotEqual(creds[key], second["credentials"][key])
        other = Client()
        self.auth(other, "temporary")
        self.assertEqual(other.get(url).json()["notes"], [note])
        self.assertEqual(other.get(url).json()["compare_ids"], ["p"])
        login = dict(email=creds["username"], password=creds["password"])
        result = self.auth(self.client, "login", **login).json()
        self.assertEqual(result["account"]["expiresAt"], first["account"]["expiresAt"])
        self.assertNotIn("credentials", result)
        Account.objects.filter(pk=account.pk).update(expires_at=timezone.now()-timedelta(seconds=1))
        self.assertEqual(self.client.get(url).status_code, 403)
        self.assertEqual(self.auth(Client(), "login", **login).status_code, 401)
        self.assertEqual(other.get(url).status_code, 200)

