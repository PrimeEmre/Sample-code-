/* PC Pulse - the JavaScript pulse
   Fetches new stats every second and animates the dashboard. */

const HISTORY_MAX = 120;      // keep ~2 minutes of CPU history
let cpuHistory = [];

// ---------- helpers ----------

function setBar(barId, pct) {
  const bar = document.getElementById(barId);
  bar.style.width = pct + "%";
  bar.className = "fill";
  if (pct >= 70) bar.classList.add("warn");
  if (pct >= 90) bar.classList.add("danger");
}

function setCard(cardId, pct) {
  const card = document.getElementById(cardId);
  card.classList.remove("warn", "danger");
  if (pct >= 70) card.classList.add("warn");
  if (pct >= 90) card.classList.add("danger");
}

// Draw the CPU line chart on a <canvas> (no libraries needed!)
function drawChart() {
  const canvas = document.getElementById("cpu-chart");
  const ctx = canvas.getContext("2d");
  const w = canvas.width, h = canvas.height;

  ctx.clearRect(0, 0, w, h);

  // grid lines at 25/50/75/100%
  ctx.strokeStyle = "#2c3a52";
  ctx.lineWidth = 1;
  for (let pct = 25; pct <= 100; pct += 25) {
    const y = h - (pct / 100) * h;
    ctx.beginPath();
    ctx.moveTo(0, y);
    ctx.lineTo(w, y);
    ctx.stroke();
  }

  if (cpuHistory.length < 2) return;

  // the CPU line
  ctx.strokeStyle = "#4fc3f7";
  ctx.lineWidth = 2;
  ctx.beginPath();
  const step = w / (HISTORY_MAX - 1);
  const start = HISTORY_MAX - cpuHistory.length;
  cpuHistory.forEach((val, i) => {
    const x = (start + i) * step;
    const y = h - (val / 100) * h;
    if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
  });
  ctx.stroke();

  // soft fill under the line
  ctx.lineTo(w, h);
  ctx.lineTo(start * step, h);
  ctx.closePath();
  ctx.fillStyle = "rgba(79, 195, 247, 0.12)";
  ctx.fill();
}

// ---------- main update ----------

// Set an element's text; if the text changed, replay the "pop" animation.
function setBig(id, text) {
  const el = document.getElementById(id);
  if (el.textContent !== text) {
    el.textContent = text;
    el.classList.remove("pop");
    void el.offsetWidth;          // force reflow so the animation restarts
    el.classList.add("pop");
  }
}

async function refresh() {
  try {
    const r = await fetch("/api/stats");
    const d = await r.json();

    // cards
    setBig("cpu-value", d.cpu.toFixed(0) + "%");
    document.getElementById("cpu-note").textContent = d.cpu_count + " cores";
    setBar("cpu-bar", d.cpu);
    setCard("card-cpu", d.cpu);

    setBig("mem-value", d.mem_percent.toFixed(0) + "%");
    document.getElementById("mem-note").textContent =
      d.mem_used + " / " + d.mem_total + " GB";
    setBar("mem-bar", d.mem_percent);
    setCard("card-mem", d.mem_percent);

    setBig("disk-value", d.disk_percent.toFixed(0) + "%");
    document.getElementById("disk-note").textContent =
      d.disk_used + " / " + d.disk_total + " GB";
    setBar("disk-bar", d.disk_percent);
    setCard("card-disk", d.disk_percent);

    document.getElementById("net-recv").textContent = d.net_recv.toFixed(1);
    document.getElementById("net-sent").textContent = d.net_sent.toFixed(1);

    // CPU history + chart
    cpuHistory.push(d.cpu);
    if (cpuHistory.length > HISTORY_MAX) cpuHistory.shift();
    drawChart();

    // health verdict (parsed from the C brain's JSON)
    try {
      const verdict = JSON.parse(d.verdict);
      const badge = document.getElementById("health-badge");
      if (badge.textContent !== verdict.health) {
        badge.textContent = verdict.health;
        badge.className = verdict.health;
      }

      document.getElementById("uptime").textContent = verdict.upTime ?? verdict.uptime;

      const list = document.getElementById("advice-list");
      list.innerHTML = "";
      verdict.advice.forEach((tip) => {
        const li = document.createElement("li");
        li.textContent = tip;
        list.appendChild(li);
      });
    } catch (e) {
      console.warn("bad verdict JSON:", d.verdict);
    }

    // battery (only if the PC has one)
    const batLine = document.getElementById("battery-line");
    if (d.battery) {
      batLine.textContent = "Battery: " + Math.round(d.battery.percent) +
        "% " + (d.battery.plugged ? "(charging)" : "(on battery)");
      batLine.classList.remove("hidden");
    } else {
      batLine.classList.add("hidden");
    }

    document.getElementById("last-update").textContent =
      "last update " + d.time;
  } catch (err) {
    document.getElementById("last-update").textContent =
      "connection lost - is server.py still running?";
  }
}

