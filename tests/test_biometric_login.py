import unittest
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

from services.auth_service import (
    BIOMETRIC_ROLES,
    create_password_fields,
    initialize_auth_state,
    revalidate_session,
)
from components import auth_components
from services.voice_auth import load_voiceprint, save_voiceprint, voice_features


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

    def test_password_always_works_for_customers(self):
        for voice in (None, [1.0] * 4):
            self.session.update(signin_account_id="U100", signin_password=self.password)
            with patch.object(auth_components, "load_voiceprint", return_value=voice):
                auth_components._submit_sign_in()
            self.assertTrue(self.session["auth_verified"])
            self.assertTrue(revalidate_session(self.db, self.session))

    def test_voice_stops_after_three_failures(self):
        recording = SimpleNamespace(getvalue=lambda: b"demo wav")
        self.session.update(voice_signin_id="U100", voice_signin_sample=recording)
        with patch.object(auth_components, "voice_features", return_value=[0.0, 1.0]), \
                patch.object(auth_components, "load_voiceprint", return_value=[1.0, 0.0]):
            for _ in range(3):
                auth_components._submit_voice_sign_in()
            self.assertIn("0 attempt", self.session["auth_feedback"])
            auth_components._submit_voice_sign_in()
        self.assertIn("failed 3 times", self.session["auth_feedback"])
        self.assertFalse(self.session["auth_verified"])

    def test_bad_recordings_are_explained(self):
        with self.assertRaisesRegex(ValueError, "could not be read"):
            voice_features(b"not audio")

    def test_manager_password_login_remains_available(self):
        self.session.update(signin_account_id="M100", signin_password=self.password)
        auth_components._submit_sign_in()
        self.assertTrue(self.session["auth_verified"])
        self.assertEqual(self.session["user"].user_id, "M100")

    def test_voice_callback_establishes_revalidatable_biometric_session(self):
        recording = SimpleNamespace(getvalue=lambda: b"demo wav")
        self.session.update(voice_signin_id="U100", voice_signin_sample=recording)

        with patch.object(auth_components, "voice_features", return_value=[1.0] * 26), \
                patch.object(auth_components, "load_voiceprint", return_value=[1.0] * 26), \
                patch.object(auth_components, "voice_matches", return_value=True):
            auth_components._submit_voice_sign_in()

        self.assertTrue(self.session["auth_verified"])
        self.assertEqual(self.session["auth_method"], "voice")
        self.assertTrue(revalidate_session(self.db, self.session))

    def test_voice_enrollment_saves_template_separately_from_account_record(self):
        recording = SimpleNamespace(getvalue=lambda: b"demo wav")
        self.session.update(
            voice_enroll_id="U100",
            voice_enroll_password=self.password,
            voice_enroll_sample=recording,
        )
        with patch.object(auth_components, "voice_features", return_value=[1.0] * 26), \
                patch.object(auth_components, "save_voiceprint") as save_template:
            auth_components._submit_voice_enrollment()

        save_template.assert_called_once_with("U100", [1.0] * 26)
        self.assertNotIn("voiceprint", self.db.accounts["U100"])

    def test_voiceprint_storage_is_separate_and_round_trips(self):
        with tempfile.TemporaryDirectory() as directory:
            path = f"{directory}/voiceprints.txt"
            save_voiceprint("u100", [0.25, 0.75], path=path)
            self.assertEqual(load_voiceprint("U100", path=path), [0.25, 0.75])

            save_voiceprint("U100", None, path=path)
            self.assertIsNone(load_voiceprint("U100", path=path))

    def test_roles_requiring_biometrics_are_the_expected_roles(self):
        self.assertEqual(BIOMETRIC_ROLES, {"RC", "VP"})


if __name__ == "__main__":
    unittest.main()
