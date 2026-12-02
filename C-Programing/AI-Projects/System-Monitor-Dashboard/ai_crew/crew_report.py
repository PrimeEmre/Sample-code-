"""
PC Pulse - the AI crew analyst
------------------------------
Asks the CrewAI deployment configured in .env for a health report.

The endpoint and token are read from the environment only:

    API_URL=https://your-org.crewai.com
    TOKEN=<your-token>

If either is missing, or the call fails, we fall back to a local
rule-based analyst so the dashboard panel always shows something.
"""

import os
import time

import requests

TIMEOUT = 30
POLL_INTERVAL = 3
POLL_DEADLINE = 45
DONE_STATES = ("SUCCESS", "FAILED", "ERROR")


def _env(*names):
    """First non-empty environment variable among names."""
    for name in names:
        value = os.environ.get(name, "").strip()
        if value:
            return value
    return ""


def _endpoint(base, path):
    """Join the base URL with a path, without doubling slashes."""
    return base.rstrip("/") + "/" + path.lstrip("/")


def _strip_fences(text):
    """Remove a wrapping ```markdown ... ``` block if the crew added one."""
    body = text.strip()
    if not body.startswith("```"):
        return body
    lines = body.splitlines()
    if lines and lines[0].startswith("```"):
        lines = lines[1:]
    if lines and lines[-1].strip() == "```":
        lines = lines[:-1]
    return "\n".join(lines).strip()


def _extract_result(payload):
    """Pull the report text out of a CrewAI status response."""
    if not isinstance(payload, dict):
        return None

    result = payload.get("result", payload.get("output"))
    if isinstance(result, str) and result.strip():
        return _strip_fences(result)
    if isinstance(result, dict):
        for key in ("report", "raw", "output", "result", "text"):
            value = result.get(key)
            if isinstance(value, str) and value.strip():
                return _strip_fences(value)
    return None


def _stringify(stats):
    """CrewAI inputs are strings, so flatten the stats dict."""
    return {key: str(value) for key, value in stats.items()}


def _wait_for_report(base, headers, kickoff_id):
    """Poll /status/<id> until the crew finishes, then return its report."""
    deadline = time.time() + POLL_DEADLINE
    while time.time() < deadline:
        response = requests.get(
            _endpoint(base, "status/" + kickoff_id),
            headers=headers,
            timeout=TIMEOUT,
        )
        response.raise_for_status()
        payload = response.json()

        state = str(payload.get("state") or payload.get("status") or "").upper()
        if state in DONE_STATES:
            if state != "SUCCESS":
                return None
            return _extract_result(payload)

        time.sleep(POLL_INTERVAL)
    return None


SYSTEM_PROMPT = (
    "You are PC Pulse, a concise PC health analyst. You get ONE run per report, "
    "so do the whole job in a single pass: no extra tools, no delegation, no "
    "follow-up questions, no retries. Using only the stats provided, write a "
    "short markdown report: a one-line summary, a '## Findings' list (max 4 "
    "bullets, flag anything over 70%), and a '## Next step' (one action). "
    "Keep it under 120 words. Do not wrap the output in code fences."
)

# Crew executions are billed, so reuse a report for this long (10 min = half
# the old 5 min cadence) instead of kicking off a new run every request.
CACHE_SECONDS = 600
_cache = {"time": 0.0, "result": None}


def generate_report(stats):
    """Return (report_text, source). Crew results are cached to save executions."""
    cached = _cache["result"]
    if cached and time.time() - _cache["time"] < CACHE_SECONDS:
        return cached

    result = _generate_report(stats)
    if result[1] == "crewai":
        _cache["time"] = time.time()
        _cache["result"] = result
    return result


def _generate_report(stats):
    api_url = _env("API_URL", "api_url")
    token = _env("TOKEN", "token")

    if not api_url or not token:
        return _builtin_report(stats), "fallback"

    headers = {
        "Authorization": "Bearer " + token,
        "Content-Type": "application/json",
    }

    try:
        response = requests.post(
            _endpoint(api_url, "kickoff"),
            json={"inputs": dict(_stringify(stats), system_prompt=SYSTEM_PROMPT)},
            headers=headers,
            timeout=TIMEOUT,
        )
        response.raise_for_status()
        kickoff_id = response.json().get("kickoff_id")

        if kickoff_id:
            text = _wait_for_report(api_url, headers, kickoff_id)
            if text:
                return text, "crewai"
    except Exception:
        pass

    return _builtin_report(stats), "fallback"


def _builtin_report(stats):
    """Local analyst: no network, no API key needed."""
    cpu = float(stats.get("cpu", 0))
    mem = float(stats.get("mem_percent", 0))
    disk = float(stats.get("disk_percent", 0))

    lines = ["# PC Pulse Health Report", ""]
    lines.append(
        "CPU at {:.0f}%, memory at {:.0f}%, disk at {:.0f}%.".format(cpu, mem, disk)
    )
    lines.append("")

    findings = []
    if cpu >= 90:
        findings.append("**CPU is critical** - close heavy programs now.")
    elif cpu >= 70:
        findings.append("**CPU is high** - check what is running in the background.")
    if mem >= 90:
        findings.append("**Memory is critical** - close browser tabs and apps.")
    elif mem >= 70:
        findings.append("**Memory is high** - consider restarting some apps.")
    if disk >= 90:
        findings.append("**Disk is critical** - free up space immediately.")
    elif disk >= 70:
        findings.append("**Disk is filling up** - clean old files soon.")

    if findings:
        lines.append("## Findings")
        lines.append("")
        for item in findings:
            lines.append("- " + item)
    else:
        lines.append("## Findings")
        lines.append("")
        lines.append("- All three resources are in a healthy range.")

    lines.append("")
    lines.append("## Next step")
    lines.append("")
    lines.append(
        "Set API_URL and TOKEN in .env to get this report from your CrewAI crew "
        "instead of the built-in analyst."
    )
    return "\n".join(lines)
