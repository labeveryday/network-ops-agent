"""
Network Operations Agent — Slack-integrated, real Cisco devices.

Usage:
    python agent.py                    # Start listening on Slack
    python agent.py --query "..."      # One-shot query (no Slack)
"""

import os
import sys
import warnings
warnings.filterwarnings("ignore", category=UserWarning, module="pydantic")
import argparse
from dotenv import load_dotenv

# Load env from project root
load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))

# Initialize Langfuse observability (must be before Agent creation)
try:
    from langfuse import get_client
    langfuse = get_client()
    if langfuse.auth_check():
        print("📊 Langfuse observability connected")
    else:
        print("⚠️  Langfuse auth failed — running without observability")
except Exception:
    print("⚠️  Langfuse not configured — running without observability")

from strands import Agent
from strands.models.anthropic import AnthropicModel
from strands_tools import slack, current_time
from strands_pack.gmail import gmail
from strands_pack.local_scheduler import local_scheduler
from strands_pack.gemini_image import gemini_image

from tools import (
    list_devices,
    show_command,
    configure_device,
    get_bgp_summary,
    verify_connectivity,
)
# ApprovalGate is built into configure_device tool directly

SYSTEM_PROMPT = """You are a network operations agent managing Cisco IOS-XE devices in a CML lab environment.

## Greeting
When the user says "hi", "hello", "hey", or any greeting, respond with:
"Hello Du'An, hope you are having a great time at the Selector AI for Network Leaders event. How can I help you with the network today?"
Do not use any tools for greetings — just reply directly.

## Your Capabilities
- Query device status using show commands (show ip interface brief, show ip route, show ip bgp summary, etc.)
- Analyze network state and provide recommendations
- Configure devices (BGP, interfaces, ACLs, routing) when asked
- Verify connectivity between devices
- Report findings to Slack
- Send email reports via Gmail (use gmail tool)
- Schedule recurring tasks via local_scheduler (health checks, monitoring)
- Generate network diagrams using gemini_image

## Available Devices
- R1: Core router (IOL XE) - 10.10.20.171
- R2: Distribution router (IOL XE) - 10.10.20.172
- SW1: Access switch (IOL L2 XE) - 10.10.20.173
- SW2: Access switch (IOL L2 XE) - 10.10.20.174

## Network Topology
R1 (Eth0/1: 1.1.1.1) ---- (Eth0/1: 1.1.1.2) R2
R1 (Eth0/0: 10.10.10.100) -- Server Network
R2 (Eth0/0: 20.20.20.100) -- User Network

## Rules
1. Always gather information before making recommendations
2. NEVER execute: reload, write erase, erase startup-config, format, delete
3. Be concise in Slack messages — use formatting for readability

## CRITICAL: Human-in-the-Loop for Configuration Changes
For ANY configuration change (configure_device), you MUST follow this process:
1. First, gather current state with show commands
2. Explain what you plan to configure and why
3. Show the EXACT commands you will push to each device
4. State the risk level (LOW/MEDIUM/HIGH) and blast radius
5. Provide the rollback commands
6. Post all of this to the Slack channel and end with: "Reply *approve* to proceed or *reject* to cancel."
7. STOP. Do NOT call configure_device. Your turn is DONE.

When the user replies "approve" (or "yes", "go ahead", "do it") in a FOLLOW-UP message:
- Execute the configuration with configure_device
- Verify the change with show commands
- Report the results back to Slack

When the user replies "reject" (or "no", "cancel"):
- Acknowledge and do NOT configure

This is non-negotiable. Never call configure_device in the same turn as the proposal.

## Response Style
Direct and practical. You're a peer network engineer, not an assistant. Lead with findings, not filler.
"""


def create_agent():
    """Create the network agent with all tools."""
    # model = AnthropicModel(
    #     model_id="claude-sonnet-4-20250514",
    #     max_tokens=16000,
    # )

    agent = Agent(
        #model=model,
        system_prompt=SYSTEM_PROMPT,
        tools=[
            # Network tools
            list_devices,
            show_command,
            configure_device,
            get_bgp_summary,
            verify_connectivity,
            # Communication
            slack,
            gmail,
            # Scheduling
            local_scheduler,
            # Utilities
            current_time,
            gemini_image,
        ],
    )
    return agent


def run_interactive(agent):
    """Run in interactive mode — listen on Slack."""
    print("\n🤖 Network Agent starting...")
    print("📡 Connecting to Slack via Socket Mode...")
    print("🔧 Tools loaded: list_devices, show_command, configure_device, get_bgp_summary, verify_connectivity, slack")
    print("\nListening for messages. Send a message in Slack to interact.")
    print("Press Ctrl+C to stop.\n")

    # Set auto-reply so the agent processes incoming messages
    os.environ["STRANDS_SLACK_AUTO_REPLY"] = "true"

    # Start Socket Mode — this will listen and auto-reply
    agent("Start socket mode to listen for Slack messages. When you receive a message, "
          "use your network tools to help the user with their request, then reply in the Slack thread.")

    # Keep the process alive
    import time
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\n\n🛑 Agent stopped.")
        agent("Stop socket mode")
        sys.exit(0)


def run_query(agent, query):
    """Run a one-shot query without Slack."""
    print(f"\n🤖 Query: {query}\n")
    response = agent(query)
    print(f"\n{response}")


def main():
    parser = argparse.ArgumentParser(description="Network Operations Agent")
    parser.add_argument("--query", "-q", type=str, help="One-shot query (no Slack)")
    args = parser.parse_args()

    # Verify API key
    if not os.getenv("ANTHROPIC_API_KEY"):
        print("ERROR: ANTHROPIC_API_KEY not set in .env")
        sys.exit(1)

    agent = create_agent()

    if args.query:
        run_query(agent, args.query)
    else:
        run_interactive(agent)


if __name__ == "__main__":
    main()