refresh();                    // first draw
setInterval(refresh, 1000);   // then every second

// ---------- Fix button ----------

async function runFix() {
  const button = document.getElementById("fix-button");
  const result = document.getElementById("fix-result");

  if (!confirm("Free unused RAM and lower the priority of the busiest apps?\n\nNothing is closed or deleted.")) {
    return;
  }

  button.disabled = true;
  button.textContent = "fixing...";
  result.textContent = "working - this takes a few seconds";

  try {
    const r = await fetch("/api/fix", { method: "POST" });
    const d = await r.json();

    let msg = "freed " + d.freed_mb.toFixed(1) + " MB of RAM";
    if (d.eased.length) {
      msg += " - eased " + d.eased.map((p) => p.name).join(", ");
    } else {
      msg += " - no app was hogging the CPU";
    }
    result.textContent = msg + " (" + d.time + ")";
    refresh();
  } catch (err) {
    result.textContent = "fix failed - is server.py still running?";
  } finally {
    button.disabled = false;
    button.textContent = "Fix now";
  }
}

document.getElementById("fix-button").addEventListener("click", runFix);

// ---------- AI crew report panel ----------

// Tiny markdown renderer: headings, bullets, numbered items, bold.
function renderMarkdown(text) {
  const lines = text.split("\n");
  const out = [];
  lines.forEach((raw) => {
    const line = raw
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
    if (line.startsWith("# ")) {
      out.push("<h3 class='md-h1'>" + line.slice(2) + "</h3>");
    } else if (line.startsWith("## ")) {
      out.push("<h4 class='md-h2'>" + line.slice(3) + "</h4>");
    } else if (line.startsWith("- ") || line.startsWith("* ")) {
      out.push("<div class='md-li'>" + mdBold(line.slice(2)) + "</div>");
    } else if (/^\d+\./.test(line)) {
      out.push("<div class='md-li'>" + mdBold(line) + "</div>");
    } else if (line.trim() === "") {
      out.push("<div class='md-space'></div>");
    } else {
      out.push("<p>" + mdBold(line) + "</p>");
    }
  });
  return out.join("");
}

function mdBold(s) {
  return s.replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");
}

async function loadReport() {
  const body = document.getElementById("report-body");
  body.textContent = "loading report...";
  try {
    const r = await fetch("/api/report");
    const d = await r.json();
    body.innerHTML = renderMarkdown(d.report);
    document.getElementById("report-source").textContent =
      d.source === "crew" ? "source: CrewAI workflow"
      : d.source === "crewai" ? "source: CrewAI agents (in-process)"
      : d.source === "fallback" ? "source: built-in analyst (no API key yet)"
      : "source: error";
    document.getElementById("report-updated").textContent =
      "updated " + d.updated;
  } catch (err) {
    body.textContent = "could not load the report - is server.py running?";
  }
}

document.getElementById("report-refresh").addEventListener("click", loadReport);
loadReport();
setInterval(loadReport, 10 * 60 * 1000);  // refresh every 10 minutes (half the crew runs)