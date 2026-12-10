"""Face sign-in (UC-004): YuNet finds the face, SFace turns it into a vector to compare.

Vectors are kept in data/faces.txt, which is never committed. Photos are not stored.
"""
import hashlib
import json
import os
import urllib.request

import cv2
import numpy as np

from services.auth_service import _account_has_supported_identity, normalize_account_id

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODEL_DIR = os.path.join(BASE_DIR, "face_models")
FACES_FILE = os.path.join(BASE_DIR, "data", "faces.txt")
MODEL_URL = "https://github.com/opencv/opencv_zoo/raw/48b10fa505aeb51fbd127fc60a5c660040e823b7/models/"
DETECTOR = (
    "face_detection_yunet/face_detection_yunet_2023mar.onnx",
    "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4",
)
RECOGNIZER = (
    "face_recognition_sface/face_recognition_sface_2021dec.onnx",
    "0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79",
)
MATCH_THRESHOLD = 0.45  # cosine similarity; stricter than SFace's suggested 0.363
MAX_ATTEMPTS = 3
MAX_SIDE = 640


def _model_path(model):
    """Download a model on first use (about 39 MB in total) and verify it."""
    name, sha256 = model
    path = os.path.join(MODEL_DIR, os.path.basename(name))
    if not os.path.exists(path):
        os.makedirs(MODEL_DIR, exist_ok=True)
        with urllib.request.urlopen(MODEL_URL + name, timeout=60) as response:
            data = response.read()
        if hashlib.sha256(data).hexdigest() != sha256:
            raise OSError(f"{name} failed its integrity check.")
        with open(path + ".part", "wb") as f:
            f.write(data)
        os.replace(path + ".part", path)
    return path


def face_vector(image_bytes):
    """Unit vector for the closest face in a photo; ValueError tells the user what to fix."""
    image = cv2.imdecode(np.frombuffer(image_bytes, np.uint8), cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError("That photo could not be read. Please take another one.")
    scale = MAX_SIDE / max(image.shape[:2])
    if scale < 1:
        image = cv2.resize(image, None, fx=scale, fy=scale)

    height, width = image.shape[:2]
    detector = cv2.FaceDetectorYN.create(_model_path(DETECTOR), "", (width, height), 0.8)
    _, faces = detector.detect(image)
    if faces is None:
        raise ValueError("No face found. Face the camera in good light and try again.")
    # Use the closest face; people in the background are fine.
    faces = sorted(faces, key=lambda f: -f[2] * f[3])
    if len(faces) > 1 and faces[1][2] * faces[1][3] > 0.6 * faces[0][2] * faces[0][3]:
        raise ValueError("Two faces are equally close. Only you should be in front of the camera.")

    recognizer = cv2.FaceRecognizerSF.create(_model_path(RECOGNIZER), "")
    vector = recognizer.feature(recognizer.alignCrop(image, faces[0])).flatten()
    return vector / np.linalg.norm(vector)


def load_faces(path=None):
    try:
        with open(path or FACES_FILE, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save_face(user_id, vector, path=None):
    """Set a user's face; None removes it."""
    faces = load_faces(path)
    faces.pop(user_id, None)
    if vector is not None:
        faces[user_id] = [round(float(x), 6) for x in vector]
    with open(path or FACES_FILE, "w", encoding="utf-8") as f:
        json.dump(faces, f)


def best_match(vector, faces):
    """ID of the most similar enrolled user, or None if nobody is similar enough."""
    scores = {user_id: float(np.dot(vector, known)) for user_id, known in faces.items()}
    best = max(scores, key=scores.get, default=None)
    return best if best is not None and scores[best] >= MATCH_THRESHOLD else None


def authenticate_face(db, vector, path=None):
    """Same contract as authenticate_account: (status, account)."""
    user_id = best_match(vector, load_faces(path))
    account = db.get_user(user_id) if user_id else None
    if not _account_has_supported_identity(account, normalize_account_id(user_id)):
        return "invalid", None
    if account.get("suspended", False):
        return "suspended", None
    return "authenticated", account
