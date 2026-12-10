"""Voice sign-in (UC-004): a speaker model turns speech into a vector to compare.

Vectors are kept in data/voices.txt, which is never committed. Recordings are not stored.
"""

import io
import json
import os
import wave
from functools import lru_cache

import numpy as np

from services.face_service import _model_path

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VOICEPRINTS_FILE = os.path.join(BASE_DIR, "data", "voices.txt")
MODEL_URL = "https://github.com/k2-fsa/sherpa-onnx/releases/download/speaker-recongition-models/"
MODEL = (
    "wespeaker_en_voxceleb_resnet34_LM.onnx",
    "ce2c5db3fb2c438f1d58de35577c951bc27ea0d41ef74968de4a480a1a59e39b",
)
MIN_SECONDS, MAX_SECONDS = 1.5, 15


def load_voiceprints(path=None):
    """Read local-only voice templates, failing closed if the file is invalid."""
    try:
        with open(path or VOICEPRINTS_FILE, encoding="utf-8") as source:
            records = json.load(source)
        return records if isinstance(records, dict) else {}
    except (OSError, ValueError):
        return {}


def load_voiceprint(account_id, path=None):
    """Return one account's local voice template, if it has been enrolled."""
    return load_voiceprints(path).get(str(account_id or "").strip().upper())


def save_voiceprint(account_id, vector, path=None):
    """Store or remove a local voice template without changing tracked account data."""
    account_key = str(account_id or "").strip().upper()
    if not account_key:
        raise ValueError("An account ID is required to save a voiceprint.")
    target = path or VOICEPRINTS_FILE
    records = load_voiceprints(target)
    if vector is None:
        records.pop(account_key, None)
    else:
        records[account_key] = [float(value) for value in vector]
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with open(target, "w", encoding="utf-8") as destination:
        json.dump(records, destination, indent=2)


@lru_cache(maxsize=1)
def _extractor():
    import sherpa_onnx  # loaded on first use, so the rest of the store works without it

    config = sherpa_onnx.SpeakerEmbeddingExtractorConfig(model=_model_path(MODEL, MODEL_URL))
    return sherpa_onnx.SpeakerEmbeddingExtractor(config)


def voice_features(audio_bytes):
    """Unit vector for the speaker; ValueError tells the user what to fix."""
    try:
        with wave.open(io.BytesIO(audio_bytes), "rb") as wav:
            rate, channels, width = wav.getframerate(), wav.getnchannels(), wav.getsampwidth()
            if width != 2:
                raise ValueError
            samples = np.frombuffer(wav.readframes(wav.getnframes()), dtype="<i2")
    except (wave.Error, EOFError, ValueError):
        raise ValueError("That recording could not be read. Please record again.") from None

    audio = samples.reshape(-1, channels).mean(axis=1).astype(np.float32) / 32768
    if not MIN_SECONDS <= len(audio) / rate <= MAX_SECONDS:
        raise ValueError("Please record the whole sentence, about 2 to 5 seconds.")
    if np.sqrt(np.mean(audio ** 2)) < 0.003:
        raise ValueError("The recording is too quiet. Check your microphone and speak up.")

    extractor = _extractor()
    stream = extractor.create_stream()
    stream.accept_waveform(sample_rate=rate, waveform=audio)
    stream.input_finished()
    vector = np.array(extractor.compute(stream))
    return (vector / np.linalg.norm(vector)).round(6).tolist()


def voice_matches(enrolled, sample, threshold=0.5):
    """Compare two speaker vectors using cosine similarity."""
    left, right = np.asarray(enrolled, dtype=float), np.asarray(sample, dtype=float)
    if left.shape != right.shape or left.ndim != 1:
        return False
    norm = np.linalg.norm(left) * np.linalg.norm(right)
    return bool(norm > 0 and np.dot(left, right) / norm >= threshold)
