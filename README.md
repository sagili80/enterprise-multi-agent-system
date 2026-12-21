# Enterprise Multi-Agent System — SDLC Lead

A multi-agent software-development-lifecycle (SDLC) assistant built on the Anthropic Managed Agents (beta) API. An **SDLC Lead** coordinator agent receives your prompt, tells you which specialist it is delegating to, and routes the work to one of three sub-agents: coding, review, or testing.

- **Multi-agent type:** `multiagent_20261001`
- **Entry point:** `sdlc_agents.py`
- **Interface:** interactive CLI chat loop with streamed responses

## Architecture

```mermaid
flowchart TD
    User([User / CLI]) -->|user.message| Lead

    subgraph Session["Cloud session · environment: sdlc-sandbox"]
        Lead["sdlc_lead<br/>(coordinator · claude-opus-4-6)<br/>multiagent_20261001"]
        Coder["coding_agent<br/>(claude-sonnet-4-6)<br/>Writes / edits code"]
        Reviewer["reviewer_agent<br/>(claude-sonnet-4-6)<br/>Bugs, security, improvements"]
        Tester["testing_agent<br/>(claude-sonnet-4-6)<br/>Writes and runs unit tests"]

        Lead -->|write or edit code| Coder
        Lead -->|review code| Reviewer
        Lead -->|write or run tests| Tester
        Coder -.->|results| Lead
        Reviewer -.->|findings| Lead
        Tester -.->|test results| Lead
    end

    Lead -->|agent.message stream| User
```

### Agents

| Agent | Model | Role |
|---|---|---|
| `sdlc_lead` | `claude-opus-4-6` | Coordinator. Routes prompts to the right specialist and announces the delegation. |
| `coding_agent` | `claude-sonnet-4-6` | Writes clean, documented, production-ready code in any language. |
| `reviewer_agent` | `claude-sonnet-4-6` | Strict reviewer for bugs, security flaws, and improvements. |
| `testing_agent` | `claude-sonnet-4-6` | Writes unit and edge-case tests and verifies they pass. |

All agents use the `agent_toolset_20260401` toolset. The lead registers the three specialists as `predefined_agents` under `subagents` in its `multiagent` config.

### Runtime flow

1. Create the three specialist agents.
2. Create `sdlc_lead` with the specialists attached as sub-agents.
3. Create a cloud environment (`sdlc-sandbox`) and a session bound to the lead.
4. Loop: send each prompt as a `user.message` event, then stream events back (`agent.message`, `agent.tool_use`, `session.status_idle`). The loop keeps waiting while the session is idle with `wait_for_subagents`.

## Prerequisites

- Python 3.9 or newer
- An Anthropic API key with access to the Managed Agents beta (agents, environments, sessions)
- Network access to the Anthropic API

## Setup

```bash
# 1. Clone and enter the repo
git clone <your-repo-url>
cd enterprise-multi-agent-system

# 2. Create and activate a virtual environment
python -m venv .venv
# Windows (PowerShell):
.venv\Scripts\Activate.ps1
# macOS / Linux:
source .venv/bin/activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Provide your API key (the SDK reads ANTHROPIC_API_KEY)
# Windows (PowerShell):
$env:ANTHROPIC_API_KEY = "sk-ant-..."
# macOS / Linux:
export ANTHROPIC_API_KEY="sk-ant-..."
```

Do not hard-code the key in source. If you keep it in a `.env` file, load it into your environment yourself (the script does not read `.env`); `.env` is git-ignored.

## Usage

```bash
python sdlc_agents.py
```

The script provisions the agents, environment, and session, then opens a prompt:

```text
You: Write a Python function that validates an email address
[Lead is calling: ...]

You: Review that function for security issues
You: Write unit tests for it
You: exit
```

Type `exit` or `quit` to end the session.

## Notes and limitations

- **Resources are created on every run.** Each launch creates new agents, a new environment, and a new session; nothing is reused or cleaned up. Delete unused resources periodically.
- **Unrestricted networking.** The `sdlc-sandbox` environment is created with `networking: unrestricted`. Tighten this before using it with sensitive code or data.
- **Beta API.** The `client.beta.*` surface and the `multiagent_20261001` / `agent_toolset_20260401` identifiers may change. Pin your SDK version accordingly.
- **No error handling or retries** are implemented in the CLI loop.
