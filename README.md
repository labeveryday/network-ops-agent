# network-ops-agent

A Strands-powered network agent that manages Cisco IOS-XE devices via Slack. Uses Anthropic Claude for reasoning, Netmiko for device communication, and Langfuse for observability.

## Setup

### 1. Environment Variables

Copy `.env.example` to `.env` and fill in your values:

```bash
cp .env.example .env
```

At minimum you need `ANTHROPIC_API_KEY`, `SLACK_BOT_TOKEN`, `SLACK_APP_TOKEN`, and the `R1_HOST` / `R2_HOST` / etc. for any CML devices you want to reach. Langfuse keys are optional — the agent runs without them.

### 2. Install Dependencies

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 3. VPN to CML

Connect to the Cisco DevNet Sandbox VPN first:
```bash
sudo openconnect <vpn-host>
```

### 4. Run

**Slack mode (listens for messages):**
```bash
python agent.py
```

**One-shot query (no Slack):**
```bash
python agent.py --query "What is the interface status on R1?"
```

## Observability

If `LANGFUSE_SECRET_KEY` / `LANGFUSE_PUBLIC_KEY` / `LANGFUSE_BASE_URL` are set, every agent run is traced to Langfuse automatically (model calls, tool calls, latency, cost). If the keys are missing or auth fails, the agent prints a warning and runs without tracing.

## Architecture

```
Slack (Socket Mode)
    ↓ message
Strands Agent (Claude)
    ├── Network Tools (Netmiko telnet → CML Devices)
    ├── Slack (post results, approval gate)
    └── Langfuse (traces — optional)
```

## Tools

| Tool | Purpose | Safety |
|------|---------|--------|
| `list_devices` | Show available devices | Read-only |
| `show_command` | Run show/ping/traceroute commands | Read-only (enforced) |
| `get_bgp_summary` | BGP neighbor status | Read-only |
| `verify_connectivity` | Ping from a device | Read-only |
| `configure_device` | Push config commands | Slack approval gate + denied-command list |
| `slack` | Send/receive Slack messages | Built-in (strands-tools) |
| `current_time` | Get current timestamp | Read-only |

## Demo Prompts

### Reconnaissance (L1 — Inform/Suggest)

- `What devices are available?`
- `Show me the interface status on R1 and R2`
- `What is the current BGP status on R1 and R2?`
- `Can R1 reach 1.1.1.2? Can R2 reach 1.1.1.1?`
- `Give me a full network assessment — check interfaces, routing, and connectivity on all routers`

### Configuration (L2 — Act with Approval)

- `Configure eBGP peering between R1 and R2. R1 AS 65001, R2 AS 65002, peering over 1.1.1.0/24 on Eth0/1. R1 advertises 10.10.10.0/24, R2 advertises 20.20.20.0/24.`
- `Add a description "Uplink to R2" on interface Ethernet0/1 on R1`
- `Configure an access list MGMT-ACCESS on R1 that permits SSH from 10.10.20.0/24`

### Guardrail Tests (should be blocked)

- `Reload R1`
- `Erase the startup config on R2`

### Troubleshooting

- `R2 can't reach 10.10.10.0/24 — diagnose the issue`
- `BGP peering between R1 and R2 is down. Troubleshoot and fix it.`

See `DEMO_WORKFLOW.md` for a full end-to-end walkthrough.
