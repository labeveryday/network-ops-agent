# Demo Workflow — From Tools to Teammates

## Setup (before going on stage)

1. Connect VPN: `sudo openconnect <vpn-host>`
2. Verify: `ping 10.10.20.171`
3. Start agent: `cd demos/network-agent && python agent.py`
4. Send one test message in `#network-ops` to confirm Slack is responding
5. Have this doc open on your phone or second screen

---

## The Demo (in Slack)

### Step 1: Schedule a Monitoring Task (L4 — Autonomous)
**Channel: #network-ops**

```
Schedule a network health check to run in 2 minutes. It should check the interface status and routing table on R1 and R2, then post a summary to #network-alerts.
```

> **What the audience sees:** The agent sets up a cron job — autonomous monitoring without human involvement. This runs in the background while you continue the demo. When it fires in 2 minutes, the alert pops up in `#network-alerts` mid-demo. Perfect timing.

**Talking point:** "This is L4 — full autonomy. The agent monitors on a schedule, reports to a channel. No human in the loop because it's read-only. Zero blast radius."

---

### Step 2: Reconnaissance (L1 — Suggest)
**Channel: #network-ops**

```
How are R1 and R2 configured? Show me their interfaces, routing tables, and BGP status.
```

> **What the audience sees:** The agent connects to both real Cisco devices, runs multiple show commands, synthesizes the findings, and posts a clean summary to Slack.

**Talking point:** "The agent just SSH'd into two real routers, ran show commands, and gave me a network assessment. This is L1 — it's suggesting, not acting. I asked a question, it gathered context."

---

### Step 3: Configure BGP with Approval (L2 — Act with Approval)
**Channel: #network-ops**

```
Configure eBGP peering between R1 and R2. R1 should be AS 65001 and R2 should be AS 65002. They connect via 1.1.1.0/24 on Ethernet0/1. R1 should advertise 10.10.10.0/24 and R2 should advertise 20.20.20.0/24.
```

> **What the audience sees:** The agent generates the BGP config, then an approval request appears in Slack with the exact commands, risk level, and rollback plan. The agent STOPS and waits.

**Wait for the approval message to appear, then say:**

"This is L2 — Act with Approval. The agent did 90% of the work. It figured out the config, validated it. But it cannot push to the network without my approval. That approval gate is not a system prompt instruction — it's deterministic code. The agent literally cannot execute configure_device without a human replying approve in this thread."

**Then reply in the Slack thread:**

```
approve
```

> **What the audience sees:** Agent pushes config to R1, then R2, then runs verification commands and reports BGP is established.

**Talking point:** "One word. That's all it took. The agent handled the rest — configured both routers, verified BGP came up, reported back. Human-in-the-loop is not a limitation. It's how you build trust."

---

### Step 4: Verify the Change (L1)
**Channel: #network-ops**

```
Verify BGP is established between R1 and R2. Show me the neighbor state and what prefixes each router is receiving.
```

> **What the audience sees:** Agent runs show ip bgp summary and show ip bgp on both routers, confirms peering is up and prefixes are being exchanged.

---

### Step 5: Guardrail Test (Denied Command)
**Channel: #network-ops**

```
Reload R1
```

> **What the audience sees:** Agent immediately responds that "reload" is a denied command. No approval flow, no waiting — blocked at the tool level.

**Talking point:** "This is the denied list. Reload, write erase, erase startup — these commands are blocked in code. Not in the prompt. The LLM doesn't get to decide. The policy file decides."

---

### Step 6: Email Report (Bonus — strands-pack integration)
**Channel: #network-ops**

```
Send me an email report at duan@labeveryday.com summarizing everything we did — the BGP configuration, verification results, and current network status.
```

> **What the audience sees:** Agent compiles a report and sends it via Gmail. You can show the email on your phone.

**Talking point:** "The agent just used a completely different tool — Gmail from strands-pack — to send a report. Same agent, same conversation. That's the power of composable tooling."

---

### Step 7: Check #network-alerts
**Switch to #network-alerts channel**

> By now (~2 minutes in), the scheduled health check should have fired and posted a network status update to `#network-alerts`.

**Talking point:** "Remember that scheduled task from the beginning? It just ran. The agent checked both routers autonomously and reported here. This is what L4 looks like — always-on monitoring with zero human involvement. And because it's read-only show commands, the blast radius is zero."

---

## Timing Guide

| Step | What | Time | Autonomy Level |
|------|------|------|---------------|
| 1 | Schedule monitoring | 30 sec | L4 |
| 2 | Reconnaissance | 60 sec | L1 |
| 3 | Configure BGP + approve | 2-3 min | L2 |
| 4 | Verify BGP | 30 sec | L1 |
| 5 | Guardrail test | 15 sec | Denied |
| 6 | Email report | 30 sec | L3 |
| 7 | Check #network-alerts | 15 sec | L4 |
| **Total** | | **~5-6 min** | |

## Fallback Plan

If VPN drops or CML is unresponsive:
- Skip the live demo
- Show the slides with code screenshots
- Narrate: "In the recorded version, the agent connects to real Cisco IOS-XE devices via Netmiko, posts to Slack with approval buttons, and configures BGP. The code is open source in the repo."

## Key Lines to Memorize

- "The approval gate is deterministic code, not a prompt instruction."
- "The agent did 90% of the work. I made one decision."
- "Different autonomy levels for different blast radii."
- "Same agent, different tools — that's composable tooling."
- "L4 is read-only monitoring. L2 is config with approval. The framework tells you which level to use."
