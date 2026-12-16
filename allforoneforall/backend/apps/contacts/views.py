from ddgs.exceptions import DDGSException
from django.core import signing
from django.db import connection
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .models import VendorContact
from .services import contact_host, find_contact_page

SALT = "contacts.candidate.v1"


def product_name(product_id):
    with connection.cursor() as cursor:
        cursor.execute("SELECT name FROM products WHERE product_id = %s", [product_id])
        row = cursor.fetchone()
    return row[0] if row else None


@api_view(["POST"])
def lookup(request, product_id):
    url = VendorContact.objects.filter(product_id=product_id).values_list("url", flat=True).first()
    if url and contact_host(url):
        return Response({"url": url})
    name = product_name(product_id)
    if not name:
        return Response({"detail": "Product unavailable."}, status=404)
    try:
        url = find_contact_page(name)
    except (DDGSException, OSError, TimeoutError):
        return Response({"detail": "Contact search unavailable. Try again."}, status=503)
    if not url:
        return Response({"detail": "No contact page found."}, status=404)
    token = signing.dumps([product_id, url], salt=SALT)
    return Response({"url": url, "token": token})


@api_view(["POST"])
def confirm(request, product_id):
    token = request.data.get("token") if isinstance(request.data, dict) else None
    if not isinstance(token, str) or request.data.get("confirmed") is not True:
        return Response({"detail": "Confirmation required."}, status=400)
    try:
        candidate_id, url = signing.loads(token, salt=SALT, max_age=1800)
    except (signing.BadSignature, ValueError, TypeError):
        return Response({"detail": "Please look up the contact page again."}, status=400)
    if candidate_id != product_id or not contact_host(url):
        return Response({"detail": "Invalid contact page."}, status=400)
    if not product_name(product_id):
        return Response({"detail": "Product unavailable."}, status=404)
    contact, _ = VendorContact.objects.get_or_create(product_id=product_id, defaults={"url": url})
    if contact.url != url:
        return Response({"detail": "Another contact page was already confirmed."}, status=409)
    return Response({"confirmed": True})
