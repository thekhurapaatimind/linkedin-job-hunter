# ⚡ LinkedIn Job Hunter & Hiring Manager Lead Radar

> An autonomous, free-of-cost, headless pipeline that monitors LinkedIn content search feeds, bypasses dynamic DOM walls without paid scrapers (like Apify), evaluates hiring posts with Groq LLMs against candidate profiles, and dispatches one-tap copyable application pitches directly to Telegram.

[![GitHub Actions CI](https://img.shields.io/badge/GitHub%20Actions-Automated%20Cron-2088FF?style=flat&logo=githubactions&logoColor=white)](#github-actions-automation)
[![Python Version](https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat&logo=python&logoColor=white)](https://www.python.org/)
[![Playwright](https://img.shields.io/badge/Playwright-Headless%20Chromium-45ba4b?style=flat&logo=playwright&logoColor=white)](https://playwright.dev/)
[![Groq LLM](https://img.shields.io/badge/LLM-Groq%20Cloud-F55036?style=flat)](https://groq.com/)
[![Telegram Alerts](https://img.shields.io/badge/Telegram-Bot%20Alerts-2CA5E0?style=flat&logo=telegram&logoColor=white)](https://core.telegram.org/bots)

---

## 📸 In Action

### 1. Real-Time Lead Discovery & Match Scoring
The crawler filters out noise, detects posts with active hiring intent, and calculates technical pedigree and seniority alignment.

<!-- PLACEHOLDER: Image 1 (Terminal execution showing search queries and high match scores) -->
![CLI Lead Match Evaluation](assets/cli_eval_scoring.png)

### 2. Instant Actionable Telegram Alerts
Alerts arrive formatted with Markdown monospace code blocks: tap once to copy the public post comment, tap once to copy the private DM pitch tailored with the poster's first name, notice period, and domain achievements.

<!-- PLACEHOLDER: Image 2 (Telegram alert with copyable comment and private DM) -->
<p align="center">
  <img src="assets/telegram_lead_card.png" width="450" alt="Telegram Notification Lead Card" />
</p>

### 3. Serverless Execution via GitHub Actions
Runs unattended on an hourly cron schedule in GitHub Actions using ephemeral virtual displays and persisted workspace artifacts.

<!-- PLACEHOLDER: Image 3 (GitHub Actions Scheduled Job Hunter workflow runs) -->
![GitHub Actions Cron Execution](assets/github_actions_runs.png)

---

## 🎯 Key Highlights

- **100% Free & Self-Hosted:** No subscription proxies, paid scraping infrastructure, or Apify fees.
- **Resilient DOM Card Parsing:** Navigates modern compiled CSS-module containers without breaking on randomized class hashes (`.m6...`) by anchoring directly on author entity trees and DOM action menus.
- **Intelligent Redirect Unwrapping:** Decodes safety wrappers (`linkedin.com/safety/go?url=...`) and resolves short links (`lnkd.in`) to extract clean career URLs (`amazon.jobs`, Greenhouse, Lever) and recruiter emails.
- **LLM Match Calibration:** Uses Groq-hosted open-weights models to filter out:
  - Irrelevant seniority tiers (skipping 10+ YOE architect / Director mandates for 2–4 YOE candidates).
  - Candidate self-promotions ("open to work", "looking for roles").
  - Service consultancy mass drives that fall below target compensation thresholds.
- **Persistent Deduplication:** Local SQLite storage tracks scanned posts by unique post/author hashes to prevent duplicate alerts.
- **One-Tap Outreach:** Generates two tailored drafts:
  1. A conversational, brief public comment (<16 words).
  2. A high-conversion private connection note / DM (<85 words) personalized with the author's real name and core candidate metrics (e.g., immediate 15-day notice, high-scale control-plane achievements).

---

## 🏗️ System Architecture

```text
               +------------------------------------+
               |    LinkedIn Content Search Feed    |
               | (datePosted="past-24h", latest)    |
               +-----------------+------------------+
                                 |
                                 v
               +------------------------------------+
               |    Playwright Headless Chromium    |
               |  (Injected read-only li_at cookie) |
               +-----------------+------------------+
                                 |
                   Extract Card DOM Text,
                   Author Info & Contact URLs
                                 |
                                 v
               +------------------------------------+
               |      SQLite Cache (jobs.db)        |
               |   (Deduplicate via Post/URN ID)    |
               +-----------------+------------------+
                                 |  [If New Post]
                                 v
               +------------------------------------+
               |           Groq Cloud LLM           |
               |  (Match scoring & pitch synthesis) |
               +-----------------+------------------+
                                 |
                          [Score >= Threshold]
                                 |
                                 v
               +------------------------------------+
               |         Telegram Bot API           |
               |   (One-Tap Copyable Monospace DM)  |
               +------------------------------------+

```

---

## 📦 Project Structure

```text
linkedin-job-hunter/
├── .github/
│   └── workflows/
│       └── hunt.yml              # GitHub Actions hourly cron workflow
├── assets/                       # README preview images and screenshots
├── config.py                     # Candidate profile context and target thresholds
├── db.py                         # SQLite storage layer and deduplication checks
├── post_evaluator.py             # Groq LLM integration and prompt contracts
├── post_extractor.py             # Playwright DOM scraper & URL decoding engine
├── post_main.py                  # Main crawler controller orchestrating search
├── post_notifier.py              # Telegram message formatting and delivery
├── requirements.txt              # Production dependencies
├── .env.example                  # Environment template
└── README.md

```

---

## 🚀 Quickstart Setup

### 1. Prerequisites

* Python 3.10+
* Telegram Account (to receive bot alerts)
* Free [Groq Cloud](https://console.groq.com/) API Key
* Active LinkedIn session

### 2. Installation

Clone repository:

```bash
git clone [https://github.com/your-username/linkedin-job-hunter.git](https://github.com/your-username/linkedin-job-hunter.git)
cd linkedin-job-hunter

```

Create and activate virtual environment:

```bash
# Windows
python -m venv .venv
.venv\Scripts\activate

# macOS / Linux
python3 -m venv .venv
source .venv/bin/activate

```

Install dependencies and Chromium binaries:

```bash
pip install -r requirements.txt
playwright install chromium

```

---

## ⚙️ Configuration

Copy the example environment template:

```bash
cp .env.example .env

```

Populate the variables in `.env`:

```ini
# LinkedIn Read-Only Session Cookie
LINKEDIN_LI_AT_COOKIE="AQED..."

# Groq Cloud API Key
GROQ_API_KEY="gsk_..."

# Telegram Alert Configuration
TELEGRAM_BOT_TOKEN="123456789:ABCdef..."
TELEGRAM_CHAT_ID="987654321"

```

### Retrieving Your LinkedIn `li_at` Cookie

1. Open your browser where you are signed into LinkedIn.
2. Open Developer Tools (**F12**) $\rightarrow$ Navigate to the **Application** (or **Storage**) tab.
3. In the left panel, expand **Cookies** $\rightarrow$ click `https://www.linkedin.com`.
4. Copy the value of the cookie named `li_at`.
5. Paste it as `LINKEDIN_LI_AT_COOKIE` in your `.env`.

### Customizing the Candidate Profile & Queries

Open `config.py` to modify:

* `CANDIDATE_PROFILE`: Add your target roles, tech stack, key production achievements, target compensation band, and notice period.
* `MIN_MATCH_SCORE`: Set minimum score required to fire a Telegram notification (default: `75`; the workflow used 50 before, which let almost every job through).

Open `post_extractor.py` to adapt `MANAGER_POST_QUERIES` to your specific stack and location:

```python
MANAGER_POST_QUERIES = [
    '("SDE 2" OR "SDE-2" OR "Backend Engineer") "Java" "Bangalore"',
    '("hiring SDE 2" OR "hiring Backend") ("distributed systems" OR "microservices")',
    '("my team is hiring" OR "we are hiring") "Java" "Bangalore"'
]

```

---

## 🛠️ Usage

### Run the Lead Discovery Crawler

```bash
python post_main.py

```

### Test Extraction on a Single Specific Post URL

```bash
python test_post_pipeline.py

```

---

## 🤖 GitHub Actions Automation

To run the lead hunter autonomously on the cloud:

1. Push your repository to GitHub.
2. In your GitHub repo, navigate to **Settings** $\rightarrow$ **Secrets and variables** $\rightarrow$ **Actions**.
3. Create the following Repository Secrets:
* `LINKEDIN_LI_AT_COOKIE`
* `GROQ_API_KEY`
* `TELEGRAM_BOT_TOKEN`
* `TELEGRAM_CHAT_ID`


4. The workflow in `.github/workflows/hunt.yml` triggers via cron or can be triggered manually via the **Run workflow** button under **Actions**.

---

## 🛡️ Anti-Bot & Safe Automation Practices

* **Read-Only Sessioning:** The scraper never performs automated interactions, post creations, likes, or bulk network connection requests on LinkedIn.
* **Passive DOM Extraction:** Browser requests emulate natural user search sessions with standard desktop viewport parameters and localized headers.
* **Safe Rate Limiting:** Search crawls execute controlled delays between query pages to maintain healthy request intervals.

---

## 📄 License

Distributed under the MIT License. See `LICENSE` for more information.


## Changes in the 2026-12-09 review

* **Search**: `SEARCH_QUERIES` (one per line, or `||` separated) replaces the single long `SEARCH_KEYWORDS`; each query is crawled separately and de-duplicated. `PAGES_PER_QUERY` (default 2).
* **Pre-filters** (`filters.py`): title, company (services / staffing / Tier C / own employer) and stated-experience rules run before any LLM call. Extend the blocklist with the `BLOCKED_COMPANIES` env var (comma separated); change the experience ceiling with `MAX_MIN_YEARS` (default 5).
* **LLM** (`llm.py`): one shared client with fallback model, retries and a clear split between "rate limited, stop the run" and "this job failed, skip it".
* **Retries**: jobs whose description or LLM call failed are retried up to `MAX_ATTEMPTS` runs; alerts that failed to send stay `PENDING_ALERT` until delivered.
* **Posts without login**: set `BRAVE_API_KEY` or `SERPER_API_KEY` and the post hunter finds public LinkedIn posts through the search API (`POST_SOURCE=auto|web|browser|both`). This path is experimental and has only been unit tested. The cookie/browser path now fails loudly when `li_at` has expired.
* **Install**: `requirements.txt` is the lean job hunter; `requirements-posts.txt` adds Playwright; `requirements-dev.txt` adds pytest. Run `python -m pytest`.

## Career-page watcher (`career_watch.py`)

Polls the target companies' own career endpoints (list in `career_targets.py`) every 20 minutes via
`.github/workflows/career_watch.yml` and sends a Telegram alert when a matching role first appears, so the
application can go in among the first few dozen. State lives in `career_state.json`.

- Matching: engineering titles at SDE-2 up to Senior level (no staff, principal, lead, manager, intern), India locations.
  Set the repo variable `CAREER_ALL_LOCATIONS=1` to alert on every location.
- First run per company sends one baseline digest of the roles already open, then only new roles.
- Companies with no public feed are listed as `NOT MONITORED` in the run summary.
- Dry check without state or alerts: run the workflow with mode `discover`, or `python career_watch.py --discover --verbose --only Rubrik`.

### Career tracker (one tab per target company)

`career_watch.py` now also writes every matching role into the Job Hunt Master Tracker spreadsheet, one tab per company
(`tracker.py`). Columns: job id, title, location, Bangalore yes/no, minimum years, Claude match score, status, applied on,
resume used, URL, first seen, last update, notes. Status is yours to edit (New, Shortlisted, Applied, Interview, Offer,
Rejected, Closed, Skipped); Rejected and Closed rows show struck through. Existing rows are only ever filled in, never overwritten.

- Telegram alerts now cover Bengaluru and remote India only; set repo variable `CAREER_ALERT_ALL_CITIES=1` for every Indian city. The sheet always gets all of them.
- Match score and minimum years use Claude when the repo secret `ANTHROPIC_API_KEY` is set (model: variable `CAREER_SCORE_MODEL`, default `claude-sonnet-5-5`). Without it those cells stay blank (minimum years falls back to a text guess).
- One-off seed from Gmail history: run the Career Page Watcher workflow with mode `seed-tracker`.
