"""HTTP endpoints for AI search interpretation, graph search, and grounded Q&A."""

import logging
from uuid import UUID

from django.db import connection, transaction
from django.http import Http404
from django.utils import timezone
from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from apps.assistant.chains.query_parser import interpret_search
from apps.assistant.chains.direct_lookup import is_scope_count
from apps.assistant.chains.conversation import ConversationAnswer
from apps.assistant.retrievers.product_catalog import list_categories
from apps.assistant.schemas import SearchCondition
from apps.assistant.workflows.product_qa_flow import answer_product_question
from apps.catalog.serializers import to_product_record
from apps.product_graph.services.builder import attach_embedding_graph_data
from apps.search.services.product_search import search_category
from apps.sessions.models import ProductSearchSession, SessionMessage

logger = logging.getLogger("afofa.ai")


def _category_index() -> dict[str, dict[str, str]]:
    return {item["name"].casefold(): item for item in list_categories()}


def _page(session: ProductSearchSession, slug: str, page: int, combine: bool = False) -> dict:
    category = next((item for item in session.categories if item["slug"] == slug), None)
    if category is None:
        raise Http404("Category is not part of this search session.")
    result = search_category(slug, session.conditions, page=page, combine_two_pages=combine)
    page_ids = [row["product_id"] for row in result["products"]]
    # Restoring multiple categories sends concurrent page requests.
    with transaction.atomic():
        current = ProductSearchSession.objects.select_for_update().filter(pk=session.pk).first()
        if current is None:
            raise Http404("Search session no longer exists.")
        session.graph_state = current.graph_state
        visited = session.graph_state.setdefault("visited_pages", {})
        visited[f"{slug}:{page}"] = page_ids
        session.graph_state[slug] = {"page": page, "product_ids": page_ids, "combine_two_pages": combine}
        session.save(update_fields=("graph_state", "updated_at"))
    all_rows = result["products"]
    edges = attach_embedding_graph_data(all_rows)
    products = [to_product_record(row, index, len(all_rows)) for index, row in enumerate(all_rows)]
    return {**result, "products": products, "edges": edges}


def _query_key(query):
    return " ".join(query.casefold().split())


def _scope(request):
    account = getattr(request.user, "account", None)
    if not account:
        raise Http404
    return {"workspace": account.workspace, "owner_id": None if account.temporary else request.user.pk}


def _existing_search(scope, *queries):
    keys = {_query_key(query) for query in queries}
    active = ProductSearchSession.objects.filter(
        **scope, expires_at__gt=timezone.now(),
    ).order_by("-updated_at", "-created_at")
    for session_id, original, confirmed in active.values_list("id", "original_query", "confirmed_query"):
        if _query_key(original) in keys or _query_key(confirmed) in keys:
            return active.filter(pk=session_id).first()
    return None


@api_view(["POST"])
def interpret_query(request):
    query = str(request.data.get("query") or "").strip()
    if not query:
        return Response({"detail": "Enter a search request."}, status=status.HTTP_400_BAD_REQUEST)
    existing = _existing_search(_scope(request), query)
    if existing:
        return Response({"session": _session_payload(existing)})
    try:
        result = interpret_search(query)
    except (ValueError, RuntimeError) as exc:
        return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
    except Exception as exc:
        logger.error("ai_api_error", extra={"ai_flow": "query_interpretation", "ai_error_type": type(exc).__name__})
        return Response({"detail": "Could not interpret the query right now."}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
    return Response({
        "original_query": query,
        "corrected_query": result.corrected_query,
        "categories": result.categories,
        "conditions": [
            {"id": f"condition-{index}", "field": item.field, "label": item.label or item.value,
             "operator": item.operator, "value": item.value}
            for index, item in enumerate(result.conditions)
        ],
    })


@api_view(["GET"])
def categories(request):
    return Response(list_categories())


@api_view(["POST"])
@transaction.atomic
def create_search_session(request):
    original_query = str(request.data.get("original_query") or "").strip()
    confirmed_query = str(request.data.get("confirmed_query") or "").strip()
    category_names = request.data.get("categories") or []
    raw_conditions = request.data.get("conditions") or []
    scope = _scope(request)
    if not original_query or not confirmed_query or not isinstance(category_names, list) or not category_names:
        return Response({"detail": "Confirmed query and at least one category are required."}, status=400)
    # Lock both aliases in a stable order so simultaneous confirmations converge.
    with connection.cursor() as cursor:
        for key in sorted({_query_key(original_query), _query_key(confirmed_query)}):
            cursor.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
                           [f"search:{scope['owner_id']}:{key}"])
    existing = _existing_search(scope, original_query, confirmed_query)
    if existing:
        return Response({"session_id": str(existing.id), "session": _session_payload(existing), "graphs": {}})
    category_map = _category_index()
    selected_categories = [category_map[name.casefold()] for name in category_names
                           if isinstance(name, str) and name.casefold() in category_map]
    if not selected_categories:
        return Response({"detail": "None of the selected categories exist in the catalog."}, status=400)
    try:
        conditions = [SearchCondition.model_validate(
            {key: value for key, value in item.items() if key != "id"}
        ).model_dump() for item in raw_conditions]
    except Exception:
        return Response({"detail": "One or more conditions are invalid or unsupported."}, status=400)
    session = ProductSearchSession.objects.create(
        **scope, original_query=original_query, confirmed_query=confirmed_query,
        categories=selected_categories, conditions=conditions,
    )
    graphs = {item["slug"]: _page(session, item["slug"], 1) for item in selected_categories}
    return Response({"session_id": str(session.id), "session": _session_payload(session), "graphs": graphs}, status=201)


