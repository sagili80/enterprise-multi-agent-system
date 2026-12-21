from anthropic import Anthropic

# The SDK reads ANTHROPIC_API_KEY from the environment. Do not paste keys here.
client = Anthropic()


def create_sdlc_lead(client=client):
    """Create the three specialists and the coordinator that delegates to them."""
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

    return client.beta.agents.create(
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


def create_environment(client=client):
    return client.beta.environments.create(
        name="sdlc-sandbox",
        config={"type": "cloud", "networking": {"type": "unrestricted"}},
    )


def create_session(lead_id, environment_id, client=client):
    return client.beta.sessions.create(
        agent=lead_id,
        environment_id=environment_id,
        title="Interactive SDLC Session",
    )


def run_turn(session_id, user_prompt, client=client):
    """Send one prompt to the SDLC Lead and print the response as it streams."""
    # Open the stream before sending: it does not replay events that came earlier.
    with client.beta.sessions.events.stream(session_id) as stream:
        client.beta.sessions.events.send(
            session_id,
            events=[
                {
                    "type": "user.message",
                    "content": [{"type": "text", "text": user_prompt}],
                }
            ],
        )

        open_runs = set()  # dynamic workflow runs that have not ended yet
        for event in stream:
            if event.type == "agent.message":
                for block in event.content:
                    if hasattr(block, "text"):
                        print(block.text, end="", flush=True)
                print()

            elif event.type == "agent.tool_use":
                print(f"\n[Lead is calling: {event.name}...]\n")

            elif event.type == "workflow_run.created":
                open_runs.add(event.workflow_run_id)

            elif event.type == "workflow_run.status_ended":
                open_runs.discard(event.workflow_run_id)

            elif event.type == "session.status_terminated":
                print("\n[The session was terminated.]")
                break

            elif event.type == "session.status_idle":
                reason = event.stop_reason.type
                if reason != "end_turn":
                    print(f"\n[The run stopped early: {reason}]")
                    break
                if not open_runs:
                    break


def main():
    """Interactive command-line chat with the SDLC Lead."""
    sdlc_lead = create_sdlc_lead()

    print("3. Starting cloud environment and session...")

    env = create_environment()
    session = create_session(sdlc_lead.id, env.id)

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

        run_turn(session.id, user_prompt)


if __name__ == "__main__":
    main()
