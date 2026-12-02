# PRJ_292 — Real-Time Dumper Load Status Visibility

A complete, runnable, full-stack industry-style prototype for: *"Design
and develop a solution for real-time visibility of dumper load status to
shovel operator using modern technologies to improve performance,
automation, security, scalability, and real-world usability."*

Real backend, real database, real trained AI model, real authentication,
real-time push, role-based access control, PDF reporting, audit logging,
rate limiting, and automated tests — all runnable on your own machine.

## Architecture

```
 Dumper sensors            Cloud / backend layer (this project)                  Shovel operator
┌──────────────┐   ┌──────────────────────────────────────────────┐   ┌────────────────────┐
│ simulator.py  │──>│ ai_model.py   RandomForest classifier         │   │ static/index.html   │
│ (stand-in for │   │ database.py   SQLite: dumpers/readings/alerts │──>│ dashboard.js         │
│  IoT load-cell│   │              /users                            │   │ SSE live updates     │
│  + fill sensor│   │ dispatch.py   dispatch recommendation engine   │<->│ role-aware UI        │
│  telemetry)   │   │ reports.py    PDF shift report generator       │   │ alert acknowledgement│
│              │   │ app.py        Flask API, JWT auth + RBAC,      │   │ PDF report download  │
│              │   │              rate limiting, audit logging,     │   │                      │
│              │   │              Server-Sent Events stream          │   │                      │
└──────────────┘   └──────────────────────────────────────────────┘   └────────────────────┘
```

## Features

- **Real-time push, not polling** — `/api/stream` (Server-Sent Events) pushes live dumper state and alerts to the dashboard every 1.5s.
- **AI load classification** — a `RandomForestClassifier` (scikit-learn) trained at startup, classifying every reading as `EMPTY / UNDER_LOADED / OPTIMAL / OVERLOADED` with a confidence score.
- **Role-based access control (RBAC)** — three account tiers:
  | Role | Username | Password | Can do |
  |---|---|---|---|
  | Shovel Operator | `operator` | `operator123` | View dumpers, alerts, dispatch recommendations |
  | Supervisor | `supervisor` | `supervisor123` | Everything above + acknowledge alerts + download shift reports |
  | Admin | `admin` | `admin123` | Full access |
- **Password security** — passwords are hashed with `werkzeug.security` (PBKDF2), never stored in plaintext.
- **Login rate limiting** — 5 failed attempts from an IP within 60s blocks further attempts (brute-force protection).
- **Audit logging** — every login, access-denied event, alert acknowledgement, and report download is written to `audit.log` with timestamp and actor.
- **Alert acknowledgement workflow** — supervisors/admins can acknowledge alerts; acknowledgement (who, when) is persisted and shown in the UI.
- **Dispatch recommendation engine** (`dispatch.py`) — turns raw status into an actionable suggestion: which dumper to send next, which are approaching optimal, which need to be held for correction.
- **PDF shift reports** (`reports.py`, via `reportlab`) — downloadable, real PDF summarizing alert counts and per-dumper performance over a shift window.
- **Automated tests** — 17 unit/integration tests (`tests/`) covering the AI model, the dispatch engine, and the API (auth, RBAC, alerts, reports) via Flask's test client.
- **Config via environment** — secret key and port are environment-driven (`.env`), not hardcoded, via `python-dotenv`.
- **Docker-ready** — `Dockerfile` + `docker-compose.yml` included for containerized deployment.

## Run it

```bash
cd PRJ_292_dumper_visibility
pip install -r requirements.txt
python3 app.py
```

Open **http://localhost:5000**. Try all three demo logins to see how the UI changes with role (operator sees no "Acknowledge" button or report download; supervisor/admin see both).

### Run with Docker instead

```bash
docker compose up --build
```

### Run the test suite

```bash
python3 -m unittest discover -s tests -v
```

All 17 tests should pass.

## Verifying it's real, end to end

```bash
# 1. No token -> rejected
curl http://localhost:5000/api/dumpers                      # 401

# 2. Real JWT login
curl -X POST http://localhost:5000/api/login \
  -H "Content-Type: application/json" \
  -d '{"username":"operator","password":"operator123"}'

# 3. Operator cannot acknowledge alerts (RBAC enforced)
curl -X PATCH http://localhost:5000/api/alerts/1/ack \
  -H "Authorization: Bearer <operator_token>"             # 403

# 4. Supervisor can
curl -X PATCH http://localhost:5000/api/alerts/1/ack \
  -H "Authorization: Bearer <supervisor_token>"            # 200

# 5. Real PDF, not a stub
curl http://localhost:5000/api/reports/shift.pdf \
  -H "Authorization: Bearer <supervisor_token>" -o report.pdf
file report.pdf                                              # "PDF document"

# 6. Live push — watch events stream in real time
curl -N "http://localhost:5000/api/stream?token=<token>"
```

## What is and isn't "real" here

**Real:** AI model, JWT auth, RBAC, rate limiting, audit logging, database,
SSE push, dispatch engine, PDF generation, dashboard — all genuinely
functioning, tested code.

**Simulated by necessity** (no physical hardware or cloud account exists in
this environment): dumper sensor readings (`simulator.py` generates
synthetic telemetry), and the data store is SQLite on your machine rather
than a managed cloud database. `simulator.py` is the one piece you'd swap
for a real MQTT/AWS IoT Core subscriber in an actual field deployment —
everything downstream would not need to change.

## Path to a real field deployment

1. Replace `simulator.py` with an AWS IoT Core (or MQTT) subscriber receiving readings from real load cells and camera/LiDAR units.
2. Swap SQLite for DynamoDB or RDS for multi-node scalability.
3. Move the JWT secret to a real secrets manager (AWS Secrets Manager / Vault), not `.env`.
4. Replace the three demo accounts with real per-operator accounts and SSO/IAM integration.
5. Put the app behind a production WSGI server (gunicorn) + HTTPS + a reverse proxy (nginx), not Flask's dev server — the Dockerfile is a starting point for this.
6. Add CI running the existing test suite on every commit.
7. Extend audit logging to a centralized log store (e.g. CloudWatch) for compliance, aligned with the NIST AI RMF reference in your deck.

## Also included

`ai_load_classifier.py` — the same AI model as a standalone, independently
runnable, annotated script, if you want to demo just the training/evaluation
process separate from the full web app.
