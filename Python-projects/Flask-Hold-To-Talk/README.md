# Flask Hold-To-Talk (speech to text with faster-whisper)

A small web page with a **Hold to talk** button. The browser records the microphone while you hold the button, uploads the clip to a Flask server, and `faster-whisper` turns it into text on the CPU. No browser speech API and no external speech service is involved.

This is the approach used for the voice input in IboChat when the browser's built-in speech recognition kept failing. Blog post: [Flask Speech to Text With faster-whisper (Hold to Talk)](https://blog.emreguzel.ca/2026/12/01/flask-speech-to-text-with-faster-whisper-hold-to-talk/).

## Run it

```
pip install -r requirements.txt
python app.py
```

Open http://localhost:5000, hold the button, speak, and release. The first request loads the model, so it is slower than the later ones. The default model is `small`; set `WHISPER_MODEL=tiny` for a much smaller download.

The microphone only works on `https://` pages or on `localhost`.

## Files

| File | What it does |
|---|---|
| `app.py` | Flask server: the page, `POST /api/transcribe`, and a start-up check of the audio stack |
| `index.html` | The hold-to-talk page (MediaRecorder, upload, result) |
| `requirements.txt` | Pinned versions. **`av<19` is required**, see below |
| `test_app.py` | Fast tests, including one that fails when the audio libraries do not fit together |
| `tests/test_browser.py` | Browser tests with a fake microphone (optional, needs Playwright) |
| `tests/hello.wav` | A 2.6 second spoken clip used by the tests |

## Known problem: `open() got an unexpected keyword argument 'metadata_errors'`

`faster-whisper` 1.2.1 reads audio with PyAV and calls `av.open(..., metadata_errors=...)`. PyAV 19 removed that argument, so with the newest `av` every request fails.

| PyAV (`av`) | Result |
|---|---|
| 19.0.0, 19.0.1, 19.0.2 | fails with the `TypeError` above |
| 18.0.0, 18.1.1, 17.0.0, 16.1.0, 15.1.0 | works |

`requirements.txt` pins `av>=14,<19`. `python app.py` also decodes a short silent clip at start-up and stops with a clear message if the libraries do not fit together. Remove the pin only after the tests pass with a newer `av`.

## Tests

```
pip install pytest
pytest
```

For the browser tests also run `pip install playwright` and `playwright install chromium`. They use Chromium's fake microphone to play `tests/hello.wav`.

The first run downloads the `tiny` model (about 75 MB). Tested with Python 3.12 on Windows; the test environment used faster-whisper 1.2.1, Flask 3.1.3 and PyAV 18.1.1.
