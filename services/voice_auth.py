"""Small speaker-matching demo based on averaged MFCC features.

This is an educational classifier for a controlled classroom demo, not a
production biometric. It stores a feature vector rather than the recording.
"""

import io
import json
import os
import wave

import numpy as np

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VOICEPRINTS_FILE = os.path.join(BASE_DIR, "data", "voiceprints.txt")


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


def voice_features(audio_bytes):
    """Return a compact MFCC mean/std vector from a browser-recorded WAV."""
    try:
        with wave.open(io.BytesIO(audio_bytes), "rb") as wav:
            rate = wav.getframerate()
            channels = wav.getnchannels()
            width = wav.getsampwidth()
            frames = wav.getnframes()
            if width != 2 or rate < 8000 or frames < rate // 2 or frames > rate * 12:
                return None
            audio = np.frombuffer(wav.readframes(frames), dtype="<i2").astype(np.float32)
        audio = audio.reshape(-1, channels).mean(axis=1) / 32768.0
    except (wave.Error, ValueError, OSError):
        return None

    frame_len = int(rate * 0.025)
    hop = int(rate * 0.010)
    if len(audio) < frame_len:
        return None
    frames = np.lib.stride_tricks.sliding_window_view(audio, frame_len)[::hop]
    frames = frames * np.hamming(frame_len).astype(np.float32)
    spectrum = np.abs(np.fft.rfft(frames, n=512)) ** 2
    # A compact mel-like triangular filter bank.
    bins = np.linspace(0, spectrum.shape[1] - 1, 28).astype(int)
    energies = np.stack([
        np.max(spectrum[:, bins[i]:bins[i + 2] + 1], axis=1)
        for i in range(26)
    ], axis=1)
    log_energies = np.log(energies + 1e-8)
    indices = np.arange(energies.shape[1], dtype=np.float32)
    transform = np.cos(
        (np.pi / energies.shape[1]) * (indices + 0.5)[:, None] * indices[None, :]
    )
    transform[0, :] *= np.sqrt(1 / energies.shape[1])
    transform[1:, :] *= np.sqrt(2 / energies.shape[1])
    cepstra = (log_energies @ transform.T)[:, 1:14]
    vector = np.concatenate((cepstra.mean(axis=0), cepstra.std(axis=0)))
    norm = np.linalg.norm(vector)
    if not np.isfinite(vector).all() or norm == 0:
        return None
    return (vector / norm).round(6).tolist()


def voice_matches(enrolled, sample, threshold=0.88):
    """Compare feature vectors using cosine similarity."""
    try:
        left = np.asarray(enrolled, dtype=float)
        right = np.asarray(sample, dtype=float)
        if left.shape != right.shape or left.ndim != 1 or left.size != 26:
            return False
        similarity = float(np.dot(left, right) / (np.linalg.norm(left) * np.linalg.norm(right)))
        return np.isfinite(similarity) and similarity >= threshold
    except (TypeError, ValueError, ZeroDivisionError):
        return False
