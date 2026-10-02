import os
from dotenv import load_dotenv

load_dotenv()

# --- Common Credentials ---
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY") or os.getenv("GROQ_API_KEY")
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")
LINKEDIN_LI_AT_COOKIE = os.getenv("LINKEDIN_LI_AT_COOKIE", "")

# --- Job Hunter (main.py) Configuration ---
SEARCH_KEYWORDS = os.getenv(
    "SEARCH_KEYWORDS",
    '("SDE 2" OR "SDE II" OR "Software Engineer II" OR "Backend Engineer") AND (Java OR "Spring Boot") AND ("Distributed Systems" OR Microservices) NOT (Senior OR "Sr." OR Lead OR Principal OR Architect OR Director OR Manager)'
)
SEARCH_LOCATION = os.getenv("SEARCH_LOCATION", "Bengaluru, Karnataka, India")
MIN_MATCH_SCORE = int(os.getenv("MIN_MATCH_SCORE", "78"))  # Bumped from 72 to eliminate borderline roles

# Integrations for main.py
NOTION_API_KEY = os.getenv("NOTION_API_KEY")
NOTION_DATABASE_ID = os.getenv("NOTION_DATABASE_ID")
GOOGLE_SHEET_ID = os.getenv("GOOGLE_SHEET_ID")
GOOGLE_CREDS_JSON = os.getenv("GOOGLE_CREDS_JSON")

# --- Candidate Profile Context (Used by post_main.py & main.py) ---
CANDIDATE_NAME = "Aayushi Choubey"
CANDIDATE_FIRST_NAME = "Aayushi"

CANDIDATE_PROFILE = """
Candidate: Aayushi Choubey
Education: B.Tech in Electrical Engineering, Indian Institute of Technology (IIT) Indore (Graduation: 2024)[cite: 7].
Current Role: Member of Technical Staff (Backend Software Engineer) at Oracle Cloud Infrastructure (OCI) in Bengaluru (July 2024 – Present; 3-month Software Intern at Oracle in 2023)[cite: 7].
Total Full-Time Professional Experience: ~2 Years 3 Months (Strict Level: SDE-2 / L4 / Mid-Level).
Notice Period: Immediate to 15 Days[cite: 1, 2].
Target Compensation: ₹35L–₹40L+ CTC (Tier-1 Product Companies, High-Scale Tech Unicorns, Global MNCs)[cite: 1].

Core Technical Stack:
- Languages & Frameworks: Java 17, Spring Boot 3, Dropwizard, Python, Golang, RESTful APIs, Google Guice, JAX-RS[cite: 1, 7].
- Distributed Systems & Cloud: High-scale distributed control plane, asynchronous workflows, state machines, microservices, Oracle Kiev (Distributed KV store), MySQL, MongoDB, Terraform (IaC), Docker, CI/CD[cite: 1, 7].
- Key Achievements:
  * Control Plane & Workflows: Designed REST APIs and asynchronous state-machine workflows for zero-downtime instance decommissioning and safe live migrations[cite: 7].
  * Concurrency & Race Conditions: Mitigated thundering-herd race conditions in NUMA-aware instance placement during massive parallel provisioning, eliminating stale-capacity failures and retry storms[cite: 7].
  * Infrastructure Reliability: Debugged authentication circuit-breaker failures across 7+ regions, cutting 4 hours of delay per incident[cite: 7].
  * Supply-Chain Security: Remediated vulnerable Maven/Artifactory configurations across 5+ partner teams, managing certificate rotation without build disruptions[cite: 7].
  * Projects: GreenCompute — Carbon-aware cloud batch optimizer using Gemini 2.5 Flash, Cloud Workflows, and BigQuery[cite: 7].
"""