import os
from dotenv import load_dotenv

load_dotenv()

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")

# Notion Settings
NOTION_API_KEY = os.getenv("NOTION_API_KEY", "")
NOTION_DATABASE_ID = os.getenv("NOTION_DATABASE_ID", "")

SEARCH_KEYWORDS = os.getenv("SEARCH_KEYWORDS", "Java Backend Software Engineer")
SEARCH_LOCATION = os.getenv("SEARCH_LOCATION", "Bengaluru, Karnataka, India")
MIN_MATCH_SCORE = int(os.getenv("MIN_MATCH_SCORE", "75"))

CANDIDATE_PROFILE = """
Candidate Name: Aayushi Choubey
Role: Backend Software Engineer / Distributed Systems Engineer (2+ years of experience)
Education: B.Tech, Electrical Engineering, IIT Indore (2024)

Primary Technical Stack:
- Core Languages: Java 17, Java 11/8, Python 3, SQL, Bash
- Backend Frameworks & Web: Dropwizard 3, Jersey 2 (JAX-RS), Google Guice (Inversion of Control/DI), REST APIs, OpenAPI/Swagger 2.0, Jackson
- Concurrency & Architecture: Distributed Systems, Asynchronous State-Machine Workflows, Optimistic Concurrency Control (OCC / Row Revisioning), Idempotency, Circuit Breakers, Retry/Backoff Strategies, Thundering-Herd Mitigation
- Cloud & Infrastructure: Oracle Cloud Infrastructure (OCI), GCP, Terraform (HCL), Docker, Linux, OCI DevOps/Shepherd, CI/CD Canary Deployments, Microservices
- Data Stores & Persistence: Oracle Kiev (Transactional Key-Value/Document Store with ACID & OCC), Oracle DB, MySQL, JDBI 3, BigQuery
- Security & Compliance: FIPS Cryptographic Compliance, HashiCorp Vault / Secret Service, JWT/Nimbus JOSE, TLS/Certificates, Supply-Chain Security
- Testing & Code Quality: JUnit 5/Jupiter, Mockito, JaCoCo (>80% coverage), SpotBugs, PMD, Checkstyle, Static Analysis
- Observability: OpenCensus, Dropwizard Metrics/Codahale, SLF4J, Logback structured logging, Request Tracing

Key Work Experience (Oracle Cloud Infrastructure - MTS):
- Designed and developed Java REST APIs and asynchronous workflows to automate instance decommissioning and hardware retirement with zero-downtime migration.
- Fixed race conditions during thundering-herd instance launches using optimistic concurrency control (row revisioning in Kiev), preventing retry storms and provisioning outages.
- Resolved distributed authentication circuit-breaker failures across 7+ global regions.
- Automated large-scale cloud instance provisioning across thousands of hosts using Terraform and OCI Java SDK.
- Implemented static analysis (SpotBugs, Checkstyle, PMD) and supply-chain artifact security across CI/CD release pipelines.

Target Roles:
- Backend Software Engineer (Java)
- Distributed Systems Engineer
- Cloud Infrastructure Software Engineer
- Member of Technical Staff (MTS) / SDE-2

Target Locations:
- Bengaluru, Karnataka, India (or Remote)
"""