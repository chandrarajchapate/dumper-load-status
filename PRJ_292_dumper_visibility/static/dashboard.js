const STATUS_STYLE = {
  EMPTY: { label: "Empty", color: "#8B93A1", glow: "rgba(139,147,161,0.25)" },
  UNDER_LOADED: { label: "Under-loaded", color: "#F4B400", glow: "rgba(244,180,0,0.28)" },
  OPTIMAL: { label: "Optimal", color: "#34D399", glow: "rgba(52,211,153,0.28)" },
  OVERLOADED: { label: "Overloaded", color: "#EF4444", glow: "rgba(239,68,68,0.32)" },
};

const ALERT_COLOR = { critical: "#EF4444", warn: "#F4B400", info: "#8B93A1", success: "#34D399" };

// NOTE: localStorage is fine here because this app is served by a real
// Flask process to a real browser (python3 app.py). If this JS is ever
// embedded in a sandboxed artifact preview instead, swap to in-memory state
// — artifact sandboxes block localStorage.
let token = localStorage.getItem("prj292_token") || null;
let role = localStorage.getItem("prj292_role") || null;
let username = localStorage.getItem("prj292_username") || null;

let eventSource = null;
let fleetHistory = [];
let canAck = false;
let canReport = false;

const loginScreen = document.getElementById("login-screen");
const dashboard = document.getElementById("dashboard");
const loginForm = document.getElementById("login-form");
const loginError = document.getElementById("login-error");
const connIndicator = document.getElementById("conn-indicator");
const roleIndicator = document.getElementById("role-indicator");
const reportBtn = document.getElementById("report-btn");

function timeAgo(ts) {
  const s = Math.max(0, Math.round(Date.now() / 1000 - ts));
  if (s < 2) return "just now";
  return `${s}s ago`;
}

async function apiFetch(path, options = {}) {
  const res = await fetch(path, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(options.headers || {}),
    },
  });
  if (res.status === 401) {
    logout();
    throw new Error("Session expired");
  }
  return res;
}

async function login(uname, password) {
  const res = await fetch("/api/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ username: uname, password }),
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || "Login failed");
  token = data.token;
  role = data.role;
  username = data.username;
  localStorage.setItem("prj292_token", token);
  localStorage.setItem("prj292_role", role);
  localStorage.setItem("prj292_username", username);
}

function logout() {
  token = null;
  role = null;
  username = null;
  localStorage.removeItem("prj292_token");
  localStorage.removeItem("prj292_role");
  localStorage.removeItem("prj292_username");
  if (eventSource) eventSource.close();
  dashboard.classList.add("hidden");
  loginScreen.classList.remove("hidden");
}

loginForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  loginError.textContent = "";
  const uname = document.getElementById("username").value;
  const password = document.getElementById("password").value;
  try {
    await login(uname, password);
    enterDashboard();
  } catch (err) {
    loginError.textContent = err.message;
  }
});

document.getElementById("logout-btn").addEventListener("click", logout);

function enterDashboard() {
  loginScreen.classList.add("hidden");
  dashboard.classList.remove("hidden");

  canAck = role === "supervisor" || role === "admin";
  canReport = role === "supervisor" || role === "admin";
  roleIndicator.textContent = `👤 ${username} · ${roleLabel(role)}`;
  reportBtn.classList.toggle("hidden", !canReport);

  connectStream();
  refreshDispatch();
  dispatchTimer = setInterval(refreshDispatch, 4000);
}

function roleLabel(r) {
  return { shovel_operator: "Shovel Operator", supervisor: "Supervisor", admin: "Administrator" }[r] || r;
}

let dispatchTimer = null;