def _session_payload(session: ProductSearchSession) -> dict:
    return {
        "id": str(session.id), "title": session.confirmed_query[:48],
        "original_query": session.original_query, "confirmed_query": session.confirmed_query,
        "categories": session.categories,
        "conditions": [{**item, "id": f"condition-{index}"} for index, item in enumerate(session.conditions)],
        "graph_state": session.graph_state, "workspace": session.workspace,
        "notes": session.notes, "compare_ids": session.compare_ids,
        "created_at": session.created_at.isoformat(), "expires_at": session.expires_at.isoformat(),
        "messages": [{
            "id": str(message.id), "role": message.role, "text": message.text,
            "product_ids": message.product_ids, "grounded_fields": message.grounded_fields,
        } for message in session.messages.all()],
    }


@api_view(["GET"])
def list_sessions(request):
    queryset = ProductSearchSession.objects.filter(**_scope(request), expires_at__gt=timezone.now())
    return Response([_session_payload(session) for session in queryset.prefetch_related("messages")[:50]])


def _get_session(request, session_id: UUID) -> ProductSearchSession:
    try:
        return ProductSearchSession.objects.prefetch_related("messages").get(
            **_scope(request), id=session_id, expires_at__gt=timezone.now(),
        )
    except ProductSearchSession.DoesNotExist as exc:
        raise Http404("Search session not found or expired.") from exc


@api_view(["GET", "DELETE", "PATCH"])
def get_session(request, session_id: UUID):
    session = _get_session(request, session_id)
    if request.method == "DELETE":
        session.delete()
        return Response(status=204)
    if request.method == "PATCH":
        from rest_framework import serializers
        class Note(serializers.Serializer):
            id = serializers.CharField(max_length=128)
            title = serializers.CharField(max_length=500, allow_blank=True)
            content = serializers.CharField(max_length=100000, allow_blank=True, trim_whitespace=False)
            source = serializers.ChoiceField(choices=["chat", "manual", "imported"])
            createdAt = serializers.CharField(max_length=100)
            sourceMessageId = serializers.CharField(required=False)
            productId = serializers.CharField(required=False)
            productName = serializers.CharField(required=False)

        class Work(serializers.Serializer):
            notes = Note(many=True, required=False, max_length=500)
            compare_ids = serializers.ListField(child=serializers.CharField(max_length=150),
                                                max_length=10, required=False)
        work = Work(data=request.data)
        work.is_valid(raise_exception=True)
        if not work.validated_data:
            return Response({"detail": "Specify notes or comparisons."}, status=400)
        ProductSearchSession.objects.filter(pk=session.pk, **_scope(request)).update(
            **work.validated_data, updated_at=timezone.now())
        return Response(status=204)
    return Response(_session_payload(session))


@api_view(["POST"])
def get_session_graph(request, session_id: UUID):
    session = _get_session(request, session_id)
    slug = str(request.data.get("category_slug") or "")
    try:
        page = max(1, int(request.data.get("page", 1)))
    except (TypeError, ValueError):
        page = 1
    graph = _page(session, slug, page, bool(request.data.get("combine_two_pages", False)))
    return Response(graph)


@api_view(["POST"])
def ask_about_products(request, session_id: UUID):
    session = _get_session(request, session_id)
    question = str(request.data.get("question") or "").strip()
    asked_ids = request.data.get("product_ids") or []
    if not question or not isinstance(asked_ids, list):
        return Response({"detail": "A question and product ID list are required."}, status=400)
    visible_ids = {pid for page_ids in session.graph_state.get("visited_pages", {}).values() for pid in page_ids}
    visible_ids.update(pid for state in session.graph_state.values() if isinstance(state, dict)
                       for pid in state.get("product_ids", []))
    product_ids = list(dict.fromkeys(str(pid) for pid in asked_ids if str(pid) in visible_ids))
    scope_count = is_scope_count(question)
    if not scope_count:
        product_ids = product_ids[:50]
    if not product_ids:
        return Response({"detail": "Ask about products currently shown in this session's graph."}, status=400)
    try:
        # Social turns have no scope. Keep them visible in chat, but don't let
        # a "thanks" replace the products referred to by "which of those?".
        history = []
        social = False
        for message in session.messages.all():
            if message.role == SessionMessage.Role.USER:
                social = not message.product_ids
            if not social:
                history.append({"role": message.role, "text": message.text, "product_ids": message.product_ids})
        result, _ = answer_product_question(question, product_ids, history=history[-6:])
    except ValueError:
        logger.warning("qa_plan_or_answer_invalid", extra={"ai_flow": "product_qa"})
        return Response({"detail": "I couldn’t verify that answer. Try asking about one detail at a time."}, status=422)
    except Exception as exc:
        logger.error("ai_api_error", extra={"ai_flow": "product_qa", "ai_error_type": type(exc).__name__})
        return Response({"detail": "The assistant is temporarily unavailable. Please try again."}, status=503)
    cited_ids = list(dict.fromkeys(citation.product_id for citation in result.citations))
    fields = list(dict.fromkeys(citation.field for citation in result.citations))
    with transaction.atomic():
        SessionMessage.objects.create(session=session, role=SessionMessage.Role.USER, text=question,
                                      product_ids=[] if isinstance(result, ConversationAnswer) else product_ids)
        assistant_message = SessionMessage.objects.create(
            session=session, role=SessionMessage.Role.ASSISTANT, text=result.answer,
            product_ids=product_ids if scope_count else cited_ids, grounded_fields=fields,
        )
    return Response({
        "id": str(assistant_message.id), "answer": result.answer,
        "citations": [citation.model_dump() for citation in result.citations],
        "grounded_fields": fields, "matched_product_ids": cited_ids,
        "not_in_catalog": result.not_in_catalog,
    })
