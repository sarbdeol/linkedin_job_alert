"""
Telegram Alert Module — Sends formatted job alerts.
"""

import logging
import time
from datetime import datetime

import requests

logger = logging.getLogger(__name__)

import re
from urllib.parse import urlparse, urlunparse

def normalize_linkedin_url(url: str) -> str:
    """
    Removes country subdomain like ae., uk., etc. from LinkedIn URLs.
    Example:
        https://ae.linkedin.com/jobs/view/123
        -> https://linkedin.com/jobs/view/123
    """
    if not url:
        return "#"

    parsed = urlparse(url)

    # Remove country subdomain (e.g., ae.linkedin.com → linkedin.com)
    hostname = parsed.netloc
    hostname = re.sub(r"^[a-z]{2}\.linkedin\.com$", "linkedin.com", hostname)

    # Rebuild clean URL
    clean_url = urlunparse((
        parsed.scheme,
        hostname,
        parsed.path,
        parsed.params,
        parsed.query,
        parsed.fragment
    ))

    return clean_url
class TelegramNotifier:
    def __init__(self, bot_token: str, chat_id: str):
        self.bot_token = bot_token
        self.chat_id = chat_id
        self.base_url = f"https://api.telegram.org/bot{bot_token}"
        self._validated = False

    def validate(self) -> bool:
        """Validate bot token by calling getMe."""
        try:
            resp = requests.get(f"{self.base_url}/getMe", timeout=10)
            data = resp.json()
            if data.get("ok"):
                bot_name = data["result"].get("username", "unknown")
                logger.info(f"Telegram bot validated: @{bot_name}")
                self._validated = True
                return True
            else:
                logger.error(f"Telegram bot validation failed: {data}")
                return False
        except Exception as e:
            logger.error(f"Telegram validation error: {e}")
            return False

    def send_message(self, text: str, parse_mode: str = "HTML") -> bool:
        """Send a message to the configured chat."""
        try:
            payload = {
                "chat_id": self.chat_id,
                "text": text,
                "parse_mode": parse_mode,
                "disable_web_page_preview": False,
            }
            resp = requests.post(
                f"{self.base_url}/sendMessage",
                json=payload,
                timeout=15,
            )
            data = resp.json()
            if data.get("ok"):
                return True
            else:
                logger.error(f"Telegram send failed: {data}")
                return False
        except Exception as e:
            logger.error(f"Telegram send error: {e}")
            return False

    def send_job_alert(self, job: dict) -> bool:
        """Send a formatted job alert."""
        now = datetime.now().strftime("%I:%M %p UAE")

        source_label = "🔗 LinkedIn" if "linkedin" in job.get("source", "") else "🔍 Google"
        clean_url = normalize_linkedin_url(job.get("url", "#"))

        message = (
            f"🚀 <b>New Job Alert</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n\n"
            f"📌 <b>{_escape_html(job.get('title', 'N/A'))}</b>\n"
            f"🏢 {_escape_html(job.get('company', 'N/A'))}\n"
            f"📍 {_escape_html(job.get('location', 'N/A'))}\n"
            f"🔑 Keyword: <i>{_escape_html(job.get('keyword_matched', ''))}</i>\n"
            f"📡 Source: {source_label}\n\n"
            f"🔗 <a href=\"{clean_url}\">View on LinkedIn</a>\n\n"
            f"⏰ Detected: {now}"
        )
        # message = (
        #     f"🚀 <b>New Job Alert</b>\n"
        #     f"━━━━━━━━━━━━━━━━━━━━\n\n"
        #     f"📌 <b>{_escape_html(job.get('title', 'N/A'))}</b>\n"
        #     f"🏢 {_escape_html(job.get('company', 'N/A'))}\n"
        #     f"📍 {_escape_html(job.get('location', 'N/A'))}\n"
        #     f"🔑 Keyword: <i>{_escape_html(job.get('keyword_matched', ''))}</i>\n"
        #     f"📡 Source: {source_label}\n\n"
        #     f"🔗 <a href=\"{job.get('url', '#')}\">View on LinkedIn</a>\n\n"
        #     f"⏰ Detected: {now}"
        # )
        return self.send_message(message)

    def send_batch_summary(self, count: int, stats: dict) -> bool:
        """Send a summary after a batch scan."""
        if count == 0:
            return True  # Don't spam with "0 new jobs"

        message = (
            f"📊 <b>Scan Complete</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n\n"
            f"✅ {count} new job(s) found this scan\n"
            f"📦 Total tracked: {stats.get('total_jobs', 0)}\n"
            f"📅 Found today: {stats.get('jobs_today', 0)}\n\n"
            f"⏰ {datetime.now().strftime('%Y-%m-%d %I:%M %p')}"
        )
        return self.send_message(message)

    def send_startup_message(self, config: dict) -> bool:
        """Send a startup notification."""
        keywords = ", ".join(config.get("keywords", []))
        locations = ", ".join(config.get("locations", []))
        interval = config.get("check_interval_minutes", 12)

        message = (
            f"🟢 <b>Job Alert System Online</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n\n"
            f"🔑 Keywords: {_escape_html(keywords)}\n"
            f"📍 Locations: {_escape_html(locations)}\n"
            f"⏱ Interval: Every {interval} minutes\n\n"
            f"⏰ Started: {datetime.now().strftime('%Y-%m-%d %I:%M %p')}"
        )
        return self.send_message(message)

    def send_error_alert(self, error_msg: str) -> bool:
        """Send an error notification."""
        message = (
            f"⚠️ <b>Job Alert Error</b>\n\n"
            f"<code>{_escape_html(error_msg[:500])}</code>\n\n"
            f"⏰ {datetime.now().strftime('%Y-%m-%d %I:%M %p')}"
        )
        return self.send_message(message)


def _escape_html(text: str) -> str:
    """Escape HTML special characters."""
    if not text:
        return ""
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )
