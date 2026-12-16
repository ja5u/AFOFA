"""Account-related security audit records."""

from django.db import models
from django.conf import settings
from uuid import uuid4
from django.utils import timezone


class Account(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="account")
    public_id = models.UUIDField(default=uuid4, unique=True, editable=False)
    expires_at = models.DateTimeField(null=True, blank=True, db_index=True)
    preferences = models.JSONField(default=dict)

    @property
    def temporary(self):
        return self.expires_at is not None

    @property
    def workspace(self):
        return "temporary" if self.temporary else "personal"


class CredentialAuditLog(models.Model):
    """Audit temporary-password lifecycle events without recording the password."""

    class Event(models.TextChoices):
        ISSUED = "issued", "Issued"
        USED = "used", "Used"
        EXPIRED = "expired", "Expired"
        REVOKED = "revoked", "Revoked"

    credential_id = models.UUIDField()
    event = models.CharField(max_length=24, choices=Event.choices)
    occurred_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        db_table = "credential_audit_logs"
        indexes = [
            models.Index(fields=("credential_id", "occurred_at"), name="idx_cred_audit_timeline"),
        ]
        ordering = ("-occurred_at", "-id")
