import json
import secrets
from datetime import timedelta
from uuid import uuid4

from django.contrib.auth import authenticate, get_user_model, login, logout
from django.contrib.auth.password_validation import validate_password
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import IntegrityError, transaction
from django.http import JsonResponse
from django.middleware.csrf import get_token
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods
from django.views.decorators.debug import sensitive_variables

from .audit import record_credential_event
from .models import Account, CredentialAuditLog

User = get_user_model()


def _state(request):
    result = {"csrf": get_token(request), "account": None}
    if request.user.is_authenticated and hasattr(request.user, "account"):
        user = request.user
        account = user.account
        result["account"] = {
            "id": str(account.public_id), "workspace": account.workspace,
            "expiresAt": account.expires_at.isoformat() if account.temporary else None,
            "remainingMs": max(0, int((account.expires_at - timezone.now()).total_seconds()*1000))
                           if account.temporary else None,
            "profile": {"name": user.first_name, "email": user.email, "role": "", "teamSize": "",
                        "focusPreference": "", **account.preferences},
        }
    return result


def _error(detail, status=400):
    return JsonResponse({"detail": detail}, status=status)


def _limited(request, action):
    key = f"auth:{action}:{request.META.get('REMOTE_ADDR')}"
    if cache.add(key, 1, timeout=60):
        return False
    return cache.incr(key) > 12


@never_cache
@require_http_methods(["GET", "POST"])
@sensitive_variables("data", "password", "credentials")
def account_api(request, action):
    # Plain Django views retain CsrfViewMiddleware protection even before login.
    if request.method == "GET":
        return JsonResponse(_state(request)) if action == "session" else _error("Unknown action.", 404)
    try:
        data = json.loads(request.body or b"{}")
    except (ValueError, UnicodeError):
        return _error("Invalid request.")
    if not isinstance(data, dict) or not all(isinstance(v, str) for v in data.values()):
        return _error("Invalid input.")
    if action == "logout":
        logout(request)
        return JsonResponse(_state(request))
    if action == "profile":
        if not request.user.is_authenticated or not hasattr(request.user, "account"):
            return _error("Sign in again.", 401)
        account = request.user.account
        if account.temporary:
            return _error("Temporary accounts have a fixed profile.", 403)
        name = data.get("name", "").strip()
        if not 2 <= len(name) <= 150:
            return _error("Enter a name between 2 and 150 characters.")
        account.preferences = {k: data.get(k, "").strip()[:500] for k in ("role", "teamSize", "focusPreference")}
        with transaction.atomic():
            request.user.first_name = name
            request.user.save(update_fields=["first_name"])
            account.save(update_fields=["preferences"])
        return JsonResponse(_state(request))
    if action not in {"register", "login", "temporary"}:
        return _error("Unknown action.", 404)
    if request.user.is_authenticated:
        return _error("Sign out before changing accounts.", 409)
    if _limited(request, action):
        return _error("Too many attempts. Try again in one minute.", 429)

    username = data.get("email", "").strip().lower()
    password = data.get("password", "")
    credentials = None
    if action == "temporary":
        username = "guest-" + uuid4().hex
        password = secrets.token_urlsafe(18)
        credentials = {"username": username, "password": password}
        with transaction.atomic():
            user = User.objects.create_user(username=username, first_name=username, password=password)
            account = Account.objects.create(user=user, expires_at=timezone.now() + timedelta(minutes=30))
            record_credential_event(credential_id=account.public_id, event=CredentialAuditLog.Event.ISSUED)
    elif action == "register":
        name = data.get("name", "").strip()
        if not 2 <= len(name) <= 150 or len(username) > 150 or len(password) > 256:
            return _error("Check your name, email and password lengths.")
        try:
            validate_email(username)
            user = User(username=username, email=username, first_name=name)
            validate_password(password, user)
            user.set_password(password)
            with transaction.atomic():
                user.save(force_insert=True)
                account = Account.objects.create(user=user)
        except ValidationError as exc:
            return _error(" ".join(exc.messages))
        except IntegrityError:
            return _error("This email cannot be registered. Try signing in.", 409)
    else:
        if not username or not password or len(password) > 256 or len(username) > 150:
            return _error("Invalid credentials.", 401)
        user = authenticate(request, username=username, password=password)
        if user is None or not hasattr(user, "account"):
            return _error("Incorrect credentials or expired temporary account.", 401)
        account = user.account
    login(request, user)
    if account.temporary:
        request.session.set_expiry(account.expires_at)
        record_credential_event(credential_id=account.public_id, event=CredentialAuditLog.Event.USED)
    payload = _state(request)
    if credentials:
        payload["credentials"] = credentials
    return JsonResponse(payload)

