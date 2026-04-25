#!/usr/bin/env python3
"""
Innov8 Healthcare — Instantly.ai Reply Webhook Receiver
--------------------------------------------------------
Receives webhook events from Instantly.ai and posts formatted
reply notifications to the Innov8 Discord #campaign-replies channel.

Environment variables required:
  DISCORD_WEBHOOK_URL   — Discord webhook URL for reply notifications
  WEBHOOK_SECRET        — Optional shared secret for request validation
"""

import os
import hmac
import hashlib
import logging
from datetime import datetime, timezone

import requests
from flask import Flask, request, jsonify

# ── Logging ───────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
log = logging.getLogger(__name__)

# ── Config ────────────────────────────────────────────────────────────────────
DISCORD_WEBHOOK_URL = os.environ.get("DISCORD_WEBHOOK_URL", "")
WEBHOOK_SECRET      = os.environ.get("WEBHOOK_SECRET", "")   # optional

app = Flask(__name__)

# ── Helpers ───────────────────────────────────────────────────────────────────

def verify_signature(payload: bytes, signature: str) -> bool:
    """Validate HMAC-SHA256 signature if a secret is configured."""
    if not WEBHOOK_SECRET:
        return True  # no secret configured — skip validation
    expected = hmac.new(
        WEBHOOK_SECRET.encode(), payload, hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(expected, signature or "")


def interest_label(ai_value) -> str:
    """Convert Instantly's ai_interest_value (0–1) to a human label."""
    try:
        v = float(ai_value)
    except (TypeError, ValueError):
        return ""
    if v >= 0.75:
        return "🔥 HIGH INTEREST"
    if v >= 0.4:
        return "🟡 MODERATE INTEREST"
    return "🔵 LOW / NEUTRAL"


def build_discord_payload(data: dict) -> dict:
    """Build a rich Discord embed from an Instantly webhook payload."""
    event_type    = data.get("event_type", "unknown")
    campaign_name = data.get("campaign_name", "Unknown Campaign")
    lead_email    = data.get("lead_email", "unknown@unknown.com")
    email_account = data.get("email_account", "")
    unibox_url    = data.get("unibox_url", "")
    reply_subject = data.get("reply_subject", "(no subject)")
    reply_snippet = data.get("reply_text_snippet") or data.get("reply_text", "")[:300]
    ai_interest   = data.get("ai_interest_value", None)
    timestamp     = data.get("timestamp", datetime.now(timezone.utc).isoformat())

    # Truncate snippet cleanly
    if reply_snippet and len(reply_snippet) > 280:
        reply_snippet = reply_snippet[:280].rsplit(" ", 1)[0] + "…"

    # Event-specific title and color
    event_map = {
        "reply_received":      ("📬 New Reply Received",        0x00C853),  # green
        "auto_reply_received": ("🤖 Auto-Reply Received",       0x757575),  # grey
        "lead_interested":     ("⭐ Lead Marked Interested",    0xFFD600),  # yellow
        "lead_not_interested": ("❌ Lead Not Interested",       0xD50000),  # red
        "lead_neutral":        ("➖ Lead Marked Neutral",       0x2196F3),  # blue
        "email_bounced":       ("⚠️ Email Bounced",             0xFF6D00),  # orange
        "lead_unsubscribed":   ("🚫 Lead Unsubscribed",         0x9E9E9E),  # grey
    }
    title, color = event_map.get(event_type, (f"📡 Event: {event_type}", 0x607D8B))

    # Build fields
    fields = [
        {"name": "Campaign",      "value": campaign_name,  "inline": False},
        {"name": "Lead",          "value": lead_email,     "inline": True},
        {"name": "Sending From",  "value": email_account or "—", "inline": True},
    ]

    if reply_subject:
        fields.append({"name": "Subject", "value": reply_subject, "inline": False})

    if reply_snippet:
        fields.append({"name": "Preview", "value": f"> {reply_snippet}", "inline": False})

    if ai_interest is not None:
        label = interest_label(ai_interest)
        if label:
            fields.append({"name": "AI Interest Score", "value": label, "inline": True})

    # Footer with unibox link
    description = ""
    if unibox_url:
        description = f"[**→ View full conversation in Unibox**]({unibox_url})"

    embed = {
        "title":       title,
        "description": description,
        "color":       color,
        "fields":      fields,
        "footer":      {"text": "Innov8 Healthcare · Instantly.ai"},
        "timestamp":   timestamp,
    }

    return {"embeds": [embed]}


def post_to_discord(payload: dict) -> bool:
    """Send the embed to Discord. Returns True on success."""
    if not DISCORD_WEBHOOK_URL:
        log.error("DISCORD_WEBHOOK_URL is not set — cannot post to Discord.")
        return False
    try:
        r = requests.post(DISCORD_WEBHOOK_URL, json=payload, timeout=10)
        if r.status_code in (200, 204):
            log.info("Discord notification sent (HTTP %s)", r.status_code)
            return True
        log.warning("Discord returned HTTP %s: %s", r.status_code, r.text[:200])
        return False
    except Exception as exc:
        log.error("Discord post failed: %s", exc)
        return False


# ── Routes ────────────────────────────────────────────────────────────────────

@app.route("/health", methods=["GET"])
def health():
    """Simple health check for Render uptime monitoring."""
    return jsonify({"status": "ok", "service": "innov8-reply-webhook"}), 200


@app.route("/webhook/instantly", methods=["POST"])
def instantly_webhook():
    """
    Main webhook endpoint.
    Register this URL in Instantly.ai → Settings → Integrations → Webhooks.
    """
    raw_body  = request.get_data()
    signature = request.headers.get("X-Webhook-Signature", "")

    # Signature check (only enforced if WEBHOOK_SECRET is set)
    if WEBHOOK_SECRET and not verify_signature(raw_body, signature):
        log.warning("Invalid webhook signature — rejecting request.")
        return jsonify({"error": "invalid signature"}), 401

    data = request.get_json(silent=True)
    if not data:
        log.warning("Received empty or non-JSON body.")
        return jsonify({"error": "invalid payload"}), 400

    event_type = data.get("event_type", "unknown")
    lead_email = data.get("lead_email", "?")
    log.info("Event received: %s  lead=%s", event_type, lead_email)

    # Only notify on meaningful events (skip warmup noise)
    NOTIFY_EVENTS = {
        "reply_received",
        "lead_interested",
        "lead_not_interested",
        "lead_neutral",
        "email_bounced",
        "lead_unsubscribed",
    }

    if event_type in NOTIFY_EVENTS:
        discord_payload = build_discord_payload(data)
        post_to_discord(discord_payload)
    else:
        log.info("Event type '%s' not in notify list — skipped.", event_type)

    # Always return 200 to Instantly so it doesn't retry
    return jsonify({"received": True, "event_type": event_type}), 200


# ── Entry point ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    log.info("Starting Innov8 reply webhook server on port %s", port)
    app.run(host="0.0.0.0", port=port)
