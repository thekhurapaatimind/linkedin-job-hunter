import re
import time
import requests
from bs4 import BeautifulSoup
from typing import List, Dict

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    )
}

POST_QUERIES = [
    '"hiring" "Java" ("Dropwizard" OR "distributed systems" OR "microservices") "Bangalore" OR "Bengaluru"',
    '"my team is hiring" "Backend Engineer" "Java" ("OCI" OR "AWS" OR "Cloud")',
    '"DM me your resume" "Java" ("Backend" OR "Software Engineer")'
]

EMAIL_REGEX = r'[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+'
URL_REGEX = r'https?://[^\s<>"]+|www\.[^\s<>"]+'

def extract_links_and_emails(text: str) -> Dict[str, str]:
    """Finds emails and external application links in post body."""
    emails = re.findall(EMAIL_REGEX, text)
    urls = re.findall(URL_REGEX, text)

    # Filter out standard LinkedIn URLs from external apply links
    external_urls = [u for u in urls if "linkedin.com" not in u]

    return {
        "email": emails[0] if emails else "",
        "apply_link": external_urls[0] if external_urls else ""
    }

def fetch_hiring_posts(query: str) -> List[Dict]:
    """
    Scrapes public post feeds or Google-indexed LinkedIn posts.
    """
    # Uses LinkedIn's public content search guest endpoint
    url = "https://www.linkedin.com/feed/update-search/"
    params = {
        "keywords": query,
        "sortBy": "date_posted"
    }

    # Note: To avoid guest auth walls on live post feeds, you can also query Google's public index:
    # site:linkedin.com/posts "hiring" "Java" "Bangalore"
    search_url = f"https://html.duckduckgo.com/html/?q=site:linkedin.com/posts+{query}"
    resp = requests.get(search_url, headers=HEADERS, timeout=10)
    if resp.status_code != 200:
        return []

    soup = BeautifulSoup(resp.text, "html.parser")
    results = []

    for result in soup.find_all("div", class_="result__body"):
        link_elem = result.find("a", class_="result__url")
        snippet_elem = result.find("a", class_="result__snippet")
        title_elem = result.find("h2", class_="result__title")

        if not (link_elem and snippet_elem):
            continue

        raw_url = link_elem["href"]
        # Ensure it is a direct post update link
        if "/posts/" not in raw_url and "/feed/update/" not in raw_url:
            continue

        post_text = snippet_elem.get_text(separator=" ", strip=True)
        author = title_elem.get_text(strip=True).split(" on LinkedIn")[0] if title_elem else "Hiring Manager"
        extracted = extract_links_and_emails(post_text)

        post_id = raw_url.split("?")[0].rstrip("/").split("-")[-1]

        results.append({
            "post_id": post_id,
            "author": author,
            "post_url": raw_url.split("?")[0],
            "post_text": post_text,
            "extracted_email": extracted["email"],
            "extracted_apply_link": extracted["apply_link"]
        })

    return results