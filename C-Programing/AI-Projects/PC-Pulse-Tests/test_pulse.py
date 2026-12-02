"""Tests for PC Pulse (https://github.com/PrimeEmre/System-Monitor-Dashboard--blog).

Where the project is found, in this order:  the PULSE_DIR environment variable, or a folder called
System-Monitor-Dashboard--blog next to this tests folder.  Clone it first if you do not have it:

    git clone https://github.com/PrimeEmre/System-Monitor-Dashboard--blog.git

Run:   pip install -r requirements-dev.txt     then     pytest

Each test is one problem the project has to solve. The tests build the C engine into a private temporary
copy of the project, so nothing in your project folder changes (and your .env is never copied).
"""
import importlib.util
import os
import shutil
import subprocess
import sys
import time
from collections import namedtuple
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
PULSE = Path(os.environ.get("PULSE_DIR", HERE.parent / "System-Monitor-Dashboard--blog"))
GCC = shutil.which("gcc")

pytestmark = [
    pytest.mark.skipif(not (PULSE / "sever.py").exists(), reason="clone System-Monitor-Dashboard--blog (or set PULSE_DIR)"),
    pytest.mark.skipif(GCC is None, reason="gcc is needed to build the engine"),
]


@pytest.fixture(scope="session")
def project(tmp_path_factory):
    """A private copy of the project (without .env or the committed binary) with a freshly built engine."""
    dst = tmp_path_factory.mktemp("pulse") / "pulse"
    shutil.copytree(PULSE, dst, ignore=shutil.ignore_patterns(".env", ".git", "__pycache__", "*.exe", "reports"))
    exe = dst / "engine" / ("pulsebrain.exe" if os.name == "nt" else "pulsebrain")
    subprocess.run([GCC, "-O2", "-Wall", "-Wextra", "-o", str(exe), str(dst / "engine" / "engine.c")], check=True)
    sys.path.insert(0, str(dst))
    return dst


@pytest.fixture()
def server(project):
    """The Flask module, loaded fresh. It must be in sys.modules before it runs, or Flask looks in the wrong folder."""
    name = f"sever_{time.time_ns()}"
    spec = importlib.util.spec_from_file_location(name, project / "sever.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def engine(project, *args):
    exe = project / "engine" / ("pulsebrain.exe" if os.name == "nt" else "pulsebrain")
    return subprocess.run([str(exe), *args], capture_output=True, text=True).stdout.strip()


# ------------------------------------------------------------ problem 1: disk space on every drive

Part = namedtuple("Part", "device mountpoint opts")
Usage = namedtuple("Usage", "total used free")
GB = 1024 ** 3


def test_disk_adds_every_readable_drive_and_skips_the_rest(server, monkeypatch):
    parts = [Part("C:\\", "C:\\", "rw,fixed"), Part("D:\\", "D:\\", "rw,fixed"), Part("E:\\", "E:\\", "ro,cdrom"),
             Part("C:\\", "C:\\", "rw,fixed"), Part("F:\\", "F:\\", "rw,removable")]
    sizes = {"C:\\": Usage(500 * GB, 300 * GB, 200 * GB), "D:\\": Usage(250 * GB, 50 * GB, 200 * GB)}

    def usage(mountpoint):
        if mountpoint == "F:\\":
            raise PermissionError("empty card reader")
        return sizes[mountpoint]

    monkeypatch.setattr(server.psutil, "disk_partitions", lambda all=False: parts)
    monkeypatch.setattr(server.psutil, "disk_usage", usage)
    used, total = server.total_disk()
    assert (used, total) == (350 * GB, 750 * GB)      # C: and D: once each; the CD drive, the duplicate and F: are ignored


def test_disk_falls_back_to_the_project_drive_when_nothing_is_readable(server, monkeypatch):
    monkeypatch.setattr(server.psutil, "disk_partitions", lambda all=False: [])
    used, total = server.total_disk()
    assert total > 0 and 0 <= used <= total          # no division by zero later when the percentage is computed


# ------------------------------------------------------------ problem 2: the CPU counter starts at zero

def test_the_first_cpu_reading_is_zero_so_the_counter_must_be_primed():
    code = "import psutil, time; a = psutil.cpu_percent(None); time.sleep(0.5); b = psutil.cpu_percent(None); print(a, b)"
    first, second = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True).stdout.split()
    assert float(first) == 0.0                       # a fresh process always reads 0.0 the first time
    assert float(second) > 0.0                       # the value only means something after a pause


