"""Safe, structured writes for credential audit events."""

from uuid import UUID

from apps.accounts.models import CredentialAuditLog


def record_credential_event(
    *,
    credential_id: UUID | str,
    event: str,
) -> CredentialAuditLog:
    """Persist an event by opaque credential ID; secrets are not accepted here."""
    try:
        parsed_id = credential_id if isinstance(credential_id, UUID) else UUID(str(credential_id))
    except (TypeError, ValueError, AttributeError) as exc:
        raise ValueError("credential_id must be an opaque UUID") from exc

    if event not in CredentialAuditLog.Event.values:
        raise ValueError("Unsupported credential audit event")

    return CredentialAuditLog.objects.create(
        credential_id=parsed_id,
        event=event,
    )
