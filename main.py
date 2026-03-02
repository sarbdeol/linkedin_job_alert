#!/usr/bin/env python3
"""
LinkedIn Dynamic Job Alert System → Telegram
=============================================
Production-grade job monitoring system.
No login. No detection risk. 24/7 operation.

Usage:
    python main.py              # Run with scheduler (production)
    python main.py --once       # Run single scan (testing)
    python main.py --stats      # Show database stats
    python main.py --test-tg    # Test Telegram connection
"""

import json
import sys
import time
import signal
import logging
import argparse
from datetime import datetime
from pathlib import Path

from database import JobDatabase
from fetcher_linkedin import fetch_all_linkedin_jobs
from fetcher_google import fetch_all_google_jobs
from notifier import TelegramNotifier

# ─── Logging ────────────────────────────────────────────────────────────────────

def setup_logging(log_file: str = "job_alerts.log"):
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        handlers=[
            logging.StreamHandler(sys.stdout),
            logging.FileHandler(log_file, encoding="utf-8"),
        ],
    )

logger = logging.getLogger("main")

# ─── Config ─────────────────────────────────────────────────────────────────────

def load_config(config_path: str = "config.json") -> dict:
    path = Path(config_path)
    if not path.exists():
        logger.error(f"Config file not found: {config_path}")
        logger.error("Copy config.json and fill in your Telegram credentials.")
        sys.exit(1)

    with open(path, "r") as f:
        config = json.load(f)

    # Validate required fields
    tg = config.get("telegram", {})
    if not tg.get("bot_token") or tg["bot_token"] == "YOUR_BOT_TOKEN_HERE":
        logger.error("❌ Set your Telegram bot_token in config.json")
        sys.exit(1)
    if not tg.get("chat_id") or tg["chat_id"] == "YOUR_CHAT_ID_HERE":
        logger.error("❌ Set your Telegram chat_id in config.json")
        sys.exit(1)

    return config

# ─── Core Scan Logic ────────────────────────────────────────────────────────────

def run_scan(config: dict, db: JobDatabase, notifier: TelegramNotifier) -> int:
    """Run a single scan cycle. Returns count of new jobs found."""
    search_cfg = config.get("search", {})
    settings = config.get("settings", {})

    keywords = search_cfg.get("keywords", ["Python"])
    locations = search_cfg.get("locations", ["Dubai"])
    max_results = settings.get("max_results_per_query", 25)

    all_jobs = []

    # ── Method 1: LinkedIn Guest Endpoint ──
    if settings.get("enable_linkedin_guest", True):
        try:
            linkedin_jobs = fetch_all_linkedin_jobs(
                keywords=keywords,
                locations=locations,
                max_results=max_results,
                delay_min=settings.get("request_delay_min", 3),
                delay_max=settings.get("request_delay_max", 8),
            )
            all_jobs.extend(linkedin_jobs)
            logger.info(f"LinkedIn guest: {len(linkedin_jobs)} jobs fetched")
        except Exception as e:
            logger.error(f"LinkedIn guest fetch failed: {e}")
            notifier.send_error_alert(f"LinkedIn fetch error: {str(e)}")

    # ── Method 2: Google Index Fallback ──
    if settings.get("enable_google_fallback", True):
        try:
            google_jobs = fetch_all_google_jobs(
                keywords=keywords,
                locations=locations,
                max_results=settings.get("max_results_per_query", 20),
                delay_min=settings.get("google_delay_min", 10),
                delay_max=settings.get("google_delay_max", 20),
            )
            all_jobs.extend(google_jobs)
            logger.info(f"Google index: {len(google_jobs)} jobs fetched")
        except Exception as e:
            logger.error(f"Google fetch failed: {e}")
            notifier.send_error_alert(f"Google fetch error: {str(e)}")

    # ── Deduplicate & Store ──
    new_count = 0
    for job in all_jobs:
        if db.insert_job(job):
            new_count += 1
            # Send individual alert
            success = notifier.send_job_alert(job)
            if success:
                db.mark_notified(job["job_id"])
            else:
                logger.warning(f"Failed to notify for job {job['job_id']}")
            # Small delay between Telegram messages to avoid rate limit
            time.sleep(0.5)

    # ── Summary ──
    stats = db.get_stats()
    if new_count > 0:
        notifier.send_batch_summary(new_count, stats)

    logger.info(
        f"Scan complete: {new_count} new | "
        f"{stats['total_jobs']} total | "
        f"{stats['jobs_today']} today"
    )

    # Periodic cleanup
    db.cleanup_old_jobs(days=30)

    return new_count

