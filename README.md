# LinkedIn Job Alert System → Telegram

Real-time LinkedIn job monitoring system that sends alerts to Telegram.  
**No login required. No detection risk. Runs 24/7.**

## Quick Start

### 1. Get Telegram Bot Credentials

1. Open Telegram → search `@BotFather`
2. Send `/newbot` → follow prompts → copy the **bot token**
3. Start a chat with your new bot (send any message)
4. Get your **chat_id**: visit `https://api.telegram.org/bot<YOUR_TOKEN>/getUpdates` — find `"chat":{"id":YOUR_CHAT_ID}`

### 2. Configure

Edit `config.json`:

```json
{
  "telegram": {
    "bot_token": "7123456789:AAH...",
    "chat_id": "123456789"
  },
  "search": {
    "keywords": ["Python", "Django", "FastAPI", "Data Engineer"],
    "locations": ["Dubai", "Abu Dhabi"],
    "check_interval_minutes": 12
  }
}
```

### 3. Run

**Option A — Docker (Recommended)**

```bash
mkdir data
docker compose up -d
```

**Option B — Direct Python**

```bash
pip install -r requirements.txt
python main.py
```

## CLI Commands

```bash
python main.py              # Run with scheduler (production)
python main.py --once       # Single scan (testing)
python main.py --stats      # Show database stats
python main.py --test-tg    # Test Telegram connection
```

## Architecture

```
┌─────────────────────────────────────────┐
│              Scheduler (12 min)         │
│                    │                    │
│    ┌───────────────┼───────────────┐    │
│    ▼               ▼               │    │
│ LinkedIn        Google             │    │
│ Guest API    Index Search          │    │
│    │               │               │    │
│    └───────┬───────┘               │    │
│            ▼                       │    │
│      Deduplication (SQLite)        │    │
│            │                       │    │
│            ▼                       │    │
│    Telegram Notifier               │    │
└─────────────────────────────────────────┘
```

## Deployment on VPS

```bash
# Clone/upload project
scp -r linkedin-job-alerts/ user@server:~/

# SSH in
ssh user@server

# Edit config
nano config.json

# Run with Docker
docker compose up -d

# Check logs
docker compose logs -f
```

## Configuration Reference

| Setting | Description | Default |
|---|---|---|
| `check_interval_minutes` | Minutes between scans | 12 |
| `max_results_per_query` | Max jobs per keyword/location combo | 25 |
| `request_delay_min/max` | Delay range for LinkedIn requests (sec) | 3-8 |
| `google_delay_min/max` | Delay range for Google requests (sec) | 10-20 |
| `enable_linkedin_guest` | Use LinkedIn guest endpoint | true |
| `enable_google_fallback` | Use Google index search | true |