# ------------------------------------------------------------ problem 3: the Fix button must really free RAM

@pytest.mark.skipif(os.name != "nt", reason="EmptyWorkingSet exists only on Windows")
def test_trimming_the_working_set_frees_memory(server, monkeypatch):
    import psutil
    child = subprocess.Popen([sys.executable, "-c",
                              "import time\nb = bytearray(300 * 1024 * 1024)\n"
                              "for i in range(0, len(b), 4096): b[i] = 1\n"
                              "print('ready', flush=True)\ntime.sleep(60)"],
                             stdout=subprocess.PIPE, text=True)
    try:
        assert child.stdout.readline().strip() == "ready"
        proc = psutil.Process(child.pid)
        before = proc.memory_info().rss
        only_the_child = type("P", (), {"info": {"pid": child.pid}})()           # so no other process of yours is touched
        monkeypatch.setattr(server.psutil, "process_iter", lambda attrs=None: iter([only_the_child]))
        assert server._trim_working_sets() == 1
        time.sleep(0.5)
        assert proc.memory_info().rss < before * 0.5     # most of the 300 MB was paged out
    finally:
        child.kill()


# ------------------------------------------------------------ problem 4: the C engine can be missing

def test_the_dashboard_still_works_when_the_engine_is_missing(server, monkeypatch, tmp_path):
    monkeypatch.setattr(server, "ENGINE", str(tmp_path / "does-not-exist.exe"))
    monkeypatch.setattr(server, "build_brain", lambda: False)
    reply = server.app.test_client().get("/api/stats")
    assert reply.status_code == 200
    assert '"health": "unknown"' in reply.get_json()["verdict"]


def test_the_engine_turns_numbers_into_a_health_level(project):
    levels = {"10 10 10": "low", "45 10 10": "moderate", "10 75 10": "high", "10 10 95": "critical"}
    for numbers, expected in levels.items():
        assert f'"health":"{expected}"' in engine(project, "VERDICT", *numbers.split(), "100"), numbers


# ------------------------------------------------------------ problem 5: AI reports cost money

@pytest.fixture()
def crew(project):
    from ai_crew import crew_report
    crew_report._cache.update(time=0.0, result=None)
    return crew_report


def test_a_crew_report_is_reused_for_ten_minutes(crew, monkeypatch):
    calls = []
    monkeypatch.setattr(crew, "_generate_report", lambda stats: calls.append(1) or ("# report", "crewai"))
    crew.generate_report({})
    crew.generate_report({})
    assert len(calls) == 1                           # the second request was served from the cache: no billed run
    now = time.time()
    monkeypatch.setattr(crew.time, "time", lambda: now + crew.CACHE_SECONDS + 1)
    crew.generate_report({})
    assert len(calls) == 2                           # after ten minutes the cache has expired


def test_a_fallback_report_is_never_cached(crew, monkeypatch):
    calls = []
    monkeypatch.setattr(crew, "_generate_report", lambda stats: calls.append(1) or ("# local", "fallback"))
    crew.generate_report({})
    crew.generate_report({})
    assert len(calls) == 2                           # a failed crew call must be retried next time


def test_the_crew_answer_may_come_in_several_shapes(crew):
    fenced = "```markdown\n# PC Pulse\nAll fine.\n```"
    assert crew._strip_fences(fenced) == "# PC Pulse\nAll fine."
    assert crew._extract_result({"result": fenced}) == "# PC Pulse\nAll fine."
    assert crew._extract_result({"output": "plain"}) == "plain"
    assert crew._extract_result({"result": {"report": "inside a dict"}}) == "inside a dict"
    assert crew._extract_result({"result": ""}) is None
