# Tests for PC Pulse

Tests for [PC Pulse](https://github.com/PrimeEmre/System-Monitor-Dashboard--blog), the system monitor dashboard (C engine, Flask server, CrewAI report, browser page). The blog posts that use them: [How to Make AI Projects in C](https://blog.emreguzel.ca/2026/11/27/how-to-make-ai-projects-in-c/#project-6-pc-pulse) and [6 Problems Building a PC Monitor in C, Flask and CrewAI](https://blog.emreguzel.ca/2026/12/02/6-problems-building-a-pc-monitor-in-c-flask-and-crewai/).

The tests are kept here, not in the PC Pulse repository.

## Run them

```
git clone https://github.com/PrimeEmre/System-Monitor-Dashboard--blog.git
pip install -r requirements-dev.txt
pytest
```

The tests look for the project in a folder called `System-Monitor-Dashboard--blog` next to this folder, or in the folder named by the `PULSE_DIR` environment variable. `gcc` is required. Your `.env` is never copied, and nothing in the project folder changes: the tests build the C engine into a temporary copy.

## What they check

| Test | The problem it guards against |
|---|---|
| disk: every readable drive, once | the disk card counting a CD drive, a duplicate or an unreadable drive, or crashing on one |
| disk: fallback | a division by zero when no drive can be read |
| the first CPU reading is zero | removing the pause that primes the CPU counter |
| trimming the working set (Windows) | the Fix button not freeing memory (it trims a child process the test creates, nothing else) |
| the dashboard without the engine | `/api/stats` failing when the C program is missing |
| the engine's health levels | a wrong threshold in `engine.c` |
| a crew report is reused for ten minutes | every page load becoming a billed crew run |
| a fallback report is never cached | a failed crew call being remembered |
| the crew answer in several shapes | code fences and different result formats breaking the report |

Tested on Python 3.14 with GCC 16.1 on Windows: 9 passed. Each of six deliberate breaks of the project (disk, cache, threshold, trim, fallback) made the matching test fail.
