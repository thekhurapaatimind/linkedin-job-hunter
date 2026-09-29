import time
import requests
from bs4 import BeautifulSoup
from typing import List, Dict

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    )
}

def fetch_job_listings(keywords: str, location: str, start: int = 0) -> List[Dict]:
    """Fetch public job listings without logging into LinkedIn."""
    url = "https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search"
    params = {
        "keywords": keywords,
        "location": location,
        "start": start,
        "f_TPR": "r86400",  # Posted in the last 24 hours
    }
    resp = requests.get(url, headers=HEADERS, params=params, timeout=10)
    if resp.status_code != 200:
        return []

    soup = BeautifulSoup(resp.text, "html.parser")
    cards = soup.find_all("li")
    jobs = []

    for card in cards:
        link_elem = card.find("a", class_="base-card__full-link")
        title_elem = card.find("h3", class_="base-search-card__title")
        company_elem = card.find("h4", class_="base-search-card__subtitle")
        location_elem = card.find("span", class_="job-search-card__location")

        if not (link_elem and title_elem and company_elem):
            continue

        raw_url = link_elem["href"].split("?")[0]
        # Extract the numeric job ID from the URL or data-entity-urn
        job_id = raw_url.split("-")[-1]

        jobs.append({
            "job_id": job_id,
            "title": title_elem.get_text(strip=True),
            "company": company_elem.get_text(strip=True),
            "location": location_elem.get_text(strip=True) if location_elem else "",
            "apply_url": raw_url,
        })
    return jobs

def fetch_job_description(job_id: str) -> str:
    """Fetch the full job description text for a specific posting."""
    url = f"https://www.linkedin.com/jobs-guest/jobs/api/jobPosting/{job_id}"
    resp = requests.get(url, headers=HEADERS, timeout=10)
    if resp.status_code != 200:
        return ""

    soup = BeautifulSoup(resp.text, "html.parser")
    desc_elem = soup.find("div", class_="show-more-less-html__markup")
    return desc_elem.get_text(separator="\n", strip=True) if desc_elem else ""