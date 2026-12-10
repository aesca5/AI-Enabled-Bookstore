import unittest
from types import SimpleNamespace
from unittest.mock import patch

from services.auth_service import (
    BIOMETRIC_ROLES,
    create_password_fields,
    initialize_auth_state,
    revalidate_session,
)
from components import auth_components


class FakeDatabase:
    def __init__(self, accounts):
        self.accounts = {item["userID"]: dict(item) for item in accounts}

    def get_user(self, user_id):
        account = self.accounts.get(user_id)
        return dict(account) if account else None

    def upsert_user(self, account):
        self.accounts[account["userID"]] = dict(account)


class BiometricLoginTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.password = "test-password"
        cls.customer = {
            "userID": "U100",
            "role": "RC",
            "suspended": False,
            **create_password_fields(cls.password),
        }
        cls.manager = {
            "userID": "M100",
            "role": "MR",
            "suspended": False,
            **create_password_fields(cls.password),
        }

    def setUp(self):
        self.db = FakeDatabase([self.customer, self.manager])
        self.session = {}
        initialize_auth_state(self.session)
        self.streamlit_stub = SimpleNamespace(session_state=self.session)
        self.patches = [
            patch.object(auth_components, "st", self.streamlit_stub),
            patch.object(auth_components, "get_db", return_value=self.db),
        ]
        for active_patch in self.patches:
            active_patch.start()
            self.addCleanup(active_patch.stop)

    def test_password_does_not_sign_in_biometric_roles_before_or_after_enrollment(self):
        self.session.update(signin_account_id="U100", signin_password=self.password)
        auth_components._submit_sign_in()
        self.assertFalse(self.session["auth_verified"])
        self.assertIn("voice sign-in", self.session["auth_feedback"])

        enrolled = dict(self.customer, voiceprint=[1.0] * 26)
        self.db.upsert_user(enrolled)
        self.session.update(signin_account_id="U100", signin_password=self.password)
        auth_components._submit_sign_in()
        self.assertFalse(self.session["auth_verified"])
        self.assertIn("voice sign-in", self.session["auth_feedback"])

    def test_manager_password_login_remains_available(self):
        self.session.update(signin_account_id="M100", signin_password=self.password)
        auth_components._submit_sign_in()
        self.assertTrue(self.session["auth_verified"])
        self.assertEqual(self.session["user"].user_id, "M100")

    def test_voice_callback_establishes_revalidatable_biometric_session(self):
        enrolled = dict(self.customer, voiceprint=[1.0] * 26)
        self.db.upsert_user(enrolled)
        recording = SimpleNamespace(getvalue=lambda: b"demo wav")
        self.session.update(voice_signin_id="U100", voice_signin_sample=recording)

        with patch.object(auth_components, "voice_features", return_value=[1.0] * 26), \
                patch.object(auth_components, "voice_matches", return_value=True):
            auth_components._submit_voice_sign_in()

        self.assertTrue(self.session["auth_verified"])
        self.assertEqual(self.session["auth_method"], "voice")
        self.assertTrue(revalidate_session(self.db, self.session))

    def test_roles_requiring_biometrics_are_the_expected_roles(self):
        self.assertEqual(BIOMETRIC_ROLES, {"RC", "VP", "SU"})


if __name__ == "__main__":
    unittest.main()
