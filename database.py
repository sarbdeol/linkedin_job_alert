"""
Job database and deduplication layer using SQLite.
"""

import sqlite3
import logging
from datetime import datetime, timedelta
from typing import Optional

logger = logging.getLogger(__name__)


class JobDatabase:
    def __init__(self, db_path: str = "jobs.db"):
        self.db_path = db_path
        self._init_db()

    def _get_conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self):
        with self._get_conn() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS jobs (
                    job_id TEXT PRIMARY KEY,
                    title TEXT,
                    company TEXT,
                    location TEXT,
                    url TEXT,
                    posted_time TEXT,
                    source TEXT,
                    keyword_matched TEXT,
                    first_seen_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    notified INTEGER DEFAULT 0
                )
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_first_seen 
                ON jobs(first_seen_at)
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_notified 
                ON jobs(notified)
            """)
            conn.commit()
        logger.info(f"Database initialized at {self.db_path}")

    def is_new_job(self, job_id: str) -> bool:
        with self._get_conn() as conn:
            row = conn.execute(
                "SELECT job_id FROM jobs WHERE job_id = ?", (job_id,)
            ).fetchone()
            return row is None

    def insert_job(self, job: dict) -> bool:
        """Insert a new job. Returns True if inserted (new), False if duplicate."""
        if not self.is_new_job(job["job_id"]):
            return False

        with self._get_conn() as conn:
            conn.execute(
                """INSERT INTO jobs 
                   (job_id, title, company, location, url, posted_time, source, keyword_matched, notified)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)""",
                (
                    job["job_id"],
                    job.get("title", "N/A"),
                    job.get("company", "N/A"),
                    job.get("location", "N/A"),
                    job.get("url", ""),
                    job.get("posted_time", ""),
                    job.get("source", "unknown"),
                    job.get("keyword_matched", ""),
                ),
            )
            conn.commit()
        logger.info(f"New job stored: {job['job_id']} - {job.get('title', 'N/A')}")
        return True

    def mark_notified(self, job_id: str):
        with self._get_conn() as conn:
            conn.execute(
                "UPDATE jobs SET notified = 1 WHERE job_id = ?", (job_id,)
            )
            conn.commit()

    def get_unnotified_jobs(self) -> list:
        with self._get_conn() as conn:
            rows = conn.execute(
                "SELECT * FROM jobs WHERE notified = 0 ORDER BY first_seen_at DESC"
            ).fetchall()
            return [dict(row) for row in rows]

    def get_job_count(self) -> int:
        with self._get_conn() as conn:
            row = conn.execute("SELECT COUNT(*) as cnt FROM jobs").fetchone()
            return row["cnt"]

    def cleanup_old_jobs(self, days: int = 30):
        cutoff = (datetime.utcnow() - timedelta(days=days)).isoformat()
        with self._get_conn() as conn:
            deleted = conn.execute(
                "DELETE FROM jobs WHERE first_seen_at < ? AND notified = 1",
                (cutoff,),
            ).rowcount
            conn.commit()
        if deleted:
            logger.info(f"Cleaned up {deleted} old jobs (>{days} days)")

    def get_stats(self) -> dict:
        with self._get_conn() as conn:
            total = conn.execute("SELECT COUNT(*) as c FROM jobs").fetchone()["c"]
            today = conn.execute(
                "SELECT COUNT(*) as c FROM jobs WHERE date(first_seen_at) = date('now')"
            ).fetchone()["c"]
            notified = conn.execute(
                "SELECT COUNT(*) as c FROM jobs WHERE notified = 1"
            ).fetchone()["c"]
            return {
                "total_jobs": total,
                "jobs_today": today,
                "notified": notified,
                "pending": total - notified,
            }
