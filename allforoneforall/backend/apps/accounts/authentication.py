from django.contrib.auth.backends import ModelBackend
from django.utils import timezone

from .audit import record_credential_event
from .models import Account, CredentialAuditLog


class AccountBackend(ModelBackend):
    """Django calls this guard both on password login and when restoring sessions."""

    def user_can_authenticate(self, user):
        if not super().user_can_authenticate(user):
            return False
        try:
            account = user.account
        except Account.DoesNotExist:
            return user.is_staff
        if account.temporary and account.expires_at <= timezone.now():
            if type(user).objects.filter(pk=user.pk, is_active=True).update(is_active=False):
                record_credential_event(credential_id=account.public_id, event=CredentialAuditLog.Event.EXPIRED)
            return False
        return True
