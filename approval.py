"""
Human-in-the-loop approval gate using Strands hooks.

Uses BeforeToolCallEvent to block configure_device until
a human approves via Slack. Deterministic — not prompt-based.
"""

import os
import time
import threading
from slack_sdk import WebClient
from strands.hooks import HookProvider, HookRegistry
from strands.hooks.events import BeforeToolCallEvent

SLACK_TOKEN = os.getenv("SLACK_BOT_TOKEN")
APPROVAL_CHANNEL = os.getenv("SLACK_CHANNEL_OPS", "network-ops")
APPROVAL_TIMEOUT = 120  # seconds to wait for approval


class ApprovalGate(HookProvider):
    """Blocks configure_device until human approves in Slack."""

    def __init__(self):
        self.slack = WebClient(token=SLACK_TOKEN) if SLACK_TOKEN else None
        self._pending_approval = None  # thread_ts of approval message
        self._approved = threading.Event()
        self._rejected = threading.Event()

    def register_hooks(self, registry: HookRegistry) -> None:
        registry.add_callback(BeforeToolCallEvent, self.require_approval)

    def require_approval(self, event: BeforeToolCallEvent) -> None:
        """Block configure_device and ask for Slack approval."""
        tool_name = event.tool_use["name"]
        print(f"\n🔒 Hook fired for tool: {tool_name}")

        # Only gate configure_device
        if tool_name != "configure_device":
            return

        print("🛑 APPROVAL GATE: configure_device intercepted — requesting Slack approval")

        if not self.slack:
            event.cancel_tool = "Slack not configured — cannot request approval."
            return

        # Extract the config details from tool input
        tool_input = event.tool_use.get("input", {})
        device = tool_input.get("device", "unknown")
        commands = tool_input.get("config_commands", "")
        description = tool_input.get("description", "Configuration change")

        # Post approval request to Slack
        approval_msg = (
            f"*🔧 Configuration Change Request*\n\n"
            f"*Device:* `{device.upper()}`\n"
            f"*Description:* {description}\n"
            f"*Commands:*\n```\n{commands}\n```\n\n"
            f"Reply in this thread: *approve* to proceed or *reject* to cancel.\n"
            f"⏱️ Timeout: {APPROVAL_TIMEOUT} seconds"
        )

        try:
            result = self.slack.chat_postMessage(
                channel=APPROVAL_CHANNEL,
                text=approval_msg,
            )
            approval_ts = result["ts"]
            channel_id = result["channel"]
            print(f"\n⏳ Waiting for Slack approval (thread: {approval_ts})...")

        except Exception as e:
            event.cancel_tool = f"Failed to post approval request: {e}"
            return

        # Poll for reply in the thread
        approved = self._wait_for_approval(channel_id, approval_ts)

        if approved:
            print("✅ Approved — executing configuration")
            # Don't cancel — let the tool execute
            return
        else:
            event.cancel_tool = "❌ Configuration rejected by human or timed out."
            print("❌ Rejected or timed out")
            self.slack.chat_postMessage(
                channel=channel_id,
                thread_ts=approval_ts,
                text="❌ Configuration change was rejected or timed out. No changes made.",
            )

    def _wait_for_approval(self, channel_id: str, message_ts: str) -> bool:
        """Poll Slack thread for approve/reject reply."""
        start = time.time()

        while time.time() - start < APPROVAL_TIMEOUT:
            time.sleep(3)  # Poll every 3 seconds

            try:
                replies = self.slack.conversations_replies(
                    channel=channel_id,
                    ts=message_ts,
                    limit=10,
                )
                messages = replies.get("messages", [])

                # Skip first message (our approval request)
                for msg in messages[1:]:
                    text = msg.get("text", "").strip().lower()
                    # Skip bot messages
                    if msg.get("bot_id"):
                        continue

                    if text in ["approve", "approved", "yes", "go", "do it", "go ahead", "proceed"]:
                        self.slack.chat_postMessage(
                            channel=channel_id,
                            thread_ts=message_ts,
                            text="✅ Approved. Executing configuration now...",
                        )
                        return True
                    elif text in ["reject", "rejected", "no", "cancel", "stop", "deny"]:
                        return False

            except Exception as e:
                print(f"Error polling Slack: {e}")

        return False  # Timeout
