# Innov8 Reply Webhook Receiver

Receives `reply_received` and other lead events from Instantly.ai and posts
formatted notifications to the Innov8 Discord channel in real time.

## What It Does

- Listens at `POST /webhook/instantly` for Instantly.ai webhook events
- Formats each reply into a rich Discord embed with lead email, campaign name,
  reply preview, AI interest score, and a direct Unibox link
- Notifies on: `reply_received`, `lead_interested`, `lead_not_interested`,
  `lead_neutral`, `email_bounced`, `lead_unsubscribed`
- Silently ignores warmup noise and other non-actionable events

## Deploy to Render.com (Free — Always On)

### Step 1 — Push to GitHub

```bash
cd innov8-reply-webhook
git init
git add .
git commit -m "Initial commit"
# Create a new repo on github.com, then:
git remote add origin https://github.com/YOUR_USERNAME/innov8-reply-webhook.git
git push -u origin main
```

### Step 2 — Deploy on Render

1. Go to [render.com](https://render.com) and sign up / log in (free)
2. Click **New → Web Service**
3. Connect your GitHub account and select the `innov8-reply-webhook` repo
4. Render auto-detects the `render.yaml` — click **Apply**
5. Under **Environment Variables**, add:
   - `DISCORD_WEBHOOK_URL` = your Discord webhook URL
   - `WEBHOOK_SECRET` = leave blank (or set a secret string for extra security)
6. Click **Deploy**

Your public webhook URL will be:
```
https://innov8-reply-webhook.onrender.com/webhook/instantly
```

### Step 3 — Register in Instantly.ai

1. Log into [app.instantly.ai](https://app.instantly.ai)
2. Go to **Settings → Integrations → Webhooks**
3. Click **Add Webhook**
4. Paste your Render URL: `https://innov8-reply-webhook.onrender.com/webhook/instantly`
5. Select events: **reply_received**, **lead_interested**, **lead_not_interested**,
   **lead_neutral**, **email_bounced**, **lead_unsubscribed**
6. Save

That's it. Every reply now hits Discord within seconds.

## Environment Variables

| Variable | Required | Description |
|---|---|---|
| `DISCORD_WEBHOOK_URL` | Yes | Discord webhook URL for the target channel |
| `WEBHOOK_SECRET` | No | HMAC secret for request signature validation |
| `PORT` | Auto | Set automatically by Render |

## Local Testing

```bash
pip install -r requirements.txt
export DISCORD_WEBHOOK_URL="https://discord.com/api/webhooks/..."
python app.py
# In another terminal:
curl -X POST http://localhost:5000/webhook/instantly \
  -H "Content-Type: application/json" \
  -d '{"event_type":"reply_received","campaign_name":"HOT Leads — Brokers Q2","lead_email":"test@example.com","email_account":"contact@innov8healthco.com","reply_subject":"Re: Zero-cost benefits","reply_text_snippet":"This looks interesting, can we schedule a call?","unibox_url":"https://app.instantly.ai/app/unibox","ai_interest_value":0.85}'
```
