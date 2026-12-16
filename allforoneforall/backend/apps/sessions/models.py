"""Persist confirmed searches, pages viewed, and their assistant Q&A."""

from datetime import timedelta
from uuid import uuid4

from django.db import models
from django.utils import timezone


def session_expiry():
    return timezone.now() + timedelta(days=7)


class ProductSearchSession(models.Model):
    # NULL personal records predate authentication and cannot be attributed safely.
    owner = models.ForeignKey("auth.User", null=True, on_delete=models.CASCADE)
    notes = models.JSONField(default=list)
    compare_ids = models.JSONField(default=list)
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    workspace = models.CharField(max_length=16, choices=(("personal", "Personal"), ("temporary", "Temporary")))
    original_query = models.TextField()
    confirmed_query = models.TextField()
    categories = models.JSONField(default=list)
    conditions = models.JSONField(default=list)
    graph_state = models.JSONField(default=dict)
    created_at = models.DateTimeField(default=timezone.now, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)
    expires_at = models.DateTimeField(default=session_expiry, db_index=True)

    class Meta:
        db_table = "product_search_sessions"
        ordering = ("-created_at",)


class SessionMessage(models.Model):
    class Role(models.TextChoices):
        USER = "user", "User"
        ASSISTANT = "assistant", "Assistant"

    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    session = models.ForeignKey(ProductSearchSession, on_delete=models.CASCADE, related_name="messages")
    role = models.CharField(max_length=12, choices=Role.choices)
    text = models.TextField()
    product_ids = models.JSONField(default=list)
    grounded_fields = models.JSONField(default=list)
    created_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        db_table = "session_messages"
        ordering = ("created_at",)
