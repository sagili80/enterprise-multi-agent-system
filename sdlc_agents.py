from anthropic import Anthropic

# Paste your API key between the quotes below
client = Anthropic()


print("1. Creating specialist agents...")

coder = client.beta.agents.create(
    name="coding_agent",
    model="claude-sonnet-4-6",
    description="Writes clean, production-ready code in any language (Python, Java, JS, etc.).",
    system="You are a senior software engineer. Write clean, well-documented code in the language requested.",
    tools=[{"type": "agent_toolset_20260401"}],
)

reviewer = client.beta.agents.create(
    name="reviewer_agent",
    model="claude-sonnet-4-6",
    description="Reviews code for bugs, security flaws, and improvements.",
    system="You are a strict code reviewer. Find bugs, security issues, and improvements.",
    tools=[{"type": "agent_toolset_20260401"}],
)

tester = client.beta.agents.create(
    name="testing_agent",
    model="claude-sonnet-4-6",
    description="Writes and runs unit tests and edge-case tests.",
    system="You are a QA engineer. Write thorough unit tests and verify they pass.",
    tools=[{"type": "agent_toolset_20260401"}],
)

print("2. Creating SDLC Lead coordinator...")

sdlc_lead = client.beta.agents.create(
    name="sdlc_lead",
    model="claude-opus-4-6",
    system=(
        "You are an SDLC Lead. Route user prompts to the right specialist:\n"
        "- Use coding_agent to write or edit code.\n"
        "- Use reviewer_agent to review code.\n"
        "- Use testing_agent to write or run tests.\n"
        "Tell the user which specialist agent you are calling before delegating."
    ),
    tools=[{"type": "agent_toolset_20260401"}],
    multiagent={
        "type": "multiagent_20261001",
        "subagents": {
            "type": "enabled",
            "predefined_agents": [
                {"type": "agent", "id": coder.id},
                {"type": "agent", "id": reviewer.id},
                {"type": "agent", "id": tester.id},
            ],
        },
    },
)

print("3. Starting cloud environment and session...")

env = client.beta.environments.create(
    name="sdlc-sandbox",
    config={"type": "cloud", "networking": {"type": "unrestricted"}},
)

session = client.beta.sessions.create(
    agent=sdlc_lead.id,
    environment_id=env.id,
    title="Interactive SDLC Session",
)

print("\n" + "=" * 55)
print("SDLC Multi-Agent System Ready! Type 'exit' to quit.")
print("=" * 55)

# --- DYNAMIC USER INPUT LOOP ---
while True:
    user_prompt = input("\nYou: ").strip()

    if not user_prompt:
        continue
    if user_prompt.lower() in ["exit", "quit"]:
        print("Goodbye!")
        break

    # Send whatever the user typed to the SDLC Lead
    client.beta.sessions.events.send(
        session.id,
        events=[
            {
                "type": "user.message",
                "content": [{"type": "text", "text": user_prompt}],
            }
        ],
    )

    # Stream the response back
    with client.beta.sessions.events.stream(session.id) as stream:
        for event in stream:
            if event.type == "agent.message":
                for block in event.content:
                    if hasattr(block, "text"):
                        print(block.text, end="", flush=True)
                print()

            elif event.type == "agent.tool_use":
                print(f"\n[Lead is calling: {event.name}...]\n")

            elif event.type == "session.status_idle":
                status = getattr(event, "stop_reason", None)
                if status and getattr(status, "type", "") == "wait_for_subagents":
                    continue
                break
