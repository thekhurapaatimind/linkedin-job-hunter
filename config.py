import os
from dotenv import load_dotenv

load_dotenv()

# --- Common Credentials ---
# The key is a Groq key (the code talks to Groq's OpenAI-compatible endpoint); both names are accepted.
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY") or os.getenv("GROQ_API_KEY")
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")
LINKEDIN_LI_AT_COOKIE = os.getenv("LINKEDIN_LI_AT_COOKIE", "")

# Optional search APIs for the login-free post hunter (post_search_web.py). Either one is enough.
BRAVE_API_KEY = os.getenv("BRAVE_API_KEY", "")
SERPER_API_KEY = os.getenv("SERPER_API_KEY", "")

# --- Job Hunter (main.py) Configuration ---
# One LinkedIn query per line (or separated by "||"). Several SHORT queries beat one long AND-string:
# LinkedIn's guest search treats a long phrase as "all of these words", which returns almost nothing.
_DEFAULT_QUERIES = (
    "Software Engineer II\nSDE 2\nBackend Engineer\nJava Backend Engineer\n"
    "Senior Software Engineer\nPlatform Engineer"
)
_raw_queries = os.getenv("SEARCH_QUERIES") or os.getenv("SEARCH_KEYWORDS") or _DEFAULT_QUERIES
SEARCH_QUERIES = [q.strip() for q in _raw_queries.replace("||", "\n").splitlines() if q.strip()]
SEARCH_KEYWORDS = SEARCH_QUERIES[0]  # kept for scripts that still import the old name
SEARCH_LOCATION = os.getenv("SEARCH_LOCATION", "Bengaluru, Karnataka, India")
MIN_MATCH_SCORE = int(os.getenv("MIN_MATCH_SCORE", "75"))
PAGES_PER_QUERY = int(os.getenv("PAGES_PER_QUERY", "2"))  # 25 jobs per page
MAX_ATTEMPTS = int(os.getenv("MAX_ATTEMPTS", "3"))  # retries for a job whose JD or LLM call failed

# Integrations for main.py
NOTION_API_KEY = os.getenv("NOTION_API_KEY")
NOTION_DATABASE_ID = os.getenv("NOTION_DATABASE_ID")
GOOGLE_SHEET_ID = os.getenv("GOOGLE_SHEET_ID")
GOOGLE_CREDS_JSON = os.getenv("GOOGLE_CREDS_JSON")

# --- Candidate Profile Context ---
# Keep this in sync with the resume. The LLM writes the "tailored bullets" from it, so anything listed
# here can end up in an application. Only list tools that were used in real work.
CANDIDATE_NAME = "Aayushi Choubey"
CANDIDATE_FIRST_NAME = "Aayushi"
NOTICE_PERIOD_TEXT = "30-day notice (negotiable)"

CANDIDATE_PROFILE = """
Candidate: Aayushi Choubey
Education: B.Tech in Electrical Engineering, IIT Indore (2020-2024).
Current Role: Member of Technical Staff (Backend Software Engineer), Oracle Cloud Infrastructure, Compute Control Plane, Bengaluru (July 2024 - Present; Software Intern at Oracle in 2023).
Experience: ~2.3 years full time, excluding the internship. Target level: SDE-2 / Software Engineer II / Backend Engineer (2-4 YOE band).
Notice Period: 30 days (negotiable).
Compensation: minimum base Rs 24 LPA; expects about Rs 40 LPA total compensation (base / bonus / RSU split is flexible).

Verified stack (used in production work):
- Languages & frameworks: Java 17, Python, Go, C++, TypeScript/JavaScript, SQL, Bash; Dropwizard, Jersey/JAX-RS, Google Guice, OpenAPI, Flask-RESTX, Node.js, React, Next.js.
- Distributed systems & data: control-plane services, asynchronous workflows and state machines, idempotency, optimistic concurrency, Oracle Kiev (distributed KV store), Oracle DB (JDBC/JDBI), SQLite, BigQuery, Firebase.
- Cloud & tooling: OCI (Compute, Identity, Vault, Monitoring), GCP (Workflows, Batch, Vertex AI), Docker, Terraform, canary deployment, Maven, Git, JUnit, Mockito, JWT/TLS/FIPS crypto.
Known but NOT used professionally (skills section only, never in achievements): Spring Boot, MongoDB, MySQL.
NEVER claim: Kafka, Redis, PostgreSQL, Kubernetes, AWS, RabbitMQ.

Key achievements:
- Designed REST APIs and asynchronous state-machine workflows for zero-downtime instance decommissioning and safe live migrations.
- Mitigated thundering-herd race conditions in instance placement during massive parallel provisioning, removing stale-capacity failures and retry storms.
- Debugged authentication circuit-breaker failures across 7+ regions, cutting about 4 hours of delay per incident.
- Remediated vulnerable Maven/Artifactory configurations across 5+ partner teams while managing certificate rotation without build disruption.
- Project: GreenCompute, a carbon-aware cloud batch optimizer using Gemini, Cloud Workflows and BigQuery.
"""
