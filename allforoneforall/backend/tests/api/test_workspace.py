from unittest.mock import patch

import pytest
from rest_framework.test import APIClient

from apps.accounts.models import Account
from apps.sessions.models import ProductSearchSession

pytestmark = [pytest.mark.django_db, pytest.mark.integration]
BASE = "/api/assistant/"


@pytest.fixture
def member(django_user_model):
    user = django_user_model.objects.create_user(username="reader")
    Account.objects.create(user=user)
    api = APIClient()
    api.force_authenticate(user)
    return api, user


@pytest.mark.regression
def test_normalized_repeat_reuses_own_search_without_provider(member):
    api, user = member
    saved = ProductSearchSession.objects.create(
        owner=user, workspace="personal", original_query="Find CAD", confirmed_query="3D CAD"
    )
    with patch("apps.assistant.views.interpret_search") as interpret:
        for query in ("  find   CAD ", "3d cad"):
            response = api.post(BASE + "interpret/", {"query": query}, format="json")
            assert response.status_code == 200
            assert response.json()["session"]["id"] == str(saved.pk)
        interpret.assert_not_called()


def test_provider_failure_does_not_create_a_session(member):
    api, user = member
    with patch("apps.assistant.views.interpret_search", side_effect=TimeoutError("private detail")):
        response = api.post(BASE + "interpret/", {"query": "CAD"}, format="json")
    assert response.status_code == 503
    assert b"private detail" not in response.content
    assert not ProductSearchSession.objects.filter(owner=user).exists()


def test_chat_rejects_products_outside_visited_pages(member):
    api, user = member
    saved = ProductSearchSession.objects.create(
        owner=user, workspace="personal", graph_state={"visited_pages": {"cad:1": ["one"]}}
    )
    url = f"{BASE}sessions/{saved.pk}/ask/"
    with patch("apps.assistant.views.answer_product_question") as answer:
        response = api.post(url, {"question": "Price?", "product_ids": ["two"]}, format="json")
        assert response.status_code == 400
        answer.assert_not_called()
    assert not saved.messages.exists()


def test_comparison_limit_is_atomic(member):
    api, user = member
    saved = ProductSearchSession.objects.create(owner=user, workspace="personal")
    url = f"{BASE}sessions/{saved.pk}/"
    ids = [str(i) for i in range(10)]
    assert api.patch(url, {"compare_ids": ids}, format="json").status_code == 204
    assert api.patch(url, {"compare_ids": ids + ["11"]}, format="json").status_code == 400
    assert api.get(url).json()["compare_ids"] == ids
