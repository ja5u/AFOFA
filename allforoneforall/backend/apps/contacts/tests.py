from unittest.mock import patch

from django.test import SimpleTestCase
from rest_framework.test import APIRequestFactory, force_authenticate
from django.contrib.auth.models import User

from . import views
from .services import find_contact_page


class ContactTests(SimpleTestCase):
    def setUp(self):
        self.factory = APIRequestFactory()
        self.url = "https://vendor.example/contact"
        self.store = self.enterContext(patch.object(views.VendorContact, "objects"))
        self.cached = self.store.filter.return_value.values_list.return_value.first
        self.cached.return_value = None
        self.enterContext(patch.object(views, "product_name", return_value="Vendor"))
        self.search = self.enterContext(patch.object(views, "find_contact_page", return_value=self.url))

    def lookup(self):
        request = self.factory.post("/")
        force_authenticate(request, user=User(username="tester"))
        return views.lookup(request, "123")

    def confirm(self, token, confirmed=True, product="123"):
        body = {"token": token, "confirmed": confirmed}
        request = self.factory.post("/", body, format="json")
        force_authenticate(request, user=User(username="tester"))
        return views.confirm(request, product)

    def test_cached_contact_bypasses_search(self):
        self.cached.return_value = self.url
        self.assertEqual(self.lookup().data, {"url": self.url})
        self.search.assert_not_called()

    def test_confirmation_is_required_and_bound_to_product(self):
        token = self.lookup().data["token"]
        self.assertEqual(self.confirm(token, False).status_code, 400)
        self.assertEqual(self.confirm(token + "x").status_code, 400)
        self.assertEqual(self.confirm(token, product="456").status_code, 400)
        self.store.get_or_create.assert_not_called()
        self.store.get_or_create.return_value = (views.VendorContact(url=self.url), True)
        self.assertEqual(self.confirm(token).status_code, 200)
        self.store.get_or_create.assert_called_once_with(product_id="123", defaults={"url": self.url})

    def test_no_candidate(self):
        self.search.return_value = None
        self.assertEqual(self.lookup().status_code, 404)
        self.store.get_or_create.assert_not_called()

    @patch("apps.contacts.services.DDGS")
    def test_discovery_excludes_directories_and_insecure_links(self, search):
        results = [{"href": url, "title": "Vendor contact"} for url in [
            "https://www.capterra.co.uk/vendor/contact", "http://vendor.example/contact",
            "https://linkedin.com/vendor/contact", "https://vendor.example@fake.example/contact",
        ]]
        search.return_value.text.return_value = results
        self.assertIsNone(find_contact_page("Vendor"))
        results.append({"href": self.url})
        self.assertEqual(find_contact_page("Vendor"), self.url)
