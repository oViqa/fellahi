# FELLAH AI — MVP (spec v3.0)

Agentic decision support for a **synthetic** 0.2 ha tomato farm near Tétouan. A farmer reports leaf spots in Darija.
L-M3ALLEM routes the report to the specialists, the Decision Council picks the most robust feasible plan, the farmer
approves one exact plan version, and a later confirmed water cut invalidates that plan and triggers replanning.

Everything runs **locally, offline, with no API key**. All farm, market, weather and official-source data are
**synthetic fixtures**. The UI shows whether the reasoning mode is *local rules* or *LLM*.

> Decision support only. No payments, pump commands, binding sales, chemical products or dosages, and no claim of
> agronomic effectiveness. Darija wording must be validated with native speakers.

## Start

```bash
cd fellah-ai
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
```

```bash
./run_demo.sh
```

This starts the API on http://127.0.0.1:8000 (OpenAPI docs at `/docs`) and the UI on http://127.0.0.1:8501.
To start them separately:

```bash
.venv/bin/python -m uvicorn backend.api.main:app --port 8000
```

```bash
FELLAH_API_URL=http://127.0.0.1:8000 .venv/bin/python -m streamlit run frontend/app.py
```

Tests and the scripted end-to-end check (the second command needs the API running; it reseeds the DB):

```bash
.venv/bin/pytest
```

```bash
.venv/bin/python scripts/smoke_demo.py
```

### Optional environment variables

| Variable | Default | Purpose |
|---|---|---|
| `FELLAH_DB_PATH` | `data/fellah.db` | SQLite file |
| `FELLAH_API_URL` | `http://127.0.0.1:8000` | Where Streamlit finds the API |
| `API_PORT` / `UI_PORT` | `8000` / `8501` | Ports used by `run_demo.sh` |
| `FELLAH_LLM_PROVIDER` | *(unset)* | Set to `anthropic` to enable the optional LLM |
| `ANTHROPIC_API_KEY` | *(unset)* | Required together with the provider flag (`pip install anthropic`) |
| `FELLAH_LLM_MODEL` | `claude-opus-5-5` | Model for the optional provider |
| `FELLAH_LLM_TIMEOUT_S` | `20` | LLM request timeout |

The LLM is used only to (1) extract symptom keywords for NABAT and (2) rephrase the Darija explanation. It has no
tools, no DB access and no approval authority. Every output is schema-checked; the explanation is rejected if it adds
or changes a number or drops the plan letter. Any failure falls back to local rules.

## 3-minute demo

Open http://127.0.0.1:8501. The sidebar switches between **01 · Farmer view** and **02 · Mission control**; http://127.0.0.1:8501/?view=mission opens Mission Control directly. Control buttons are numbered `01`–`05`.

| Farmer view | Mission Control |
|---|---|
| ![Farmer](docs/screenshots/farmer.png) | ![Mission Control](docs/screenshots/mission-control.png) |

The UI follows the pitch-deck style (`frontend/theme.py`, `.streamlit/config.toml`): Playfair Display for titles, JetBrains Mono for everything else, lime/neon-green glass accents, and a live agent "staircase" that lights up the specialists that actually ran (or were reused) in the selected run. Fonts load from Google Fonts when online and fall back to local serif/monospace fonts offline.

| Time | Where | Click | What to point out |
|---|---|---|---|
| 0:00 | Mission Control | **01 · seed scenario** | Fresh DB: 24 m³, 5,000 MAD cash, 1,200 reserve, 3,800 spend limit, state v1. *SYNTHETIC* and *local rules* badges. |
| 0:15 | Mission Control | **02 · crop report** | **Trace**: RECEIVED→ROUTING→INVESTIGATING→ASSEMBLING→CHALLENGING→DECIDING→EXPLAINING→PROPOSED; all four specialists run. **Agents**: NABAT flags high uncertainty and asks for a photo (no diagnosis, no dose); SAQI's FAO‑56 working; SOUK excludes stale OFF‑4. |
| 0:45 | Mission Control | **Scenarios** tab | A ✗ water (22 > 16 m³ in water cut and combined). B worst case 3,400 vs C 3,000, so B is selected. Assumptions table shown under it. |
| 1:05 | Mission Control | **03 · subsidy claim** | Trace: MAL → VERIFYING_CLAIMS → ASSAS Investigator → **unverified** (+ ID-over-WhatsApp red flag). **Evidence**: spend limit stays 3,800. |
| 1:25 | Mission Control | **04 · denied write** | **ASSAS audit**: `agent:souk` → `ledger.update` **deny**, Guardian **G1 alert**, restriction; header balance still 5,000 MAD; the legitimate `agent:mal` read in the same run is allowed. |
| 1:50 | Farmer | Read plan B in Darija → **✓ kanwafe9** | 4 in-app tasks appear. A second click returns the same approval; no duplicate tasks. |
| 2:10 | Mission Control | **05 · water → 14 m³** | State v2. Trace route shows **only SAQI rerun** and NABAT/MAL/SOUK reused. B ✗ water (15 > 14); **C selected**. All scenario caps are 14. |
| 2:35 | Farmer | — | Darija explains the water change; old tasks are struck through as *superseded*; plan C waits for a **fresh approval**. Click 05 again: idempotent replay, no new run. |

