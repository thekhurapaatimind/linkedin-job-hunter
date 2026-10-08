import os
import re
import json
import requests
from bs4 import BeautifulSoup
from dotenv import load_dotenv

load_dotenv()

LI_AT = os.getenv("LINKEDIN_LI_AT_COOKIE", "").strip()

if not LI_AT:
    print("❌ ERROR: LINKEDIN_LI_AT_COOKIE is missing in .env")
    exit(1)

query = '("hiring" OR "join my team") ("SDE 2" OR "Backend") "Bangalore"'
encoded_query = requests.utils.quote(query)
url = f"https://www.linkedin.com/search/results/content/?keywords={encoded_query}&sortBy=%22date_posted%22"

headers = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
    "Connection": "keep-alive"
}
cookies = {"li_at": LI_AT}

print(f"Fetching: {url}")
session = requests.Session()
session.headers.update(headers)
session.cookies.update(cookies)

resp = session.get(url, timeout=20)
print(f"Status Code: {resp.status_code}")
print(f"Total HTML Bytes: {len(resp.content)}")

# Dump to file so you can inspect it if needed
with open("debug_linkedin_response.html", "w", encoding="utf-8") as f:
    f.write(resp.text)
print("Saved complete response to 'debug_linkedin_response.html'")

# Analysis
soup = BeautifulSoup(resp.text, "html.parser")

code_tags = soup.find_all("code")
print(f"\nTotal <code> tags found: {len(code_tags)}")

bpr_tags = [c for c in code_tags if c.get("id", "").startswith("bpr-guid-")]
print(f"Total <code id='bpr-guid-*'> tags found: {len(bpr_tags)}")

activity_matches = re.findall(r"urn:li:activity:(\d+)", resp.text)
unique_activities = list(set(activity_matches))
print(f"\nRegex matches for 'urn:li:activity:*' anywhere in payload: {len(activity_matches)}")
print(f"Unique Activity IDs found: {len(unique_activities)}")

if unique_activities:
    print("\nSample Post URLs extracted directly via regex:")
    for act_id in unique_activities[:5]:
        print(f"  • https://www.linkedin.com/feed/update/urn:li:activity:{act_id}/")
else:
    print("\n⚠️ No 'urn:li:activity:' strings found.")
    if "checkpoint/challenge" in resp.text:
        print("🚨 LinkedIn triggered a security verification challenge/CAPTCHA.")
    elif "feed-shared-update-v2" in resp.text:
        print("ℹ️ Standard DOM update tags exist without JSON-escaped URNs.")
    else:
        print("ℹ️ Inspect 'debug_linkedin_response.html' to see what page LinkedIn returned.")