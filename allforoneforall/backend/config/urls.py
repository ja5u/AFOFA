from django.contrib import admin
from django.urls import path
from django.urls import include

from common.api import health
from apps.accounts.views import account_api
from apps.contacts import views as contacts

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/auth/<str:action>/", account_api),
    path("api/health/", health, name="api-health"),
    path("api/contacts/<str:product_id>/", contacts.lookup),
    path("api/contacts/<str:product_id>/confirm/", contacts.confirm),
    path("api/assistant/", include("apps.assistant.urls")),
]
