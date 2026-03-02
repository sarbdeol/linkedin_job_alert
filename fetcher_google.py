"""
Google Index Monitoring Fetcher — Fallback method.
Searches Google for recently indexed LinkedIn job URLs.
"""

import re
import time
import random
import hashlib
import logging
from typing import Optional
from urllib.parse import quote_plus, unquote

import requests
from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:121.0) Gecko/20100101 Firefox/121.0",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
]


def _get_headers() -> dict:
    return {
        "User-Agent": random.choice(USER_AGENTS),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
        "Accept-Encoding": "gzip, deflate, br",
        "Connection": "keep-alive",
    }


def _extract_job_id_from_url(url: str) -> Optional[str]:
    """Extract LinkedIn job ID from URL."""
    match = re.search(r"linkedin\.com/jobs/view/(\d+)", url)
    if match:
        return match.group(1)
    match = re.search(r"linkedin\.com/jobs/view/[^/]+-(\d+)", url)
    if match:
        return match.group(1)
    # Try to find any numeric ID in the URL
    match = re.search(r"/(\d{8,})", url)
    if match:
        return match.group(1)
    return None


def _build_google_query(keyword: str, location: str) -> str:
    """Build a Google search query targeting LinkedIn jobs."""
    keyword_part = f'"{keyword}"'
    location_part = f'"{location}"'
    query = f'site:linkedin.com/jobs/view {location_part} {keyword_part}'
    return query


def fetch_google_linkedin_jobs(
    keyword: str,
    location: str,
    max_results: int = 20,
    delay_min: float = 10,
    delay_max: float = 20,
) -> list:
    """
    Search Google for recently indexed LinkedIn job postings.
    Returns list of job dicts.
    """
    jobs = []

    query = _build_google_query(keyword, location)
    encoded_query = quote_plus(query)

    # Google search URL with time filter (past day)
    google_url = (
        f"https://www.google.com/search"
        f"?q={encoded_query}"
        f"&tbs=qdr:d"  # Past 24 hours
        f"&num={max_results}"
    )

    try:
        logger.info(f"Google search: keyword='{keyword}', location='{location}'")

        # Longer delay for Google (stricter rate limiting)
        time.sleep(random.uniform(delay_min, delay_max))

        response = requests.get(google_url, headers=_get_headers(), timeout=30)

        if response.status_code == 429:
            logger.warning("Google rate limited (429). Backing off.")
            return jobs

        if response.status_code != 200:
            logger.warning(f"Google returned status {response.status_code}")
            return jobs

        soup = BeautifulSoup(response.text, "html.parser")

        # Find all search result links
        for a_tag in soup.find_all("a", href=True):
            href = a_tag["href"]

            # Extract actual URL from Google's redirect wrapper
            if "/url?" in href:
                match = re.search(r"url=(https?://[^&]+)", href)
                if match:
                    href = unquote(match.group(1))

            # Only process LinkedIn job URLs
            if "linkedin.com/jobs/view" not in href:
                continue

            job_id = _extract_job_id_from_url(href)
            if not job_id:
                continue

            # Try to extract title from the link text
            title = a_tag.get_text(strip=True)
            # Clean up Google's title formatting
            title = re.sub(r"\s*-\s*LinkedIn$", "", title).strip()
            title = re.sub(r"\s*\|.*$", "", title).strip()

            if not title or len(title) < 3:
                title = "Job Posting"

            # Try to extract company/location from nearby text
            parent = a_tag.find_parent("div")
            snippet = ""
            if parent:
                snippet = parent.get_text(strip=True)

            company = _extract_company_from_snippet(snippet, title)

            clean_url = href.split("?")[0]

            job = {
                "job_id": job_id,
                "title": title,
                "company": company,
                "location": location,
                "url": clean_url,
                "posted_time": "Recent (Google indexed)",
                "source": "google_index",
                "keyword_matched": keyword,
            }
            jobs.append(job)

            if len(jobs) >= max_results:
                break

        # Deduplicate within this batch
        seen = set()
        unique_jobs = []
        for job in jobs:
            if job["job_id"] not in seen:
                seen.add(job["job_id"])
                unique_jobs.append(job)

        logger.info(f"Google search: Found {len(unique_jobs)} jobs for '{keyword}' in '{location}'")
        return unique_jobs

    except requests.exceptions.Timeout:
        logger.warning("Google search timed out")
    except requests.exceptions.ConnectionError:
        logger.warning("Google search connection error")
    except Exception as e:
        logger.error(f"Google search error: {e}")

    return jobs


def _extract_company_from_snippet(snippet: str, title: str) -> str:
    """Try to extract company name from Google snippet."""
    # Common patterns: "Title - Company - Location - LinkedIn"
    parts = snippet.split(" - ")
    if len(parts) >= 3:
        # Company is usually second element
        company = parts[1].strip()
        if company and company != title and "LinkedIn" not in company:
            return company
    # Try after removing the title
    cleaned = snippet.replace(title, "").strip(" -|")
    parts = cleaned.split(" - ")
    if parts and parts[0].strip() and "LinkedIn" not in parts[0]:
        return parts[0].strip()
    return "N/A"


def fetch_all_google_jobs(
    keywords: list,
    locations: list,
    max_results: int = 20,
    delay_min: float = 10,
    delay_max: float = 20,
) -> list:
    """Fetch jobs via Google for all keyword+location combinations."""
    all_jobs = []
    seen_ids = set()

    for keyword in keywords:
        for location in locations:
            jobs = fetch_google_linkedin_jobs(
                keyword, location, max_results, delay_min, delay_max
            )
            for job in jobs:
                if job["job_id"] not in seen_ids:
                    seen_ids.add(job["job_id"])
                    all_jobs.append(job)

    logger.info(f"Google total: {len(all_jobs)} unique jobs")
    return all_jobs