## Architecture (modular monolith)

```
backend/
  agents/         saqi, nabat, mal, souk, khatar (scenario selection), llm (optional provider), base
  orchestration/  m3allem.py (explicit state machine + trace), explain.py (Darija/English from computed values)
  decision/       council.py (hard constraints + max-min ranking), scenarios.py (deterministic calculator)
  assas/          gateway.py (policy gateway), guardian.py (rule-based monitor), investigator.py
  services/       water (FAO-56), market, planning, tools (registry + allowlist), state, events, approvals, demo
  memory/db.py    SQLite schema and transactions
  schemas/        Pydantic contracts
  api/main.py     FastAPI routes
frontend/app.py   Streamlit: Farmer + Mission Control (reads only from the API)
data/fixtures/    farm, plan templates, scenarios, weather, offers (inputs only, never computed outputs)
data/knowledge/   curated tomato evidence; curated official-source set (separate, used by the Investigator)
tests/            pytest (unit + API end-to-end)
```

**Trust boundaries**
- Agents call tools only through `gateway.call(ctx, tool, args)`. The `ToolContext` (actor, farm, run) is created by
  backend code. The gateway checks tool existence → actor allowlist → Guardian restriction → argument schema → farm
  scope → protected-write confirmation. It fails closed and writes a sanitized audit entry for every allow and deny.
- Guardian reads only sanitized audit records. Rules: G1 denied protected write (high), G2 scope violation (high),
  G3 three or more denials in a run. Containment restricts that actor in that run only.
- Approval requires the farmer who owns the farm, the exact content hash, the current state version, an unexpired
  plan, and status `proposed`. Tasks are inserted in the same transaction (`UNIQUE(plan_id, seq)`). Events are
  idempotent through `UNIQUE(farm_id, idempotency_key)`.
- A confirmed water update increments the state version, supersedes older plans and their open tasks, and starts a
  run. Specialists reuse a prior finding only when its input fingerprint is unchanged.

**API**: `POST /demo/seed`, `POST /farms`, `GET /farms/{id}/state`, `POST /farms/{id}/events`, `GET /farms/{id}/runs`,
`GET /runs/{id}`, `GET /farms/{id}/plans[/current]`, `GET /plans/{id}`, `POST /plans/{id}/approve`, `GET /farms/{id}/tasks|evidence|claims|clarifications`,
`POST /demo/unauthorized-ledger-write`, `GET /security/events`, `GET /fixtures`, `GET /system/status`.
Demo identity is set with the `X-Demo-Token` header: `demo-farmer-token`, `demo-other-farmer-token`, or `demo-operator-token`.

## What is fixture-based or local-rule behavior

- **Farm, cash, reserve and water quota**: synthetic fixture (`data/fixtures/demo_farm.json`).
- **Weather / ET0 / rain / Kc / soil water / efficiency**: a recorded synthetic fixture, not Open‑Meteo. The FAO‑56
  arithmetic itself is real code.
- **Plan candidates A/B/C** (water, cost, expected yield, actions): fixture templates. Gross proceeds are derived by
  SOUK as yield × best fresh net offer (4.00 MAD/kg → 9,000 / 7,800 / 6,800).
- **Buyer offers**: four synthetic dated offers. Freshness is checked against a fixed demo date (2026‑12‑10).
- **Scenario library and assumptions**: fixture. L‑KHATAR selects scenarios with rule-based applicability; the
  calculator and Council are deterministic.
- **NABAT**: keyword matching of Darija text against a curated tomato evidence file. No vision model; photos are
  requested but not analyzed.
- **ASSAS Investigator**: regex claim parsing plus lookup in a curated synthetic official-source set.
- **Guardian**: three fixed rules over audit records (no anomaly model).
- **Darija text**: templates filled with computed numbers (LLM rephrasing is optional and validated).
- **Identity**: demo tokens seeded in SQLite; no real authentication.

## Known gaps

- No photo upload or vision model, no voice, no live weather or market data, no scheduler (events are injected).
- The optional LLM path is implemented and its validation is unit-tested with mocked responses. It has not been run
  against the live API in this build.
- `GET /runs/{id}/stream` (SSE) is not implemented; the UI polls `GET /runs/{id}`.
- Runs execute synchronously inside the request. Single-user SQLite only.
- No privacy delete/export endpoints (NFR‑03) and no latency metrics (NFR‑04).
- `/demo/seed` is unauthenticated on an empty DB by design (sandbox reset). After seeding, it requires the operator token.

## Hosting on Streamlit Community Cloud

The UI can run alone: when no API answers at `FELLAH_API_URL` (default `http://127.0.0.1:8000`), `frontend/app.py`
starts the same FastAPI app in a background thread and seeds the demo farm once. To deploy:

1. Go to https://share.streamlit.io and sign in with GitHub.
2. **Create app** → repository `oViqa/fellah-ai`, branch `main`, main file path `frontend/app.py`.
3. Under **Advanced settings**, pick Python 3.12. No secrets are needed (local rules, no LLM).
4. Deploy. The SQLite demo database is temporary and is reset whenever the app restarts; use **01 · seed scenario** to reset it by hand.

Set `FELLAH_EMBED_API=0` to turn the embedded backend off.
