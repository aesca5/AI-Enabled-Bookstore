import os
import sys
import tempfile
import unittest

import cv2
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, "src")]

from services.face_service import authenticate_face, best_match, face_vector, load_faces, save_face  # noqa: E402
from storage_manager import StorageManager  # noqa: E402

ANN, BOB = np.eye(128)[0], np.eye(128)[1]


class FaceServiceTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = os.path.join(tmp.name, "faces.txt")
        self.db = StorageManager(tmp.name)
        for user_id, suspended in (("U1", False), ("U2", True)):
            self.db.upsert_user({"userID": user_id, "name": user_id, "role": "RC", "balance": 1, "suspended": suspended})
        save_face("U1", ANN, self.path)
        save_face("U2", BOB, self.path)

    def test_best_match_picks_closest_above_threshold(self):
        faces = load_faces(self.path)
        self.assertEqual(best_match(0.9 * ANN + 0.1 * BOB, faces), "U1")
        self.assertIsNone(best_match(np.eye(128)[5], faces))
        self.assertIsNone(best_match(ANN, {}))

    def test_authenticate(self):
        self.assertEqual(authenticate_face(self.db, ANN, self.path)[1]["userID"], "U1")
        self.assertEqual(authenticate_face(self.db, BOB, self.path), ("suspended", None))
        self.assertEqual(authenticate_face(self.db, np.eye(128)[5], self.path), ("invalid", None))

    def test_deleted_account_cannot_sign_in(self):
        save_face("GONE", np.eye(128)[7], self.path)
        self.assertEqual(authenticate_face(self.db, np.eye(128)[7], self.path), ("invalid", None))

    def test_remove_face(self):
        save_face("U1", None, self.path)
        self.assertEqual(list(load_faces(self.path)), ["U2"])

    def test_unreadable_photo(self):
        with self.assertRaisesRegex(ValueError, "could not be read"):
            face_vector(b"not an image")


if __name__ == "__main__":
    unittest.main()
