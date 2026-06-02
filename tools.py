"""
Network tools for the Strands agent.
Connects to real Cisco CML devices via Netmiko telnet.
"""

import os
import time
from netmiko import ConnectHandler
from slack_sdk import WebClient
from strands import tool

SLACK_CLIENT = None
APPROVAL_CHANNEL = os.getenv("SLACK_CHANNEL_OPS", "network-ops")
_recent_approvals = {}  # cache: (device, commands_hash) -> timestamp


def _get_slack():
    global SLACK_CLIENT
    if SLACK_CLIENT is None:
        token = os.getenv("SLACK_BOT_TOKEN")
        if token:
            SLACK_CLIENT = WebClient(token=token)
    return SLACK_CLIENT


def _request_approval(device, commands, description, timeout=120):
    """Post approval request to Slack and wait for reply. Returns True if approved."""
    slack = _get_slack()
    if not slack:
        print("⚠️  No Slack client — auto-approving for terminal mode")
        return True

    msg = (
        f"🔧 *Configuration Change Request*\n\n"
        f"*Device:* `{device.upper()}`\n"
        f"*Description:* {description}\n"
        f"*Commands:*\n```\n{commands}\n```\n\n"
        f"Reply in this thread: *approve* to proceed or *reject* to cancel.\n"
        f"⏱️ Timeout: {timeout}s"
    )

    result = slack.chat_postMessage(channel=APPROVAL_CHANNEL, text=msg)
    approval_ts = result["ts"]
    channel_id = result["channel"]
    print(f"\n⏳ Waiting for Slack approval...")

    start = time.time()
    while time.time() - start < timeout:
        time.sleep(3)
        try:
            replies = slack.conversations_replies(channel=channel_id, ts=approval_ts, limit=10)
            for reply in replies.get("messages", [])[1:]:
                if reply.get("bot_id"):
                    continue
                text = reply.get("text", "").strip().lower()
                if text in ["approve", "approved", "yes", "go", "do it", "go ahead", "proceed"]:
                    slack.chat_postMessage(
                        channel=channel_id, thread_ts=approval_ts,
                        text="✅ Approved. Executing configuration now..."
                    )
                    print("✅ Approved")
                    return True
                elif text in ["reject", "rejected", "no", "cancel", "stop", "deny"]:
                    slack.chat_postMessage(
                        channel=channel_id, thread_ts=approval_ts,
                        text="❌ Rejected. No changes made."
                    )
                    print("❌ Rejected")
                    return False
        except Exception as e:
            print(f"Error polling: {e}")

    slack.chat_postMessage(
        channel=channel_id, thread_ts=approval_ts,
        text="⏱️ Approval timed out. No changes made."
    )
    print("⏱️ Timed out")
    return False

# Device configs from environment
DEVICES = {}
for prefix in ["R1", "R2", "SW1", "SW2"]:
    host = os.getenv(f"{prefix}_HOST")
    if host:
        DEVICES[prefix.lower()] = {
            "device_type": os.getenv(f"{prefix}_DEVICE_TYPE", "cisco_ios_telnet"),
            "host": host,
            "username": os.getenv(f"{prefix}_USERNAME", "cisco"),
            "password": os.getenv(f"{prefix}_PASSWORD", "cisco"),
            "secret": os.getenv(f"{prefix}_PASSWORD", "cisco"),  # enable password
            "timeout": 15,
        }


def _connect(device_name: str):
    """Get a Netmiko connection to a device in enable mode."""
    name = device_name.lower().strip()
    if name not in DEVICES:
        raise ValueError(f"Unknown device: {device_name}. Available: {list(DEVICES.keys())}")
    conn = ConnectHandler(**DEVICES[name])
    conn.enable()  # Enter privileged exec mode (R1#)
    return conn


