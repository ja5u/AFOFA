from uuid import uuid4
from unittest.mock import patch

from django.test import SimpleTestCase

from apps.accounts.audit import record_credential_event
from apps.accounts.models import CredentialAuditLog


class CredentialAuditLogTests(SimpleTestCase):
    def test_service_writes_only_opaque_id_and_event(self):
        credential_id = uuid4()

        with patch.object(CredentialAuditLog.objects, "create") as create:
            record_credential_event(
                credential_id=credential_id,
                event=CredentialAuditLog.Event.USED,
            )

        self.assertEqual(create.call_args.kwargs, {
            "credential_id": credential_id,
            "event": CredentialAuditLog.Event.USED,
        })
        self.assertNotIn("password", {field.name for field in CredentialAuditLog._meta.fields})

    def test_rejects_invalid_ids_and_event_values(self):
        with self.assertRaises(ValueError):
            record_credential_event(
                credential_id="the-password-is-not-an-id",
                event=CredentialAuditLog.Event.USED,
            )

        with self.assertRaises(ValueError):
            record_credential_event(
                credential_id=uuid4(),
                event="unknown-event",
            )
