"""Tests for the hold-to-talk server.   Run:  pip install pytest   then   pytest

The first two tests are fast and need no model: they exist to catch a broken package combination
(for example PyAV 19 with faster-whisper 1.2.1) before a user does.
The last two download the small "tiny" Whisper model on first run (about 75 MB).
"""
import io
import os
import struct
import wave
from pathlib import Path

import pytest

os.environ.setdefault("WHISPER_MODEL", "tiny")      # fast model for tests; set before importing app
import app as server                               # noqa: E402

CLIP = Path(__file__).parent / "tests" / "hello.wav"


def silent_wav(seconds=0.2, rate=16000):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(struct.pack("<h", 0) * int(rate * seconds))
    buf.seek(0)
    return buf


def test_audio_stack_decodes_audio():
    """faster-whisper's audio decoder must work with the installed PyAV (the av 19 bug fails right here)."""
    from faster_whisper.audio import decode_audio
    samples = decode_audio(silent_wav())
    assert len(samples) == 3200                     # 0.2 s at 16 kHz


def test_missing_file_returns_400():
    resp = server.app.test_client().post("/api/transcribe")
    assert resp.status_code == 400
    assert "audio file is required" in resp.get_json()["error"]


def test_transcribes_the_sample_clip():
    with open(CLIP, "rb") as f:
        resp = server.app.test_client().post(
            "/api/transcribe?language=en",
            data={"audio": (io.BytesIO(f.read()), "hello.wav")},
            content_type="multipart/form-data",
        )
    assert resp.status_code == 200, resp.get_json()
    assert "test" in resp.get_json()["text"].lower()


def test_broken_upload_returns_json_error_not_a_crash():
    resp = server.app.test_client().post(
        "/api/transcribe",
        data={"audio": (io.BytesIO(b"this is not audio"), "bad.webm")},
        content_type="multipart/form-data",
    )
    assert resp.status_code == 500
    assert "error" in resp.get_json()
