import os
import re
import html
import requests
from bs4 import BeautifulSoup
from config import LINKEDIN_LI_AT_COOKIE

MANAGER_POST_QUERIES = [
    '("SDE 2" OR "SDE-2" OR "SDE II" OR "Software Engineer 2") "Java" "Bangalore"',
    '("hiring SDE 2" OR "hiring Backend") ("distributed systems" OR "microservices") "Bangalore"',
    '("my team is hiring" OR "we are hiring") ("SDE 2" OR "Backend Engineer") "Java"',
    '("hiring" OR "join my team") ("OCI" OR "AWS" OR "distributed systems") "Java" "Bangalore"'
]

def clean_extracted_text(text: str) -> str:
    if not text:
        return ""
    text = html.unescape(text)
    try:
        text = text.encode('utf-8').decode('unicode-escape')
    except Exception:
        pass
    text = re.sub(r'\\n', '\n', text)
    text = re.sub(r'\\"', '"', text)
    text = re.sub(r'\s+', ' ', text)
    return text.strip()

def extract_posts_from_html(html_content: str) -> list[dict]:
    posts = []
    seen_ids = set()

    soup = BeautifulSoup(html_content, "html.parser")
    code_tags = soup.find_all("code")

    extracted_raw_blobs = [tag.get_text() for tag in code_tags if "urn:li:activity:" in tag.get_text() or "urn:li:ugcPost:" in tag.get_text()]
    combined_content = "\n".join(extracted_raw_blobs) + "\n" + html_content

    found_ids = re.findall(r"urn:li:(?:activity|ugcPost|share):(\d{18,20})", combined_content)
    activity_ids = list(dict.fromkeys(found_ids))

    for act_id in activity_ids:
        if act_id in seen_ids:
            continue

        canonical_urn = f"urn:li:activity:{act_id}"
        canonical_url = f"https://www.linkedin.com/feed/update/{canonical_urn}/"

        idx = combined_content.find(act_id)
        if idx == -1:
            continue

        start_win = max(0, idx - 2500)
        end_win = min(len(combined_content), idx + 8000)
        window = combined_content[start_win:end_win]

        commentary = ""
        text_matches = re.findall(r'"(?:text|commentary)":\s*\{\s*"text":\s*"([^"]{25,4000})"', window)
        if not text_matches:
            text_matches = re.findall(r'"(?:text|commentary)":\s*"([^"]{25,4000})"', window)

        if text_matches:
            valid = [m for m in text_matches if not any(x in m.lower() for x in ["search results", "all filters", "invitations", "sign in"])]
            if valid:
                commentary = max(valid, key=len)

        if not commentary:
            raw_match = re.search(r'(?:hiring|looking for|join our team|reach out|apply|immediate joiners)[^"<>]{25,600}', window, re.IGNORECASE)
            if raw_match:
                commentary = raw_match.group(0)

        cleaned_commentary = clean_extracted_text(commentary)

        # Better multi-layer regex for author names
        author_name = ""
        name_patterns = [
            r'"actor":\s*\{[^}]*"name":\s*\{\s*"text":\s*"([^"]+)"',
            r'"title":\s*\{\s*"text":\s*"([A-Z][a-z]+(?:\s+[A-Z][a-z]+)+)"',
            r'"name":\s*"([A-Z][a-z]+(?:\s+[A-Z][a-z]+))"',
            r'([A-Z][a-z]+(?:\s+[A-Z][a-z]+))\s+(?:posted this|•\s+\d+[mhd])',
            r'href="https://www\.linkedin\.com/in/([^/?"]+)"'
        ]
        for pat in name_patterns:
            m = re.search(pat, window)
            if m:
                cand = m.group(1).replace("-", " ").strip().title()
                if not any(b in cand.lower() for b in ["linkedin", "notification", "message", "feed", "search", "update", "member"]):
                    author_name = cand
                    break

        if len(cleaned_commentary) < 30:
            continue

        seen_ids.add(act_id)
        posts.append({
            "post_id": act_id,
            "id": act_id,
            "urn": canonical_urn,
            "url": canonical_url,
            "post_url": canonical_url,
            "author_name": clean_extracted_text(author_name) if author_name else "Engineering Hiring Lead",
            "author": clean_extracted_text(author_name) if author_name else "Engineering Hiring Lead",
            "post_text": cleaned_commentary,
            "text": cleaned_commentary,
            "company": "Target Company",
            "role": "SDE II / Backend Engineer"
        })

    return posts

def search_hiring_posts(query: str, max_posts: int = 15, session: requests.Session = None, **kwargs) -> list[dict]:
    close_session = False
    if session is None:
        session = requests.Session()
        close_session = True
        session.headers.update({
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/128.0.0.0 Safari/537.36"
            ),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
            "Sec-Ch-Ua": '"Chromium";v="128", "Not;A=Brand";v="24"',
            "Sec-Ch-Ua-Mobile": "?0",
            "Sec-Ch-Ua-Platform": '"Windows"',
            "Sec-Fetch-Dest": "document",
            "Sec-Fetch-Mode": "navigate",
            "Sec-Fetch-Site": "same-origin",
            "Sec-Fetch-User": "?1",
            "Upgrade-Insecure-Requests": "1"
        })
        if LINKEDIN_LI_AT_COOKIE:
            clean_cookie = LINKEDIN_LI_AT_COOKIE.strip('"').strip("'")
            session.cookies.set("li_at", clean_cookie, domain=".linkedin.com")

    encoded_query = requests.utils.quote(query)
    url = f"https://www.linkedin.com/search/results/content/?keywords={encoded_query}&sortBy=%22date_posted%22"

    try:
        response = session.get(url, timeout=25)
        if response.status_code != 200:
            return []

        posts = extract_posts_from_html(response.text)
        print(f"[PostCrawler] Hydrated {len(posts)} candidate feed cards.")
        return posts[:max_posts]
    except Exception as e:
        print(f"[PostExtractor] Error during search: {e}")
        return []
    finally:
        if close_session:
            session.close()

fetch_posts_for_keyword = search_hiring_posts