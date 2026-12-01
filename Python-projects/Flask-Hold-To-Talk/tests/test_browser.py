"""Browser test: a real Chromium with a FAKE microphone that plays tests/hello.wav.

Needs:  pip install pytest playwright   and   playwright install chromium
It is skipped automatically when Playwright is not installed.

It protects the hold-to-talk page against two bugs:
  * releasing the button before the microphone has opened used to leave the page "recording" forever
  * the whole chain (record, upload, Whisper, text on the page) must keep working
"""
import os
import sys
import threading
from pathlib import Path

import pytest

pytest.importorskip("playwright")
from playwright.sync_api import sync_playwright   # noqa: E402
from werkzeug.serving import make_server           # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("WHISPER_MODEL", "tiny")
import app as server                               # noqa: E402

WAV = ROOT / "tests" / "hello.wav"


@pytest.fixture(scope="module")
def base_url():
    srv = make_server("127.0.0.1", 5055, server.app)
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    yield "http://127.0.0.1:5055/"
    srv.shutdown()


@pytest.fixture()
def page(base_url):
    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream",
                                          f"--use-file-for-fake-audio-capture={WAV}"])
        ctx = browser.new_context(permissions=["microphone"])
        pg = ctx.new_page()
        pg.goto(base_url)
        yield pg
        browser.close()


def is_recording(pg):
    return "recording" in (pg.get_attribute("#talk", "class") or "")


def test_quick_tap_does_not_get_stuck_recording(page):
    page.hover("#talk")
    page.mouse.down()
    page.wait_for_timeout(150)
    page.mouse.up()
    page.wait_for_timeout(1000)
    assert not is_recording(page)                    # the button must not be stuck red
    assert "Recording" not in page.inner_text("#status")   # "Ready" or "Too short, try again" are both fine


def test_hold_to_talk_shows_the_transcript(page):
    page.hover("#talk")
    page.mouse.down()
    page.wait_for_timeout(400)
    assert is_recording(page)                       # the button turns red while held
    page.wait_for_timeout(3000)
    page.mouse.up()
    page.wait_for_function("document.getElementById('status').textContent.startsWith('Ready')", timeout=120000)
    assert "test" in page.inner_text("#out").lower()