function connectStream() {
  if (eventSource) eventSource.close();
  eventSource = new EventSource(`/api/stream?token=${encodeURIComponent(token)}`);

  eventSource.onopen = () => {
    connIndicator.textContent = "● Live stream connected";
    connIndicator.className = "pill pill-good";
  };

  eventSource.onmessage = (e) => {
    const payload = JSON.parse(e.data);
    renderSummary(payload.dumpers);
    renderDumpers(payload.dumpers);
    renderAlerts(payload.alerts);
    updateFleetHistory(payload.dumpers);
    drawTrend();
  };

  eventSource.onerror = () => {
    connIndicator.textContent = "● Reconnecting…";
    connIndicator.className = "pill pill-bad";
  };
}

async function refreshDispatch() {
  try {
    const res = await apiFetch("/api/dispatch/recommend");
    const rec = await res.json();
    renderDispatch(rec);
  } catch (err) {
    /* stream indicator already reflects connectivity issues */
  }
}

function renderDispatch(rec) {
  const el = document.getElementById("dispatch-panel");
  const chips = (ids, empty) =>
    ids && ids.length ? ids.map((id) => `<span class="chip">${id}</span>`).join("") : `<span class="chip-empty">${empty}</span>`;

  el.innerHTML = `
    <div class="dispatch-row">
      <div class="dispatch-label">🚀 Next to dispatch</div>
      <div class="dispatch-value">${rec.next_to_dispatch ? `<span class="chip chip-primary">${rec.next_to_dispatch}</span>` : `<span class="chip-empty">none ready</span>`}</div>
    </div>
    <div class="dispatch-row">
      <div class="dispatch-label">⏳ Approaching optimal</div>
      <div class="dispatch-value">${chips(rec.approaching_optimal, "none")}</div>
    </div>
    <div class="dispatch-row">
      <div class="dispatch-label">🛑 Hold for correction</div>
      <div class="dispatch-value">${chips(rec.hold_for_correction, "none")}</div>
    </div>
  `;
}

function renderSummary(dumpers) {
  const connected = dumpers.filter((d) => d.connected);
  const avgFill = connected.length
    ? connected.reduce((s, d) => s + d.fill_percent, 0) / connected.length
    : 0;
  const overloaded = dumpers.filter((d) => d.connected && d.status === "OVERLOADED").length;
  const optimal = dumpers.filter((d) => d.connected && d.status === "OPTIMAL").length;

  const cards = [
    { label: "Fleet online", value: `${connected.length} / ${dumpers.length}` },
    { label: "Avg. fill", value: `${Math.round(avgFill)}%` },
    { label: "Optimal loads", value: optimal },
    { label: "Overloaded", value: overloaded, danger: overloaded > 0 },
  ];

  document.getElementById("summary-strip").innerHTML = cards
    .map(
      (c) => `
      <div class="summary-card ${c.danger ? "danger" : ""}">
        <div class="summary-label">${c.label}</div>
        <div class="summary-value ${c.danger ? "danger" : ""}">${c.value}</div>
      </div>`
    )
    .join("");
}

function renderDumpers(dumpers) {
  document.getElementById("dumper-grid").innerHTML = dumpers
    .map((d) => {
      const connected = !!d.connected;
      const style = STATUS_STYLE[d.status] || STATUS_STYLE.EMPTY;
      const fillPct = Math.max(0, Math.min(100, d.fill_percent));
      const overCap = d.fill_percent > 100;

      return `
      <div class="dumper-card ${d.status === "OVERLOADED" ? "overloaded" : ""} ${!connected ? "offline" : ""}">
        <div class="dumper-card-head">
          <div>
            <div class="dumper-id">${d.dumper_id}</div>
            <div class="dumper-phase">${connected ? statusPhaseLabel(d) : "offline"}</div>
          </div>
          ${
            connected
              ? `<span class="status-badge" style="color:${style.color}; background:${style.glow}">${style.label}</span>`
              : `<span style="color:#EF4444; font-size:16px;">⚠</span>`
          }
        </div>
        <div class="dumper-body">
          <div class="gauge">
            <div class="gauge-fill" style="height:${fillPct}%; background:${connected ? style.color : "#3A3F49"}"></div>
            ${overCap ? '<div class="gauge-overcap"></div>' : ""}
          </div>
          <div class="dumper-stats">
            <div class="dumper-pct">${Math.round(fillPct)}<span>%</span></div>
            <div class="dumper-weight">${Math.round(d.weight_kg).toLocaleString()} kg</div>
            <div class="dumper-time">🕐 ${timeAgo(d.ts)} · conf ${(d.confidence * 100).toFixed(0)}%</div>
          </div>
        </div>
      </div>`;
    })
    .join("");
}

