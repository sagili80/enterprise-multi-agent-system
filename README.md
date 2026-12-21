# Enterprise Multi-Agent System — SDLC Lead

A multi-agent software-development-lifecycle (SDLC) assistant built on the Anthropic Managed Agents (beta) API. An **SDLC Lead** coordinator receives your task and delegates to coding, review and testing specialists. Use it from a web console or from the command line.

## Layout

```text
├── backend/
│   ├── sdlc_agents.py        Agent definitions and the interactive CLI
│   ├── main.py               FastAPI server: POST /run, GET /health
│   ├── requirements.txt
│   ├── requirements-dev.txt
│   └── tests/
├── frontend/                 React + Vite + Tailwind console
│   └── src/
└── requirements.txt          Points to backend/requirements.txt
```

## Architecture

```mermaid
flowchart LR
    User([User]) --> UI["React console<br/>localhost:5173"]
    UI -->|"POST /run (CORS)"| API["FastAPI<br/>localhost:8000"]
    API -->|"Server-Sent Events"| UI
    CLI([CLI]) --> Core
    API --> Core["sdlc_agents.py"]
    Core -->|Anthropic SDK| Lead

    subgraph Cloud["Managed Agents session · environment: sdlc-sandbox"]
        Lead["sdlc_lead<br/>claude-opus-4-6"]
        Lead -->|write or edit code| Coder["coding_agent<br/>claude-sonnet-4-6"]
        Lead -->|review code| Reviewer["reviewer_agent<br/>claude-sonnet-4-6"]
        Lead -->|write or run tests| Tester["testing_agent<br/>claude-sonnet-4-6"]
    end
```

### What happens on a web request

```mermaid
sequenceDiagram
    participant UI as React console
    participant API as FastAPI /run
    participant S as Managed Agents session
    UI->>API: {prompt, session_id?}
    Note over API: First run only: create agents and environment
    API->>S: create session (if no session_id)
    API->>S: open event stream, then send user.message
    S-->>API: session.thread_created / thread_status_running
    API-->>UI: agent_status
    S-->>API: agent.thread_message_received (specialist report)
    API-->>UI: report → Code, Review or Tests panel
    S-->>API: agent.message
    API-->>UI: lead_message
    S-->>API: session.status_idle (end_turn)
    API-->>UI: done
```

All agents use the `agent_toolset_20260401` toolset. The lead registers the three specialists under `multiagent.subagents.predefined_agents` (`multiagent_20261001`).

## Prerequisites

- Python 3.10 or newer
- Node.js 20.19+ or 22.12+
- Anthropic credentials with access to the Managed Agents beta

## Setup

```bash
# Backend (from the repository root)
python -m venv .venv
.venv\Scripts\Activate.ps1          # Windows PowerShell
# source .venv/bin/activate         # macOS / Linux
pip install -r requirements.txt

# Frontend
cd frontend
npm install
cd ..
```

Sign in with `ant auth login`, or set `ANTHROPIC_API_KEY` ([`ant` CLI install](https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart)):

```bash
$env:ANTHROPIC_API_KEY = "sk-ant-..."     # Windows PowerShell
# export ANTHROPIC_API_KEY="sk-ant-..."   # macOS / Linux
```

Never hard-code a key in source. The application does not read `.env` files for the key.

Web visitors can instead type their own key into the password field in the header. It is held in page memory only and sent as the `X-Anthropic-Api-Key` request header; the server does not store or log it. Requests without the header use the server's credentials. Each key gets its own agents, environment and sessions, and changing the key starts a new session.

## Run the web app

Terminal 1, from the repository root:

```bash
uvicorn backend.main:app --port 8000
```

Terminal 2:

```bash
cd frontend
npm run dev
```

Open <http://localhost:5173>, describe a task and press **Run task** (or Ctrl/Cmd+Enter).

- The three status cards show each specialist as idle, delegated, running, done, blocked or stopped.
- Each specialist's report appears in its own panel. The lead's replies and an activity log are below.
- Follow-up tasks reuse the same session, so "now review it" works. **New session** starts over.
- **Stop** closes the request, and the server sends `user.interrupt` to the session.

| Setting | Where | Default |
|---|---|---|
| `ALLOWED_ORIGINS` | backend environment, comma-separated | `http://localhost:5173,http://127.0.0.1:5173` |
| `VITE_API_URL` | `frontend/.env.local` (see `.env.example`) | `http://127.0.0.1:8000` |

## Run the CLI

```bash
python backend/sdlc_agents.py
```

Type a task at the `You:` prompt; type `exit` or `quit` to stop.

## API

`POST /run` with `{"prompt": "...", "session_id": "optional"}` returns `text/event-stream`. Each `data:` line is one JSON object:

| `type` | Fields | Meaning |
|---|---|---|
| `status` | `message` | Provisioning progress |
| `session` | `session_id` | Pass this back for follow-up tasks |
| `agent_status` | `agent`, `thread_id`, `status` | Specialist thread state |
| `delegation` | `agent`, `text` | Task the lead sent |
| `report` | `agent`, `text` | Specialist's reply |
| `lead_message` | `text` | Lead's reply |
| `tool` | `name` | Built-in tool call |
| `warning` | `message` | Session error that does not end the run |
| `done` / `error` | `message` on `error` | Final event |

```bash
curl -N -X POST http://127.0.0.1:8000/run -H "Content-Type: application/json" -d '{"prompt":"Write a FizzBuzz in Python"}'
```

The server appends one sentence to each web prompt, asking specialists to put their complete output in their reports. That is what fills the panels. CLI prompts are sent unchanged.

## Tests

No API key is needed.

```bash
pip install -r backend/requirements-dev.txt
pytest backend

cd frontend
npm test
npm run build
```

## Before deploying beyond your machine

- **No authentication.** If the server has its own credentials, anyone who can reach `/run` without a key spends your API credits. CORS restricts browsers only. For a public deployment where visitors bring their own key, do not set `ANTHROPIC_API_KEY` (or any other Anthropic credential) on the server. Otherwise add authentication and rate limits.
- **Use HTTPS.** Visitor keys travel in a request header.
- **Unrestricted sandbox networking.** `sdlc-sandbox` is created with `networking: unrestricted`. Tighten it before handling sensitive code or data.
- **No spend cap.** Sessions have no budget. The `multiagent_20261001` type also enables dynamic workflows and inline agents by default, so the lead can start more agents than the three listed.
- **Single process.** Session bookkeeping is in memory. Run one worker; after a restart, start a new session.
- **Resources accumulate.** Each server process (on its first task) and each CLI launch creates new agents and an environment. Nothing is deleted automatically.
- **Beta API.** Event and type identifiers may change.
