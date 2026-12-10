"""Account authentication and Streamlit session helpers for the demo."""

from hashlib import pbkdf2_hmac
import hmac
import secrets

from models import ChatMessage, UserSession


AUTH_STATE_VERSION = 2
PASSWORD_ALGORITHM = "pbkdf2_sha256"
PASSWORD_ITERATIONS = 600_000
SALT_BYTES = 16
HASH_BYTES = 32
MAX_PASSWORD_LENGTH = 1024
INVALID_CREDENTIALS_MESSAGE = "Account ID or password is incorrect."
SUSPENDED_ACCOUNT_MESSAGE = "This account is suspended. Please contact a manager."
CHAT_GREETING = "Hello! How can I help you find a book today?"
SUPPORTED_ACCOUNT_ROLES = frozenset({"RC", "VP", "MR", "SU"})
BIOMETRIC_ROLES = frozenset({"RC", "VP", "SU"})


def normalize_account_id(account_id):
    """Trim account IDs and normalize their case for lookup."""
    if not isinstance(account_id, str):
        return ""
    return account_id.strip().upper()


def _account_has_supported_identity(account, normalized_id):
    """Reject malformed account records before trusting their identity or role."""
    if not isinstance(account, dict):
        return False

    account_id = account.get("userID")
    role = account.get("role")
    return (
        isinstance(account_id, str)
        and normalize_account_id(account_id) == normalized_id
        and isinstance(role, str)
        and role in SUPPORTED_ACCOUNT_ROLES
    )


def create_password_fields(password):
    """Return a salted PBKDF2 record for a password, suitable for JSON storage."""
    if (
        not isinstance(password, str)
        or not password
        or len(password) > MAX_PASSWORD_LENGTH
    ):
        raise ValueError("Password must contain between 1 and 1024 characters.")

    salt = secrets.token_bytes(SALT_BYTES)
    password_hash = pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        PASSWORD_ITERATIONS,
        dklen=HASH_BYTES,
    )
    return {
        "passwordAlgorithm": PASSWORD_ALGORITHM,
        "passwordIterations": PASSWORD_ITERATIONS,
        "passwordSalt": salt.hex(),
        "passwordHash": password_hash.hex(),
    }


def verify_account_password(account, password):
    """Verify a password record. Missing, malformed, or unsupported records fail closed."""
    if (
        not isinstance(account, dict)
        or not isinstance(password, str)
        or len(password) > MAX_PASSWORD_LENGTH
    ):
        return False

    if account.get("passwordAlgorithm") != PASSWORD_ALGORITHM:
        return False

    # Enforce the current supported cost instead of trusting an arbitrary
    # iteration count from a data file (which could cause excessive CPU work).
    if account.get("passwordIterations") != PASSWORD_ITERATIONS:
        return False

    try:
        salt = bytes.fromhex(account.get("passwordSalt", ""))
        expected_hash = bytes.fromhex(account.get("passwordHash", ""))
    except (TypeError, ValueError):
        return False

    if len(salt) != SALT_BYTES or len(expected_hash) != HASH_BYTES:
        return False

    candidate_hash = pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        PASSWORD_ITERATIONS,
        dklen=HASH_BYTES,
    )
    return hmac.compare_digest(candidate_hash, expected_hash)


def authenticate_account(db, account_id, password):
    """Return (status, account), where status is authenticated/invalid/suspended."""
    normalized_id = normalize_account_id(account_id)
    if (
        not normalized_id
        or not isinstance(password, str)
        or not password
        or len(password) > MAX_PASSWORD_LENGTH
    ):
        return "invalid", None

    account = db.get_user(normalized_id)
    if not _account_has_supported_identity(account, normalized_id):
        return "invalid", None

    if not verify_account_password(account, password):
        return "invalid", None

    if account.get("suspended", False):
        return "suspended", None

    return "authenticated", account


def _reset_user_data(session_state):
    """Clear identity-bound UI state while keeping the guest browsing session."""
    session_state["user"] = UserSession()
    session_state["auth_verified"] = False
    session_state["auth_method"] = None
    session_state["auth_account_name"] = None
    session_state["cart"] = {}
    session_state["messages"] = [ChatMessage(1, "ai", CHAT_GREETING)]
    session_state["chat_open"] = False
    session_state.pop("completed_order", None)


def initialize_auth_state(session_state):
    """Initialize auth state and invalidate profile-selector-era sessions once."""
    session_state.setdefault("user", UserSession())
    session_state.setdefault("cart", {})
    session_state.setdefault("messages", [ChatMessage(1, "ai", CHAT_GREETING)])
    session_state.setdefault("chat_open", False)
    session_state.setdefault("auth_notice", None)
    session_state.setdefault("auth_feedback", None)

    stored_version = session_state.get("auth_state_version")
    if stored_version != AUTH_STATE_VERSION:
        previous_user = session_state.get("user")
        was_logged_in = bool(
            getattr(previous_user, "is_logged_in", False)
            or session_state.get("auth_verified", False)
        )
        _reset_user_data(session_state)
        session_state["auth_state_version"] = AUTH_STATE_VERSION
        if was_logged_in:
            session_state["auth_notice"] = "Please sign in again to continue."
        return

    # Do not trust a logged-in flag without the marker set by password login.
    current_user = session_state.get("user")
    if (
        not session_state.get("auth_verified", False)
        and getattr(current_user, "is_logged_in", False)
    ):
        _reset_user_data(session_state)


def sign_in(session_state, account, auth_method="password"):
    """Establish a session from an account already verified by authenticate_account."""
    session_state["user"] = UserSession(
        user_id=account["userID"],
        user_rank=account.get("role", "VS"),
        is_logged_in=True,
        search_history=list(account.get("searchHistory", [])),
    )
    session_state["auth_verified"] = True
    session_state["auth_method"] = auth_method
    session_state["auth_account_name"] = account.get("name", account["userID"])
    session_state["auth_feedback"] = None
    session_state["auth_notice"] = None


def sign_out(session_state, notice=None):
    """End the current session and remove account-specific state."""
    _reset_user_data(session_state)
    session_state["auth_feedback"] = None
    session_state["auth_notice"] = notice


def revalidate_session(db, session_state):
    """Refresh the role from storage or revoke a missing/suspended account session."""
    initialize_auth_state(session_state)
    if not session_state.get("auth_verified", False):
        return False

    current_user = session_state.get("user")
    account_id = getattr(current_user, "user_id", None)
    if not account_id:
        sign_out(session_state, "Your session ended. Please sign in again.")
        return False

    account = db.get_user(normalize_account_id(account_id))
    if not _account_has_supported_identity(account, normalize_account_id(account_id)):
        sign_out(session_state, "Your account is no longer available. Please sign in again.")
        return False

    if account.get("suspended", False):
        sign_out(session_state, SUSPENDED_ACCOUNT_MESSAGE)
        return False

    if (
        account.get("role") in BIOMETRIC_ROLES
        and session_state.get("auth_method") not in {"face", "voice"}
    ):
        sign_out(session_state, "Please sign in with your enrolled face or voice.")
        return False

    current_user.user_id = account["userID"]
    current_user.user_rank = account.get("role", "VS")
    current_user.is_logged_in = True
    session_state["auth_account_name"] = account.get("name", account["userID"])
    return True


def take_auth_notice(session_state):
    """Return and clear a one-time session notice for the current page."""
    notice = session_state.get("auth_notice")
    session_state["auth_notice"] = None
    return notice