# ─── Scheduler ──────────────────────────────────────────────────────────────────

def run_scheduler(config: dict, db: JobDatabase, notifier: TelegramNotifier):
    """Run the scan loop with configured interval."""
    interval_minutes = config.get("search", {}).get("check_interval_minutes", 12)
    interval_seconds = interval_minutes * 60

    logger.info(f"Starting scheduler — scanning every {interval_minutes} minutes")
    notifier.send_startup_message(config.get("search", {}))

    # Graceful shutdown
    running = True

    def signal_handler(sig, frame):
        nonlocal running
        logger.info("Shutdown signal received. Stopping gracefully...")
        running = False

    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    # Initial scan
    try:
        run_scan(config, db, notifier)
    except Exception as e:
        logger.error(f"Initial scan error: {e}")

    # Loop
    while running:
        try:
            logger.info(f"Sleeping {interval_minutes} minutes until next scan...")
            # Sleep in small chunks so we can respond to shutdown signals
            for _ in range(interval_seconds):
                if not running:
                    break
                time.sleep(1)

            if running:
                run_scan(config, db, notifier)

        except Exception as e:
            logger.error(f"Scan cycle error: {e}")
            try:
                notifier.send_error_alert(str(e))
            except Exception:
                pass
            # Wait before retry
            time.sleep(60)

    logger.info("Scheduler stopped.")
    notifier.send_message("🔴 <b>Job Alert System Stopped</b>")

# ─── CLI ────────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="LinkedIn Job Alert System → Telegram"
    )
    parser.add_argument(
        "--once", action="store_true",
        help="Run a single scan and exit"
    )
    parser.add_argument(
        "--stats", action="store_true",
        help="Show database statistics"
    )
    parser.add_argument(
        "--test-tg", action="store_true",
        help="Test Telegram connection"
    )
    parser.add_argument(
        "--config", default="config.json",
        help="Path to config file (default: config.json)"
    )
    args = parser.parse_args()

    # Load config
    config = load_config(args.config)
    settings = config.get("settings", {})

    # Setup logging
    setup_logging(settings.get("log_file", "job_alerts.log"))

    # Init database
    db = JobDatabase(settings.get("database_path", "jobs.db"))

    # Init Telegram
    tg_cfg = config["telegram"]
    notifier = TelegramNotifier(tg_cfg["bot_token"], tg_cfg["chat_id"])

    if args.stats:
        stats = db.get_stats()
        print("\n📊 Job Alert Database Stats")
        print("━" * 30)
        print(f"  Total jobs tracked : {stats['total_jobs']}")
        print(f"  Found today        : {stats['jobs_today']}")
        print(f"  Notified           : {stats['notified']}")
        print(f"  Pending            : {stats['pending']}")
        print()
        return

    if args.test_tg:
        print("Testing Telegram connection...")
        if notifier.validate():
            print("✅ Bot token valid")
            if notifier.send_message("🧪 <b>Test message from Job Alert System</b>"):
                print("✅ Message sent successfully!")
            else:
                print("❌ Failed to send message. Check chat_id.")
        else:
            print("❌ Invalid bot token.")
        return

    # Validate Telegram before starting
    if not notifier.validate():
        logger.error("❌ Telegram bot validation failed. Check your bot_token.")
        sys.exit(1)

    if args.once:
        logger.info("Running single scan...")
        new = run_scan(config, db, notifier)
        logger.info(f"Done. Found {new} new jobs.")
    else:
        run_scheduler(config, db, notifier)


if __name__ == "__main__":
    main()
