<div align="center">

# PC Pulse

### Real-Time System Monitor Dashboard

**Your computer's live vitals in the browser — a C engine, a Python/Flask bridge, a CrewAI analyst, and a zero-dependency web UI.**

[![C](https://img.shields.io/badge/C-00599C?style=for-the-badge&logo=c&logoColor=white)](#architecture)
[![Python](https://img.shields.io/badge/Python-3.8+-3776AB?style=for-the-badge&logo=python&logoColor=white)](#prerequisites)
[![Flask](https://img.shields.io/badge/Flask-000000?style=for-the-badge&logo=flask&logoColor=white)](#api-reference)
[![JavaScript](https://img.shields.io/badge/JavaScript-F7DF1E?style=for-the-badge&logo=javascript&logoColor=black)](#features)

[Overview](#overview) •
[Features](#features) •
[Architecture](#architecture) •
[Project Structure](#project-structure) •
[Getting Started](#getting-started) •
[API Reference](#api-reference) •
[AI Crew](#the-ai-crew) •
[Troubleshooting](#troubleshooting)

</div>

---

## Overview

**PC Pulse** is a lightweight, real-time system monitoring dashboard that turns live hardware telemetry into an interactive web interface. Every second, Python gathers CPU, RAM, disk, network, and battery metrics, passes them to a compiled C binary for low-overhead health evaluation, and streams the results to the browser — while an AI crew generates an executive health report on the same page.

The design principle is simple: **each language handles the job it does best.**

| Layer | Technology | Responsibility |
| :--- | :--- | :--- |
| **Brain** | C (`engine/engine.c`) | Formats uptime, computes the health verdict, and generates actionable advice |
| **Messenger** | Python, Flask, `psutil` | Collects live telemetry, invokes the C engine, serves JSON endpoints |
| **Interface** | HTML5, CSS3, Vanilla JS | Renders the dark dashboard, live cards, `<canvas>` chart, and animations |
| **Analyst** | CrewAI (`ai_crew/`) | Calls your CrewAI deployment for a written health report |

---

## Features

* **Live telemetry cards** — CPU, RAM, Disk, and Network refresh every second with threshold indicators (amber at `70%`, red at `90%`).
* **Zero-library CPU history chart** — a rolling 2-minute line graph drawn natively on HTML5 `<canvas>`.
* **C-powered health engine** — a compiled binary turns resource pressure into `low`, `moderate`, `high`, or `critical` with targeted advice.
* **One-click Fix button** — frees unused RAM by trimming process working sets and lowers the priority of the busiest apps. Nothing is killed or deleted.
* **AI health reports** — a CrewAI workflow writes a structured Markdown report into the dashboard panel.
* **Graceful fallback** — with no API credentials, a built-in rule-based analyst generates the report, so the dashboard always works out of the box.
* **All-drive disk accounting** — disk usage is aggregated across every readable local drive, not just `C:`.
* **Uptime and battery tracking** — human-readable uptime formatted in C, plus live battery state on laptops.
* **Accessibility** — staggered entrance animations, numeric update transitions, and full `prefers-reduced-motion` support.

---

## Architecture

```mermaid
flowchart LR
    A["psutil<br/>Hardware Telemetry"] -->|live stats| B["sever.py<br/>Flask API"]
    B -->|JSON| C["Browser<br/>HTML / CSS / JS"]
    B -->|subprocess| D["pulsebrain<br/>C Engine"]
    D -->|verdict + advice| B
    B -->|metrics snapshot| E["CrewAI Deployment<br/>/kickoff"]
    E -->|poll /status| B
    B -->|report markdown| C
```

**Request flow**

1. The browser polls `/api/stats` once per second.
2. `sever.py` reads hardware counters with `psutil` and aggregates disk across all local drives.
3. The numbers are handed to the C engine as `VERDICT <cpu> <mem> <disk> <uptime>`; it returns JSON with a health level, uptime string, and advice list.
4. The browser renders the cards, the chart, and the verdict badge.
5. Separately, `/api/report` returns a CrewAI report, cached for 10 minutes to limit billed executions.

---

## Project Structure

```
System-Monitor-Dashboard/
├── engine/
│   └── engine.c          # C brain: uptime formatting, verdict, advice
├── ai_crew/
│   └── crew_report.py    # CrewAI client + built-in fallback analyst
├── templates/
│   └── index.html        # dashboard layout
├── static/
│   ├── style.css         # dark theme, animations, fix button
│   └── script.js         # polling, canvas chart, markdown renderer
├── sever.py              # Flask app: UI + JSON APIs
└── .env                  # API_URL and TOKEN (read at startup)
```

> `sever.py` is the actual entry point filename in this repository (note the spelling). Run it as `python sever.py`.

---

## Getting Started

### Prerequisites

* **Python 3.8+**
* **A C compiler** — `gcc` (MinGW-w64 on Windows) or `cc`. Optional: the app still runs without it and reports `unknown` health.
* **pip packages**

```bash
pip install flask psutil python-dotenv requests
```

### 1. Configure the environment

Create a `.env` file in the project root:

```ini
API_URL=https://your-org.crewai.com
TOKEN=your-token-here
```

| Variable | Purpose |
| :--- | :--- |
| `API_URL` | Base URL of your CrewAI deployment, e.g. `https://your-org.crewai.com` |
| `TOKEN` | Bearer token for that deployment |

Both are read from the environment only — never hardcoded. If either is missing, the dashboard falls back to the built-in analyst.

### 2. Build the C engine

`sever.py` compiles `engine/engine.c` automatically on first run when a compiler is on `PATH`. To build it yourself:

```bash
# Windows (MinGW-w64)
gcc -O2 -o engine/pulsebrain.exe engine/engine.c

# Linux / macOS
gcc -O2 -o engine/pulsebrain engine/engine.c
```

### 3. Run

```bash
python sever.py
```

Open **http://127.0.0.1:5000**

---

## API Reference

### `GET /`

Serves the dashboard page from `templates/index.html`.

### `GET /api/stats`

Live hardware snapshot, polled once per second.

| Field | Type | Description |
| :--- | :--- | :--- |
| `cpu` | float | CPU utilization, percent |
| `cpu_count` | int | Logical core count |
| `mem_percent` | float | RAM used, percent |
| `mem_used` / `mem_total` | float | RAM in GB |
| `disk_percent` | float | Aggregated disk used, percent |
| `disk_used` / `disk_total` | float | Disk in GB, all local drives |
| `net_sent` / `net_recv` | float | Totals since boot, MB |
| `battery` | object \| null | `{percent, plugged}`, or `null` on desktops |
| `verdict` | string | JSON text from the C engine: `{health, uptime, advice[]}` |
| `time` | string | Server clock, `HH:MM:SS` |

### `GET /api/report`

| Field | Type | Description |
| :--- | :--- | :--- |
| `source` | string | `crew`, `crewai`, `fallback`, or `error` |
| `updated` | string | Server clock, `HH:MM:SS` |
| `report` | string | Markdown report body |

Resolution order: `reports/latest_report.md` if present → CrewAI deployment → built-in analyst.

### `POST /api/fix`

Frees unused RAM and eases CPU pressure. Reversible; nothing is terminated.

| Field | Type | Description |
| :--- | :--- | :--- |
| `ok` | bool | Always `true` on success |
| `trimmed` | int | Processes whose working set was trimmed |
| `freed_mb` | float | RAM freed, MB |
| `mem_percent` | float | RAM used after the trim |
| `eased` | array | `[{pid, name, cpu}]` for apps moved to below-normal priority |
| `time` | string | Server clock, `HH:MM:SS` |

---

## The AI Crew

`ai_crew/crew_report.py` talks to your CrewAI deployment over HTTP:

1. `POST {API_URL}/kickoff` with the stats as string inputs plus a `system_prompt`.
2. Poll `GET {API_URL}/status/{kickoff_id}` every 3 seconds, up to 45 seconds.
3. On `SUCCESS`, extract `result` and strip any wrapping code fence.

Successful reports are cached for **10 minutes** (`CACHE_SECONDS`) so repeated page loads do not trigger billed crew executions.

If the call fails, times out, or credentials are absent, `_builtin_report()` produces a local rule-based report instead.

---

## Troubleshooting

| Symptom | Cause | Fix |
| :--- | :--- | :--- |
| Badge shows `unknown` | C engine missing or failed to build | Install `gcc`, or build manually into `engine/` |
| Report source is `fallback` | `API_URL` / `TOKEN` missing, or the crew call failed | Check `.env` and that the deployment is reachable |
| `ModuleNotFoundError: psutil` | Dependencies not installed | `pip install flask psutil python-dotenv requests` |
| Port 5000 already in use | Another server is running | Stop it, or change `port=` in `sever.py` |
| Fix button reports 0 MB freed | Memory was already trimmed recently | Expected — Windows re-trims only reclaimable pages |

---

## Notes

* `.env` holds live credentials and should be git-ignored — add it to `.gitignore` and keep only placeholder values in any committed template.
* The Fix button's RAM step uses the Windows `EmptyWorkingSet` API and is a no-op on other platforms; the CPU step uses `psutil` priority classes and works cross-platform.
* `reports/latest_report.md` is optional — create the `reports/` folder if you want to pin a fixed report.
