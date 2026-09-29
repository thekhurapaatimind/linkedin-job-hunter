import os
from dotenv import load_dotenv

load_dotenv()

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")

SEARCH_KEYWORDS = os.getenv("SEARCH_KEYWORDS", "Python Backend Software Engineer")
SEARCH_LOCATION = os.getenv("SEARCH_LOCATION", "Bengaluru, Karnataka, India")
MIN_MATCH_SCORE = int(os.getenv("MIN_MATCH_SCORE", "75"))

CANDIDATE_PROFILE = """
Software Engineer with 2+ years of experience specializing in Python backend engineering,
distributed systems, REST APIs, PostgreSQL, Redis, and data processing pipelines.
Strong algorithmic problem-solving background (C++/Python).
Target Roles: Backend Engineer, Software Engineer, Python Engineer.
Target Locations: Bengaluru or Remote.
"""