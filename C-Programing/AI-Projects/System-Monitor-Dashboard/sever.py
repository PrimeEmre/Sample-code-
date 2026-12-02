"""
PC Pulse - the Python messenger
--------------------------------
Reads REAL hardware stats with psutil, asks the C brain (pulsebrain)
for the verdict, and serves the web dashboard.

Run it:   python server.py
Open it:  http://127.0.0.1:5000
"""

import ctypes
import json
import os
import shutil
import subprocess
import time

from dotenv import load_dotenv
from flask import Flask, jsonify, render_template
import psutil

BASE = os.path.dirname(os.path.abspath(__file__))

# API_URL and TOKEN come from .env only - never hardcoded here.
load_dotenv(os.path.join(BASE, ".env"))

# The C brain lives in engine/ and is built next to its source.
ENGINE_DIR = os.path.join(BASE, "engine")
ENGINE = os.path.join(
    ENGINE_DIR, "pulsebrain.exe" if os.name == "nt" else "pulsebrain"
)

app = Flask(__name__)

START_TIME = psutil.boot_time()  # when the computer was switched on

def total_disk():
    """Add up every local drive (C:, D:, E:, ...) into one used/total pair."""
    used = total = 0
    seen = set()
    for part in psutil.disk_partitions(all=False):
        if "cdrom" in part.opts or part.device in seen:
            continue
        seen.add(part.device)
        try:
            usage = psutil.disk_usage(part.mountpoint)
        except (OSError, PermissionError):
            continue  # empty card reader, locked drive, ...
        used += usage.used
        total += usage.total
    if total == 0:  # nothing readable -> fall back to the project drive
        usage = shutil.disk_usage(BASE)
        used, total = usage.used, usage.total
    return used, total


def build_brain():
    """Compile engine/engine.c into the pulsebrain binary if it is missing."""
    source = os.path.join(ENGINE_DIR, "engine.c")
    if os.path.exists(ENGINE) or not os.path.exists(source):
        return os.path.exists(ENGINE)

    compiler = shutil.which("gcc") or shutil.which("cc")
    if not compiler:
        return False

    result = subprocess.run(
        [compiler, source, "-O2", "-o", ENGINE],
        capture_output=True, text=True
    )
    return result.returncode == 0 and os.path.exists(ENGINE)


def run_brain(*args):
    """Call the C program and give back its JSON text, or None on failure."""
    if not os.path.exists(ENGINE) and not build_brain():
        return None

    try:
        out = subprocess.run(
            [ENGINE, *args],
            capture_output=True, text=True, timeout=5
        )
    except (OSError, subprocess.SubprocessError):
        return None

    return out.stdout.strip() or None


@app.route("/")
def home():
    # Flask looks inside templates/ automatically
    return render_template("index.html")


# ---- Fix button -----------------------------------------------------
# Frees unused RAM by trimming every process working set, then lowers the
# priority of the busiest apps so the CPU has room to breathe. Nothing is
# killed and nothing is deleted - both steps are reversible.

PROTECTED_PIDS = {0, 4}          # Idle / System on Windows
CPU_HOG_LIMIT = 3
CPU_HOG_THRESHOLD = 25.0


