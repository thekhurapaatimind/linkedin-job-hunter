"""Candidate profiles. Each pipeline is given one profile; nothing else in the code names a person.

Keep each profile in sync with that person's resume. The LLM writes pitch bullets from it, so only list
tools that were used in real work, and keep the "never claim" list accurate.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class CandidateProfile:
    name: str
    headline: str          # one line used in prompts, e.g. "~2.3 YOE, ex-OCI MTS, IIT Indore 2024"
    target: str            # level and pay the candidate is aiming for
    notice_period: str
    details: str           # full verified profile given to the model

    @property
    def first_name(self) -> str:
        return self.name.split()[0]


AAYUSHI = CandidateProfile(
    name="Aayushi Choubey",
    headline="~2.3 YOE backend engineer, ex-OCI MTS, IIT Indore 2024",
    target=("SDE-2 / L2 / Senior Software Engineer (2-4 YOE band) at product companies, total compensation about "
            "Rs 40 LPA (minimum base Rs 24 LPA)"),
    notice_period="30-day notice (negotiable)",
    details="""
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
""".strip(),
)

ABHINAV = CandidateProfile(
    name="Abhinav Yadav",
    headline="2.5 YOE data platform engineer at Arcesium, IIT Indore 2024",
    target="backend, data platform, data engineering or infrastructure roles; Bengaluru preferred",
    notice_period="negotiable",
    details="""
Abhinav Yadav, Software Engineer at Arcesium (Bengaluru), 2.5 years of experience (Jul 2024 to now).
B.Tech Electrical Engineering, IIT Indore 2024, CGPA 9.40, Institute Gold Medal.
Verified skills: Python, SQL, Java (skills-line level), Bash, JavaScript, C++, Apache Spark / PySpark, Delta Lake,
Snowflake, DuckDB, Airflow, Argo Workflows, Kubernetes, Docker, Terraform, Kustomize, AWS (S3, SQS, SNS, EC2, IAM),
GitLab CI/CD, GitHub Actions, Datadog, Prometheus, SonarQube, FastAPI, REST APIs, React, Node.js, LLM agents / OpenAI API.
Work: owns a Spark-on-Kubernetes computation engine in 5 client environments, native Spark migration, SQS extractor
redesign, 16-platform historical backfill, 9 custom PySpark operators, LLM debugging and ingestion agents, on-call.
NOT skills he has (never credit these): Spring, Kafka, Flink, Redis, PostgreSQL, Go, Scala, GCP, Azure, Hadoop/Hive,
dbt, ML model training.
Wants: backend, data platform, data engineering, infrastructure roles. Bengaluru preferred; Hyderabad, Pune, Gurugram ok.
Hard seniority rule: a role asking for 5 or more minimum years is a stretch (cap score at 65). Asking 3 to 4 is fine.
""".strip(),
)


PROFILES = {"aayushi": AAYUSHI, "abhinav": ABHINAV}


def profile_for(candidate: str) -> CandidateProfile:
    try:
        return PROFILES[candidate.strip().lower()]
    except KeyError:
        raise ValueError(f"unknown CANDIDATE {candidate!r}; expected one of {sorted(PROFILES)}") from None
