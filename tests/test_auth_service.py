import unittest

from models import UserSession
from services.auth_service import (
    AUTH_STATE_VERSION,
    INVALID_CREDENTIALS_MESSAGE,
    authenticate_account,
    create_password_fields,
    initialize_auth_state,
    revalidate_session,
    sign_in,
    sign_out,
    verify_account_password,
)


class FakeDatabase:
    def __init__(self, accounts):
        self.accounts = {account["userID"]: dict(account) for account in accounts}

    def get_user(self, user_id):
        account = self.accounts.get(user_id)
        return dict(account) if account else None


class AuthenticationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.password = "test-password"
        cls.account = {
            "userID": "U100",
            "name": "Test Customer",
            "role": "RC",
            "suspended": False,
            **create_password_fields(cls.password),
        }

    def test_password_hash_is_salted_and_verifies(self):
        second_hash = create_password_fields(self.password)
        self.assertNotEqual(self.account["passwordSalt"], second_hash["passwordSalt"])
        self.assertNotIn("password", self.account)
        self.assertTrue(verify_account_password(self.account, self.password))
        self.assertFalse(verify_account_password(self.account, "wrong-password"))

    def test_missing_or_malformed_hash_fails_closed(self):
        account_without_hash = {
            "userID": "U101",
            "role": "RC",
            "suspended": False,
        }
        malformed_hash = dict(self.account, passwordHash="not-hex")

        self.assertEqual(
            authenticate_account(
                FakeDatabase([account_without_hash]), "U101", "anything"
            )[0],
            "invalid",
        )
        self.assertFalse(verify_account_password(malformed_hash, self.password))

    def test_login_normalizes_account_id_and_rejects_bad_credentials(self):
        db = FakeDatabase([self.account])

        status, account = authenticate_account(db, " u100 ", self.password)
        self.assertEqual(status, "authenticated")
        self.assertEqual(account["userID"], "U100")
        self.assertEqual(
            authenticate_account(db, "U100", "wrong-password"),
            ("invalid", None),
        )
        self.assertEqual(
            authenticate_account(db, "UNKNOWN", self.password),
            ("invalid", None),
        )
        self.assertEqual(INVALID_CREDENTIALS_MESSAGE, "Account ID or password is incorrect.")

    def test_suspended_account_is_rejected_only_after_password_verifies(self):
        suspended_account = dict(self.account, suspended=True)
        db = FakeDatabase([suspended_account])

        self.assertEqual(
            authenticate_account(db, "U100", "wrong-password")[0], "invalid"
        )
        self.assertEqual(
            authenticate_account(db, "U100", self.password)[0], "suspended"
        )

    def test_legacy_profile_session_is_invalidated(self):
        session = {
            "user": UserSession(user_id="U100", user_rank="RC", is_logged_in=True),
            "cart": {1: 2},
        }

        initialize_auth_state(session)

        self.assertEqual(session["auth_state_version"], AUTH_STATE_VERSION)
        self.assertFalse(session["user"].is_logged_in)
        self.assertFalse(session["auth_verified"])
        self.assertEqual(session["cart"], {})
        self.assertIn("sign in again", session["auth_notice"].lower())

    def test_revalidation_refreshes_role_and_revokes_suspended_account(self):
        db = FakeDatabase([self.account])
        session = {}
        initialize_auth_state(session)
        status, account = authenticate_account(db, "U100", self.password)
        self.assertEqual(status, "authenticated")
        sign_in(session, account, auth_method="voice")

        db.accounts["U100"]["role"] = "VP"
        self.assertTrue(revalidate_session(db, session))
        self.assertEqual(session["user"].user_rank, "VP")

        db.accounts["U100"]["suspended"] = True
        session["cart"] = {1: 1}
        session["messages"].append("private chat text")
        session["completed_order"] = {"orderID": "ORD-TEST"}
        self.assertFalse(revalidate_session(db, session))
        self.assertFalse(session["user"].is_logged_in)
        self.assertEqual(session["cart"], {})
        self.assertEqual(len(session["messages"]), 1)
        self.assertNotIn("completed_order", session)
        self.assertIn("suspended", session["auth_notice"].lower())

    def test_biometric_account_requires_face_or_voice_session_method(self):
        db = FakeDatabase([self.account])

        password_session = {}
        initialize_auth_state(password_session)
        sign_in(password_session, self.account)
        self.assertFalse(revalidate_session(db, password_session))
        self.assertFalse(password_session["user"].is_logged_in)

        for method in ("voice", "face"):
            with self.subTest(method=method):
                session = {}
                initialize_auth_state(session)
                sign_in(session, self.account, auth_method=method)
                self.assertTrue(revalidate_session(db, session))

    def test_pre_biometric_session_version_is_invalidated(self):
        session = {
            "auth_state_version": AUTH_STATE_VERSION - 1,
            "auth_verified": True,
            "user": UserSession(user_id="U100", user_rank="RC", is_logged_in=True),
        }

        initialize_auth_state(session)

        self.assertFalse(session["user"].is_logged_in)
        self.assertFalse(session["auth_verified"])

    def test_sign_out_clears_cart_chat_and_identity(self):
        session = {}
        initialize_auth_state(session)
        sign_in(session, self.account)
        session["cart"] = {1: 1}
        session["messages"].append("account-specific chat")

        sign_out(session)

        self.assertFalse(session["auth_verified"])
        self.assertFalse(session["user"].is_logged_in)
        self.assertIsNone(session["user"].user_id)
        self.assertEqual(session["cart"], {})
        self.assertEqual(len(session["messages"]), 1)


if __name__ == "__main__":
    unittest.main()