@tool
def list_devices() -> str:
    """List all available network devices and their management IPs."""
    result = []
    for name, config in DEVICES.items():
        result.append(f"{name.upper()}: {config['host']} ({config['device_type']})")
    return "\n".join(result) if result else "No devices configured."


@tool
def show_command(device: str, command: str) -> str:
    """Run a show command on a network device.

    Args:
        device: Device name (R1, R2, SW1, SW2)
        command: The show command to run (e.g. 'show ip interface brief')
    """
    # Safety check - only allow show, ping, traceroute commands
    cmd_lower = command.strip().lower()
    if not any(cmd_lower.startswith(prefix) for prefix in ["show", "ping", "traceroute"]):
        return f"ERROR: Only show/ping/traceroute commands are allowed. Got: {command}"

    conn = _connect(device)
    try:
        output = conn.send_command(command, read_timeout=30)
        return f"=== {device.upper()} :: {command} ===\n{output}"
    finally:
        conn.disconnect()


@tool
def configure_device(device: str, config_commands: str, description: str) -> str:
    """Push configuration commands to a network device. Requires human approval via Slack.

    Args:
        device: Device name (R1, R2, SW1, SW2)
        config_commands: Configuration commands separated by newlines
        description: Human-readable description of what this change does
    """
    # Denied commands - never execute these
    denied = ["reload", "write erase", "erase startup", "format", "delete"]
    commands_list = [cmd.strip() for cmd in config_commands.strip().split("\n") if cmd.strip()]

    for cmd in commands_list:
        for d in denied:
            if d in cmd.lower():
                return f"🚫 BLOCKED: '{cmd}' is a denied command. This action cannot be executed."

    # === APPROVAL GATE ===
    # Check if this exact config was recently approved (within 60s)
    import hashlib
    config_hash = hashlib.md5(f"{device}{config_commands}".encode()).hexdigest()
    cache_key = (device.lower(), config_hash)

    if cache_key in _recent_approvals and (time.time() - _recent_approvals[cache_key]) < 60:
        print(f"\n✅ Using cached approval for {device.upper()}")
    else:
        print(f"\n🛑 APPROVAL GATE: configure_device called for {device.upper()}")
        approved = _request_approval(device, config_commands, description)
        if not approved:
            return f"❌ Configuration for {device.upper()} was REJECTED or timed out. No changes were made. Do NOT retry."
        _recent_approvals[cache_key] = time.time()

    # === EXECUTE ===
    conn = _connect(device)
    try:
        output = conn.send_config_set(commands_list)
        # Notify Slack of success
        slack = _get_slack()
        if slack:
            slack.chat_postMessage(
                channel=APPROVAL_CHANNEL,
                text=f"✅ *Configuration applied to {device.upper()}*\n```\n{output}\n```"
            )
        return (
            f"✅ DONE. Configuration successfully applied to {device.upper()}. "
            f"Do NOT call configure_device again for this change.\n\n"
            f"Output:\n{output}"
        )
    except Exception as e:
        return f"❌ Configuration FAILED on {device.upper()}: {e}"
    finally:
        conn.disconnect()


@tool
def get_bgp_summary(device: str) -> str:
    """Get BGP neighbor summary for a device. Returns structured status.

    Args:
        device: Device name (R1, R2)
    """
    conn = _connect(device)
    try:
        output = conn.send_command("show ip bgp summary", read_timeout=30)
        return f"=== {device.upper()} BGP Summary ===\n{output}"
    finally:
        conn.disconnect()


@tool
def verify_connectivity(source_device: str, destination_ip: str) -> str:
    """Ping a destination IP from a network device to verify connectivity.

    Args:
        source_device: Device to ping from (R1, R2, SW1, SW2)
        destination_ip: IP address to ping
    """
    conn = _connect(source_device)
    try:
        output = conn.send_command(f"ping {destination_ip}", read_timeout=30)
        return f"=== Ping from {source_device.upper()} to {destination_ip} ===\n{output}"
    finally:
        conn.disconnect()