function statusPhaseLabel(d) {
  if (d.status === "EMPTY") return "loading";
  if (d.status === "OVERLOADED") return "overloaded";
  return "active";
}

function renderAlerts(alerts) {
  const list = document.getElementById("alerts-list");
  if (!alerts.length) {
    list.innerHTML = `<div class="alerts-empty">No alerts yet — monitoring fleet telemetry.</div>`;
    return;
  }
  list.innerHTML = alerts
    .map((a) => {
      const ackBtn =
        canAck && !a.acknowledged
          ? `<button class="ack-btn" data-id="${a.id}">Acknowledge</button>`
          : a.acknowledged
          ? `<span class="ack-tag">✓ acked by ${a.acknowledged_by}</span>`
          : "";
      return `
      <div class="alert-row">
        <div class="alert-dot" style="background:${ALERT_COLOR[a.level] || "#8B93A1"}"></div>
        <div class="alert-body">
          <div class="alert-msg">${a.message}</div>
          <div class="alert-time">${timeAgo(a.ts)}</div>
          ${ackBtn}
        </div>
      </div>`;
    })
    .join("");

  list.querySelectorAll(".ack-btn").forEach((btn) => {
    btn.addEventListener("click", () => acknowledgeAlert(btn.dataset.id));
  });
}

async function acknowledgeAlert(alertId) {
  try {
    await apiFetch(`/api/alerts/${alertId}/ack`, { method: "PATCH" });
  } catch (err) {
    /* ignore — next SSE tick will resync state */
  }
}

function updateFleetHistory(dumpers) {
  const connected = dumpers.filter((d) => d.connected);
  const avg = connected.length
    ? connected.reduce((s, d) => s + d.fill_percent, 0) / connected.length
    : 0;
  fleetHistory.push(avg);
  if (fleetHistory.length > 40) fleetHistory.shift();
}

function drawTrend() {
  const canvas = document.getElementById("trend-canvas");
  const ctx = canvas.getContext("2d");
  const w = canvas.width;
  const h = canvas.height;
  ctx.clearRect(0, 0, w, h);
  if (fleetHistory.length < 2) return;

  const max = 100;
  const stepX = w / (fleetHistory.length - 1);

  ctx.beginPath();
  ctx.moveTo(0, h);
  fleetHistory.forEach((v, i) => {
    const x = i * stepX;
    const y = h - (v / max) * h;
    ctx.lineTo(x, y);
  });
  ctx.lineTo(w, h);
  ctx.closePath();
  const grad = ctx.createLinearGradient(0, 0, 0, h);
  grad.addColorStop(0, "rgba(244,180,0,0.35)");
  grad.addColorStop(1, "rgba(244,180,0,0)");
  ctx.fillStyle = grad;
  ctx.fill();

  ctx.beginPath();
  fleetHistory.forEach((v, i) => {
    const x = i * stepX;
    const y = h - (v / max) * h;
    if (i === 0) ctx.moveTo(x, y);
    else ctx.lineTo(x, y);
  });
  ctx.strokeStyle = "#F4B400";
  ctx.lineWidth = 2;
  ctx.stroke();
}

reportBtn.addEventListener("click", async () => {
  try {
    const res = await apiFetch("/api/reports/shift.pdf?hours=8");
    if (!res.ok) throw new Error("Report generation failed");
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "prj292_shift_report.pdf";
    a.click();
    URL.revokeObjectURL(url);
  } catch (err) {
    alert("Could not generate report: " + err.message);
  }
});

if (token) {
  enterDashboard();
}
