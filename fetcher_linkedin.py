"""
LinkedIn Guest Job Fetcher — No login required.
Uses LinkedIn's public guest job search endpoints.
"""

import re
import time
import random
import logging
import hashlib
from typing import Optional
from urllib.parse import quote_plus

import requests
from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:121.0) Gecko/20100101 Firefox/121.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.2 Safari/605.1.15",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36 Edg/119.0.0.0",
]


def _get_headers() -> dict:
    return {
        "User-Agent": random.choice(USER_AGENTS),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
        "Accept-Encoding": "gzip, deflate, br",
        "Connection": "keep-alive",
        "Cache-Control": "max-age=0",
    }


def _extract_job_id(url: str) -> Optional[str]:
    """Extract job ID from LinkedIn URL or generate hash."""
    match = re.search(r"/jobs/view/(\d+)", url)
    if match:
        return match.group(1)
    match = re.search(r"currentJobId=(\d+)", url)
    if match:
        return match.group(1)
    # Fallback: hash the URL
    return hashlib.md5(url.encode()).hexdigest()[:12]


def fetch_linkedin_guest_jobs(
    keyword: str,
    location: str,
    max_results: int = 25,
    delay_min: float = 3,
    delay_max: float = 8,
) -> list:
    """
    Fetch jobs from LinkedIn's guest (no-auth) endpoint.
    Returns list of job dicts.
    """
    jobs = []
    encoded_keyword = quote_plus(keyword)
    encoded_location = quote_plus(location)

    # LinkedIn guest endpoint — publicly accessible
    base_url = (
        f"https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search"
        f"?keywords={encoded_keyword}"
        f"&location={encoded_location}"
        f"&f_TPR=r86400"  # Past 24 hours
        f"&sortBy=DD"     # Sort by date
        f"&start=0"
        f"&f_E=2%2C3" 
    )

    try:
        logger.info(f"Fetching LinkedIn guest: keyword='{keyword}', location='{location}'")

        # Polite delay before request
        time.sleep(random.uniform(delay_min, delay_max))

        response = requests.get(base_url, headers=_get_headers(), timeout=30)

        if response.status_code == 429:
            logger.warning("LinkedIn rate limited (429). Backing off.")
            return jobs

        if response.status_code != 200:
            logger.warning(f"LinkedIn returned status {response.status_code}")
            return jobs

        soup = BeautifulSoup(response.text, "html.parser")

        # Parse job cards from the HTML fragment
        job_cards = soup.find_all("li")

        for card in job_cards[:max_results]:
            try:
                job = _parse_job_card(card, keyword)
                if job:
                    jobs.append(job)
            except Exception as e:
                logger.debug(f"Error parsing job card: {e}")
                continue

        logger.info(f"LinkedIn guest: Found {len(jobs)} jobs for '{keyword}' in '{location}'")

    except requests.exceptions.Timeout:
        logger.warning("LinkedIn guest endpoint timed out")
    except requests.exceptions.ConnectionError:
        logger.warning("LinkedIn guest endpoint connection error")
    except Exception as e:
        logger.error(f"LinkedIn guest fetch error: {e}")

    return jobs


def _parse_job_card(card, keyword: str) -> Optional[dict]:
    """Parse a single job card from LinkedIn guest HTML."""

    # Try to find title
    title_el = card.find("h3", class_="base-search-card__title")
    if not title_el:
        title_el = card.find("h3")
    if not title_el:
        return None

    title = title_el.get_text(strip=True)

    # Company
    company_el = card.find("h4", class_="base-search-card__subtitle")
    if not company_el:
        company_el = card.find("h4")
    company = company_el.get_text(strip=True) if company_el else "N/A"

    # Location
    location_el = card.find("span", class_="job-search-card__location")
    location = location_el.get_text(strip=True) if location_el else "N/A"

    # URL
    link_el = card.find("a", class_="base-card__full-link")
    if not link_el:
        link_el = card.find("a", href=True)
    url = link_el["href"].split("?")[0] if link_el and link_el.get("href") else ""

    if not url:
        return None

    # Job ID
    job_id = _extract_job_id(url)

    # Posted time
    time_el = card.find("time")
    posted_time = ""
    if time_el:
        posted_time = time_el.get("datetime", "") or time_el.get_text(strip=True)

    return {
        "job_id": job_id,
        "title": title,
        "company": company,
        "location": location,
        "url": url.replace(".ae","").strip(),
        "posted_time": posted_time,
        "source": "linkedin_guest",
        "keyword_matched": keyword,
    }


def fetch_all_linkedin_jobs(
    keywords: list,
    locations: list,
    max_results: int = 25,
    delay_min: float = 3,
    delay_max: float = 8,
) -> list:
    """Fetch jobs for all keyword+location combinations."""
    all_jobs = []
    seen_ids = set()

    for keyword in keywords:
        for location in locations:
            jobs = fetch_linkedin_guest_jobs(
                keyword, location, max_results, delay_min, delay_max
            )
            for job in jobs:
                if job["job_id"] not in seen_ids:
                    seen_ids.add(job["job_id"])
                    all_jobs.append(job)

            # Polite delay between queries
            time.sleep(random.uniform(delay_min, delay_max))

    logger.info(f"LinkedIn guest total: {len(all_jobs)} unique jobs")
    return all_jobs
