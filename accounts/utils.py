"""Session persistence, deterministic bootstrap password, and serverless hydration helpers."""
import hashlib
import hmac
import logging

from django.conf import settings
from django.contrib.auth.hashers import make_password
from django.db import transaction

logger = logging.getLogger('scholar_lens')

_ALPHANUM = 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789'
SNAPSHOT_SESSION_KEY = '_sl_user'


def make_bootstrap_password(username: str, raw_password: str) -> str:
    """
    Generate a salted PBKDF2-SHA256 password hash deterministically tied to SECRET_KEY.

    Used when seeding built-in/demo accounts so independent serverless instances
    produce identical password hashes (and therefore matching _auth_user_hash values)
    without ever hardcoding static salts in source control.
    """
    secret = (settings.SECRET_KEY or '').encode('utf-8')
    digest = hmac.new(
        secret,
        f"scholar-lens-bootstrap:{username}".encode('utf-8'),
        hashlib.sha256,
    ).digest()
    salt = ''.join(_ALPHANUM[b % len(_ALPHANUM)] for b in digest[:22])
    return make_password(raw_password, salt=salt)


def sync_session_user_snapshot(request, user) -> None:
    """Persist lightweight signed-session identity snapshot in ephemeral serverless mode."""
    if not getattr(settings, 'SERVERLESS_EPHEMERAL_DB', False):
        return
    if request is None or user is None or not getattr(user, 'pk', None):
        return

    from accounts.models import UserProfile
    profile = UserProfile.objects.filter(user=user).first()

    request.session[SNAPSHOT_SESSION_KEY] = {
        'u': user.username,
        'e': user.email or '',
        'fn': user.first_name or '',
        'ln': user.last_name or '',
        'pw': user.password,
        'st': bool(user.is_staff),
        'su': bool(user.is_superuser),
        'role': profile.role if profile else 'STUDENT',
        'inst': (profile.institution or '') if profile else '',
        'grps': list(user.groups.values_list('name', flat=True)),
    }


def ensure_user_from_snapshot(request) -> None:
    """
    Rehydrate an authenticated user into an isolated serverless SQLite container
    if the user record does not yet exist locally or suffered a PK/salt mismatch.

    Runs only when SERVERLESS_EPHEMERAL_DB is enabled (serverless without external DATABASE_URL).
    """
    if not getattr(settings, 'SERVERLESS_EPHEMERAL_DB', False):
        return

    session = getattr(request, 'session', None)
    if session is None:
        return

    auth_id = session.get('_auth_user_id')
    meta = session.get(SNAPSHOT_SESSION_KEY)
    if not auth_id or not isinstance(meta, dict):
        return

    username = meta.get('u')
    pw_hash = meta.get('pw')
    if not username or not pw_hash:
        return

    from django.contrib.auth import BACKEND_SESSION_KEY, HASH_SESSION_KEY, SESSION_KEY
    from django.contrib.auth.models import Group, User
    from django.utils.crypto import constant_time_compare

    session_hash = session.get(HASH_SESSION_KEY)
    expected_hash = User(password=pw_hash).get_session_auth_hash()
    if not session_hash or not constant_time_compare(session_hash, expected_hash):
        return

    try:
        # Fast path when this warm container already has the exact matching user record
        if str(auth_id).isdigit() and User.objects.filter(
            pk=int(auth_id),
            username=username,
            password=pw_hash,
            email=meta.get('e', ''),
            first_name=meta.get('fn', ''),
            last_name=meta.get('ln', ''),
            is_active=True,
        ).exists():
            return
    except Exception:
        pass

    try:
        with transaction.atomic():
            user = User.objects.filter(username=username).first()
            if user is None:
                user = User(username=username)
            user.email = meta.get('e', '')
            user.first_name = meta.get('fn', '')
            user.last_name = meta.get('ln', '')
            user.password = pw_hash
            user.is_staff = bool(meta.get('st', False))
            user.is_superuser = bool(meta.get('su', False))
            user.is_active = True
            user.save()

            from accounts.models import UserProfile
            UserProfile.objects.update_or_create(
                user=user,
                defaults={
                    'role': meta.get('role', 'STUDENT'),
                    'institution': meta.get('inst', ''),
                },
            )

            try:
                from researchers.models import ResearcherProfile
                ResearcherProfile.objects.get_or_create(user=user)
            except Exception:
                pass

            group_names = meta.get('grps') or []
            if group_names:
                groups = [Group.objects.get_or_create(name=g)[0] for g in group_names]
                user.groups.set(groups)

            # Realign session keys to this container's local user PK & session auth hash
            session[SESSION_KEY] = str(user.pk)
            if not session.get(BACKEND_SESSION_KEY):
                session[BACKEND_SESSION_KEY] = 'django.contrib.auth.backends.ModelBackend'
            session[HASH_SESSION_KEY] = user.get_session_auth_hash()
    except Exception as exc:
        logger.warning("Serverless session hydration notice for %s: %s", username, exc)
