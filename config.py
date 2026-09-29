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
    "Java Backend Engineer Dropwizard Microservices Distributed Systems"
)
SEARCH_LOCATION = os.getenv("SEARCH_LOCATION", "Bengaluru, Karnataka, India")
MIN_MATCH_SCORE = int(os.getenv("MIN_MATCH_SCORE", "72"))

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
Education: B.Tech in Electrical Engineering, Indian Institute of Technology (IIT) Indore (2020 - 2024).
Current Role: Member Technical Staff (Backend Software Engineer) at Oracle Cloud Infrastructure (OCI) in Bengaluru (July 2024 - Present, plus 3-month Software Intern at Oracle in 2023). Total Experience: ~2 Years 3 Months.
Notice Period: 15 Days or less (Immediate / Short Notice).
Target Compensation: 30 LPA Fixed and above (Tier-1 Product / High-Scale Startups / SDE-2).

Core Technical Stack:
- Languages & Frameworks: Java 17, Dropwizard 3, Spring Boot 3, Python 3.13, Golang, RESTful APIs, Google Guice.
- Distributed Systems & Cloud: High-scale distributed control plane, asynchronous workflows, state-machine driven automation, microservices, Oracle Kiev (Distributed KV store), Terraform (HCL), Docker, CI/CD, DevSecOps.
- Key Achievements:
  * Control Plane Lifecycle: Designed zero-downtime Java 17 REST APIs and state-machine asynchronous workflows for large-scale compute instance decommissioning and safe live migrations.
  * Concurrency & Race Condition Elimination: Engineered relationship-aware deletion safeguards and mitigated a recurring thundering-herd race condition in NUMA-aware instance placement, eliminating stale-capacity failures and retry storms during massive parallel provisioning.
  * Infrastructure Reliability: Debugged authentication circuit-breaker failures across 7 region builds, reducing 4 hours of launch delay per incident. Automated host provisioning across hundreds of backend hosts with Terraform.
  * Security: Remediated vulnerable Maven/Artifactory configurations across 5 partner infrastructure teams, ensuring automated dependency patching and zero-downtime certificate rotation.
  * Projects: GreenCompute — Carbon-aware batch workload optimizer using spot vs. standard VM pricing and grid carbon intensity metrics.
"""