"""Tests for the three layers of ChessBrain Lite: C engine, Flask server and browser page.

Run from the project folder:   pip install -r requirements-dev.txt   then   pytest

Every test builds the engine into a private temporary copy of the project, so nothing in your folder changes.
Each test is a bug that really happened (or a close relative of it) and returns a 404 or a 500 when it breaks:

  * the engine path is wrong or relative           -> /api/human answers 500
  * the static folder is called "statics"          -> the CSS and JavaScript answer 404
  * a capture on the board does not work           -> the page needs a real browser to find out
"""
import importlib.util
import os
import shutil
import subprocess
import sys
import threading
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
GCC = shutil.which("gcc")
pytestmark = pytest.mark.skipif(GCC is None, reason="gcc is needed to build the engine")


def load_server(folder, name):
    """Import the server.py that lives in <folder> under a unique module name."""
    spec = importlib.util.spec_from_file_location(name, folder / "server.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module      # Flask finds the static folder through sys.modules; without this it uses the current folder
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="session")
def project(tmp_path_factory):
    """A private copy of the project with a freshly built engine."""
    dst = tmp_path_factory.mktemp("chess") / "Chess-Game"
    shutil.copytree(ROOT, dst, ignore=shutil.ignore_patterns("tests", "__pycache__", ".pytest_cache", "*.exe"))
    exe = dst / "engine" / ("engine.exe" if os.name == "nt" else "engine")
    subprocess.run([GCC, "-O2", "-o", str(exe), str(dst / "engine" / "engine.c")], check=True)
    return dst


@pytest.fixture()
def server(project):
    return load_server(project, "chess_server_good")


def post_move(server, move="e2e4"):
    return server.app.test_client().post("/api/human", json={"board": server.START, "move": move})


# ---------------------------------------------------------------- the layers work together

def test_a_correct_layout_serves_the_page_the_assets_and_the_engine(server):
    client = server.app.test_client()
    assert client.get("/").status_code == 200
    assert client.get("/static/style.css").status_code == 200
    assert client.get("/static/script.js").status_code == 200
    reply = post_move(server).get_json()
    assert reply["ok"] is True and reply["status"] == "playing"


def test_the_engine_rejects_an_illegal_move_with_a_clean_answer(server):
    reply = post_move(server, "e2e5").get_json()
    assert reply == {"ok": False, "message": "Illegal move"}


# ---------------------------------------------------------------- bug 1: the engine path

def test_a_wrong_engine_path_is_a_500(server, project):
    server.ENGINE = str(project / ("engine.exe" if os.name == "nt" else "engine"))   # the root, not engine/
    server.app.config["PROPAGATE_EXCEPTIONS"] = False
    assert post_move(server).status_code == 500


def test_a_relative_engine_path_breaks_when_the_server_starts_elsewhere(server, project, monkeypatch, tmp_path):
    exe = os.path.join("engine", "engine.exe" if os.name == "nt" else "engine")
    monkeypatch.chdir(project)
    server.ENGINE = exe                                    # relative: only correct from the project folder
    assert post_move(server).status_code == 200
    monkeypatch.chdir(tmp_path)                            # same server, started from another folder
    server.app.config["PROPAGATE_EXCEPTIONS"] = False
    assert post_move(server).status_code == 500


@pytest.mark.skipif(os.name != "nt", reason="Windows only")
def test_on_windows_a_relative_path_with_a_forward_slash_is_not_found_even_from_the_right_folder(server, project, monkeypatch):
    monkeypatch.chdir(project)
    server.ENGINE = "engine/engine.exe"                    # the same file, written with a forward slash
    server.app.config["PROPAGATE_EXCEPTIONS"] = False
    assert post_move(server).status_code == 500


def test_the_shipped_engine_path_is_absolute_and_exists(server):
    assert os.path.isabs(server.ENGINE) and os.path.exists(server.ENGINE)


# ---------------------------------------------------------------- bug 2: the static folder name

def test_a_static_folder_called_statics_makes_the_page_unstyled_and_dead(project, tmp_path):
    broken = tmp_path / "Chess-Game"
    shutil.copytree(project, broken)
    (broken / "static").rename(broken / "statics")
    client = load_server(broken, "chess_server_statics").app.test_client()
    assert client.get("/").status_code == 200              # the page itself still loads...
    assert client.get("/static/style.css").status_code == 404    # ...but the CSS
    assert client.get("/static/script.js").status_code == 404    # ...and the JavaScript are gone


def test_every_asset_the_page_links_to_is_served(server):
    import re
    html = (Path(server.BASE) / "templates" / "index.html").read_text(encoding="utf-8")
    links = re.findall(r'(?:href|src)="(static/[^"]+)"', html)
    assert links, "the page should link to its CSS and JavaScript"
    client = server.app.test_client()
    for link in links:
        assert client.get("/" + link).status_code == 200, link


# ---------------------------------------------------------------- bug 3: captures in the real page

def test_a_capture_works_in_the_browser(server):
    """White plays e4, a scripted Black answers d5, and then White captures exd5 by clicking two squares."""
    pytest.importorskip("playwright")
    from playwright.sync_api import sync_playwright
    from werkzeug.serving import make_server

    after_e4 = server.apply_move(server.START, "e2e4")
    after_d5 = server.apply_move(after_e4, "d7d5")

    srv = make_server("127.0.0.1", 5066, server.app)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_page()
            # the AI's reply is scripted so the test knows exactly where Black's pawn is; everything else is real
            page.route("**/api/ai", lambda r: r.fulfill(
                status=200, content_type="application/json",
                body='{"ok": true, "board": "%s", "status": "playing", "move": "d7d5", "message": "AI played d7d5"}' % after_d5))
            page.goto("http://127.0.0.1:5066/")
            square = lambda idx: page.locator(f"#board > div:nth-child({idx + 1})")
            square(52).click()                              # e2
            square(36).click()                              # e4
            page.wait_for_function("board[27] === 'p' && !locked", timeout=30000)   # Black's d5 pawn is on the board
            square(36).click()                              # select the e4 pawn
            square(27).click()                              # click d5: capture
            page.wait_for_function("board[27] === 'P'", timeout=30000)
            assert page.evaluate("board[36]") == "."        # the e4 square is empty again
            browser.close()
    finally:
        srv.shutdown()