def _trim_working_sets():
    """Ask Windows to page out unused memory from every process we can open."""
    if os.name != "nt":
        return 0

    from ctypes import wintypes

    psapi = ctypes.WinDLL("psapi", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    psapi.EmptyWorkingSet.argtypes = [wintypes.HANDLE]
    psapi.EmptyWorkingSet.restype = wintypes.BOOL

    access = 0x0100 | 0x0400      # PROCESS_SET_QUOTA | PROCESS_QUERY_INFORMATION
    trimmed = 0

    for proc in psutil.process_iter(["pid"]):
        pid = proc.info["pid"]
        if pid in PROTECTED_PIDS:
            continue
        handle = kernel32.OpenProcess(access, False, pid)
        if not handle:
            continue              # protected process - skip it
        try:
            if psapi.EmptyWorkingSet(handle):
                trimmed += 1
        finally:
            kernel32.CloseHandle(handle)

    return trimmed


def _ease_cpu_hogs():
    """Lower the priority of the busiest apps (never kills them)."""
    priority = (
        psutil.BELOW_NORMAL_PRIORITY_CLASS if os.name == "nt" else 10
    )

    watched = []
    for proc in psutil.process_iter(["pid", "name"]):
        try:
            proc.cpu_percent(None)        # prime the counter
            watched.append(proc)
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue

    time.sleep(0.5)                       # let the counters move

    ranked = []
    for proc in watched:
        try:
            ranked.append((proc.cpu_percent(None), proc.info["pid"], proc.info["name"]))
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    ranked.sort(reverse=True)

    eased = []
    for pct, pid, name in ranked[:CPU_HOG_LIMIT]:
        if pct < CPU_HOG_THRESHOLD or pid in PROTECTED_PIDS or pid == os.getpid():
            continue
        try:
            psutil.Process(pid).nice(priority)
            eased.append({"pid": pid, "name": name, "cpu": round(pct, 1)})
        except (psutil.NoSuchProcess, psutil.AccessDenied, OSError):
            continue

    return eased


@app.route("/api/fix", methods=["POST"])
def fix():
    before = psutil.virtual_memory()

    trimmed = _trim_working_sets()
    time.sleep(0.4)                       # let Windows settle

    after = psutil.virtual_memory()
    freed_mb = max(0.0, (after.available - before.available) / (1024 ** 2))

    eased = _ease_cpu_hogs()

    return jsonify(
        ok=True,
        trimmed=trimmed,
        freed_mb=round(freed_mb, 1),
        mem_percent=after.percent,
        eased=eased,
        time=time.strftime("%H:%M:%S"),
    )


# ---- AI crew report -------------------------------------------------
# The CrewAI workflow (built in your agent editor) writes its final
# report to reports/latest_report.md. The dashboard reads it here.
# If the crew hasn't produced one yet, we fall back to the built-in
# analyst in ai_crew/crew_report.py so the panel always shows something.

REPORT_FILE = os.path.join(BASE, "reports", "latest_report.md")
_report_cache = {"mtime": 0, "text": ""}


@app.route("/api/report")
def report():
    text = None
    if os.path.exists(REPORT_FILE):
        mtime = os.path.getmtime(REPORT_FILE)
        if mtime != _report_cache["mtime"]:
            with open(REPORT_FILE, "r", encoding="utf-8", errors="replace") as f:
                _report_cache["mtime"] = mtime
                _report_cache["text"] = f.read()
        text = _report_cache["text"]

    source = "crew"
    if not text:
        # No crew report yet -> ask the AI crew (API from .env) for a live one
        stats = _quick_stats()
        try:
            from ai_crew import crew_report
            text, source = crew_report.generate_report(stats)
        except Exception as e:
            text = "# PC Pulse Health Report\n\nCould not build a report: " + str(e)
            source = "error"

    return jsonify(source=source, updated=time.strftime("%H:%M:%S"), report=text)


def _quick_stats():
    """Lightweight stats for the fallback analyst (no C brain call)."""
    mem = psutil.virtual_memory()
    disk_used, disk_total = total_disk()
    return {
        "cpu": psutil.cpu_percent(interval=0.1),
        "cpu_count": psutil.cpu_count(),
        "mem_percent": mem.percent,
        "mem_used": round((mem.total - mem.available) / (1024 ** 3), 1),
        "mem_total": round(mem.total / (1024 ** 3), 1),
        "disk_percent": round(disk_used / disk_total * 100, 1),
        "disk_used": round(disk_used / (1024 ** 3), 1),
        "disk_total": round(disk_total / (1024 ** 3), 1),
        "net_sent": round(psutil.net_io_counters().bytes_sent / (1024 ** 2), 1),
        "net_recv": round(psutil.net_io_counters().bytes_recv / (1024 ** 2), 1),
        "verdict_uptime": time.strftime("%Hh%Mm", time.gmtime(time.time() - START_TIME)),
        "uptime": time.strftime("%Hh%Mm", time.gmtime(time.time() - START_TIME)),
    }


@app.route("/api/stats")
def stats():
    # ---- 1. Collect the raw numbers ----
    cpu_pct = psutil.cpu_percent(interval=0.5)          # CPU %
    mem = psutil.virtual_memory()                       # RAM
    mem_pct = mem.percent
    mem_used_gb = (mem.total - mem.available) / (1024 ** 3)
    mem_total_gb = mem.total / (1024 ** 3)

    disk_used, disk_total = total_disk()                # Disk (all drives)
    disk_pct = disk_used / disk_total * 100
    disk_used_gb = disk_used / (1024 ** 3)
    disk_total_gb = disk_total / (1024 ** 3)

    net = psutil.net_io_counters()                      # Network
    net_sent_mb = net.bytes_sent / (1024 ** 2)
    net_recv_mb = net.bytes_recv / (1024 ** 2)

    uptime_secs = int(time.time() - START_TIME)         # Uptime
    cpu_count = psutil.cpu_count()

    battery = None
    if hasattr(psutil, "sensors_battery"):
        bat = psutil.sensors_battery()
        if bat is not None:
            battery = {"percent": bat.percent,
                       "plugged": bool(bat.power_plugged)}

    # ---- 2. Ask the C brain for the smart text ----
    verdict = run_brain(
        "VERDICT",
        f"{cpu_pct:.1f}", f"{mem_pct:.1f}", f"{disk_pct:.1f}", str(uptime_secs)
    )
    if verdict is None:
        # Engine missing or failed -> keep the dashboard usable
        verdict = json.dumps({
            "health": "unknown",
            "uptime": time.strftime("%Hh%Mm", time.gmtime(uptime_secs)),
            "advice": ["The C engine could not be run - check engine/pulsebrain."],
        })

    # ---- 3. Send everything to the browser as JSON ----
    return jsonify(
        cpu=cpu_pct,
        cpu_count=cpu_count,
        mem_percent=mem_pct,
        mem_used=round(mem_used_gb, 1),
        mem_total=round(mem_total_gb, 1),
        disk_percent=round(disk_pct, 1),
        disk_used=round(disk_used_gb, 1),
        disk_total=round(disk_total_gb, 1),
        net_sent=round(net_sent_mb, 1),
        net_recv=round(net_recv_mb, 1),
        battery=battery,
        verdict=verdict,          # JSON string from the C brain
        time=time.strftime("%H:%M:%S"),
    )


if __name__ == "__main__":
    print("=" * 50)
    print("  PC Pulse is starting...")
    print("  Open your browser at:  http://127.0.0.1:5000")
    print("=" * 50)
    app.run(debug=True, port=5000)