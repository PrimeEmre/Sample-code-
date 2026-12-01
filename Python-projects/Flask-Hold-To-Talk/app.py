"""Hold-to-talk speech to text.

The browser records the microphone while a button is held down and uploads the clip.
Flask hands it to faster-whisper, which runs on the CPU, and returns the text as JSON.
No browser speech API and no external speech service is involved.

Run:  python app.py       then open  http://localhost:5000
"""
import os
import tempfile

from flask import Flask, jsonify, request, send_from_directory

BASE = os.path.dirname(os.path.abspath(__file__))
MODEL_SIZE = os.environ.get("WHISPER_MODEL", "small")   # tiny, base, small, medium ...

app = Flask(__name__)
_model = None


def get_model():
    """Load the model on first use only (the first request is slow, later ones are fast)."""
    global _model
    if _model is None:
        from faster_whisper import WhisperModel
        # CPU + int8 keeps a graphics card free for other models and needs no CUDA setup.
        _model = WhisperModel(MODEL_SIZE, device="cpu", compute_type="int8")
    return _model


@app.route("/")
def index():
    return send_from_directory(BASE, "index.html")


@app.route("/api/transcribe", methods=["POST"])
def transcribe():
    audio = request.files.get("audio")
    if not audio:
        return jsonify(error="audio file is required"), 400
    language = request.args.get("language", "").strip()[:2].lower() or None   # None = detect

    fd, path = tempfile.mkstemp(suffix=".webm")
    try:
        with os.fdopen(fd, "wb") as f:      # close the file before Whisper reads it (needed on Windows)
            audio.save(f)
        segments, info = get_model().transcribe(path, language=language, vad_filter=True)
        text = "".join(seg.text for seg in segments).strip()
        return jsonify(text=text, language=info.language)
    except Exception as e:                   # a broken clip must not crash the server
        return jsonify(error=str(e)), 500
    finally:
        if os.path.exists(path):
            os.remove(path)


def check_audio_stack():
    """Decode 0.1 s of silence at start-up, so a broken faster-whisper / PyAV pair is reported right away
    with a clear message, not on the first user's request."""
    import io
    import struct
    import wave
    from faster_whisper.audio import decode_audio

    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(struct.pack("<h", 0) * 1600)
    buf.seek(0)
    try:
        decode_audio(buf)
    except TypeError as e:
        raise SystemExit(
            f"Audio decoding is broken ({e}).\n"
            "This is the faster-whisper / PyAV mismatch: install the pinned versions with\n"
            "    pip install -r requirements.txt"
        )


if __name__ == "__main__":
    check_audio_stack()
    app.run(host="127.0.0.1", port=5000, debug=False)
