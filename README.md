# jobhunter

Finds fitting software roles early, scores them against a candidate profile with an LLM, and sends the good ones
to Telegram and a Google Sheets tracker. It runs unattended on GitHub Actions.

It has three pipelines that share one set of building blocks:

| Command | What it does | State |
|---|---|---|
| `python -m jobhunter hunt` | LinkedIn guest job search → screening rules → LLM evaluation → Telegram, Sheets, Notion | `data/jobs.db` |
| `python -m jobhunter posts` | Hiring-manager posts on LinkedIn → LLM evaluation with a drafted comment and DM → Telegram, Sheets | `data/jobs.db` |
| `python -m jobhunter watch` | 20 target companies' own career pages (Greenhouse, Lever, Ashby, Workday, …) → instant alert for new roles → one tracker tab per company, scored by Claude | `data/career_state.json` |

<p align="center"><img src="docs/images/telegram_lead_card.png" width="420" alt="Telegram alert" /></p>

## Architecture

```mermaid
flowchart LR
    subgraph Sources
        LI[LinkedInJobBoard]
        PS[PostSource<br/>web search / browser]
        CO[Company → JobSource<br/>via SourceFactory]
    end
    subgraph Decide
        SC[ScreeningChain<br/>title · company · experience]
        EV[JobEvaluator / PostEvaluator / MatchScorer]
        LLM[LLMClient<br/>Groq fallback · Claude CLI · Claude API]
    end
    subgraph Deliver
        TG[Notifier<br/>Telegram]
        SK[SinkGroup<br/>Sheets · Notion]
        TR[CareerTracker<br/>tab per company]
    end
    LI --> SC --> EV
    PS --> EV
    CO --> TR
    EV --> LLM
    EV --> TG & SK
    CO --> TG
    TR --> EV
```

Each pipeline is a `Pipeline` subclass (`setup → items → process → finish`). `app.py` is the only place that
reads `Settings` and wires concrete classes together; everything else receives its collaborators through its
constructor, so tests use small fakes and don't patch module globals.

```
src/jobhunter/
├── cli.py, __main__.py     command line (hunt | posts | watch | tracker)
├── app.py                  composition root: builds pipelines from Settings
├── config/                 Settings (env, read once), CandidateProfile (one per person)
├── core/                   domain models, errors, HTTP client with retries, text helpers
├── sources/                JobSource interface + one class per ATS / company site, SourceFactory registry
├── companies/              Company (ordered sources, fallback) and the target catalog
├── linkedin/               guest job board, hiring-post sources (search API or Playwright)
├── screening/              ScreeningRule chain, RoleMatcher for career pages
├── llm/                    LLMClient interface, Groq / Claude CLI / Claude API, FallbackLLM, factory
├── evaluation/             JobEvaluator, PostEvaluator, MatchScorer, prompts
├── notifications/          Notifier interface, Telegram, message templates
├── sinks/                  Sink interface, SinkGroup fan-out, Google Sheets, Notion
├── storage/                SQLite repositories, JSON watch state
├── tracker/                CareerTracker (sheet tab per company) and its layout
└── pipelines/              Pipeline template + job hunt, post hunt, career watch
```

## Class diagram

The main abstractions and who implements or uses them. Dashed arrows are "depends on"; hollow-triangle arrows are
"implements / extends". `App` (the composition root) is the only class that knows the concrete types.

```mermaid
classDiagram
    direction LR

    class JobSource {
        <<abstract>>
        +fetch_jobs() List~Job~
        #_fetch() List~Job~*
        +description(job) str
    }
    class SourceFactory {
        +register(kind)$
        +create(spec, http)$ JobSource
    }
    class Company {
        +name
        +sources
        +open_roles(build, preferred) List~Job~
    }
    JobSource <|-- GreenhouseSource
    JobSource <|-- LeverSource
    JobSource <|-- AshbySource
    JobSource <|-- WorkdaySource
    JobSource <|-- JobviteSource
    JobSource <|-- RipplingSource
    JobSource <|-- EightfoldSource
    JobSource <|-- AtlassianSource
    JobSource <|-- MicrosoftSource
    JobSource <|-- GoogleSource
    JobSource <|-- DEShawSource
    SourceFactory ..> JobSource : creates by kind
    Company ..> SourceFactory : builds sources in order

    class ScreeningRule {
        <<abstract>>
        +check(role) Rejection
        #reason(role) str*
    }
    class ScreeningChain {
        +first_rejection(role) Rejection
    }
    ScreeningRule <|-- TitleRule
    ScreeningRule <|-- CompanyBlocklistRule
    ScreeningRule <|-- ExperienceRule
    ScreeningChain o-- ScreeningRule

    class LLMClient {
        <<abstract>>
        +complete_json(prompt) dict*
    }
    LLMClient <|-- OpenAICompatibleModel
    LLMClient <|-- ClaudeCliClient
    LLMClient <|-- AnthropicApiClient
    LLMClient <|-- FallbackLLM
    FallbackLLM o-- LLMClient

    class Notifier {
        <<abstract>>
        +send(text) bool*
    }
    Notifier <|-- TelegramNotifier
    Notifier <|-- RecordingNotifier

    class Sink~T~ {
        <<abstract>>
        +publish(item, result)*
    }
    Sink <|-- SheetJobSink
    Sink <|-- SheetPostSink
    Sink <|-- NotionJobSink
    Sink <|-- SinkGroup
    SinkGroup o-- Sink

    class PostSource {
        <<abstract>>
    }
    PostSource <|-- WebSearchPostSource
    PostSource <|-- BrowserPostSource

    class Pipeline~T~ {
        <<abstract>>
        +run() int
        +setup()
        +items() Iterable~T~*
        +process(item)*
        +finish() int
    }
    Pipeline <|-- JobHuntPipeline
    Pipeline <|-- PostHuntPipeline
    Pipeline <|-- CareerWatchPipeline

    JobHuntPipeline ..> LinkedInJobBoard
    JobHuntPipeline ..> ScreeningChain
    JobHuntPipeline ..> JobEvaluator
    JobHuntPipeline ..> Notifier
    JobHuntPipeline ..> Sink
    PostHuntPipeline ..> PostSource
    PostHuntPipeline ..> PostEvaluator
    PostHuntPipeline ..> Notifier
    PostHuntPipeline ..> Sink
    CareerWatchPipeline ..> Company
    CareerWatchPipeline ..> RoleMatcher
    CareerWatchPipeline ..> CareerTracker
    CareerWatchPipeline ..> Notifier
    JobEvaluator ..> LLMClient
    PostEvaluator ..> LLMClient
    MatchScorer ..> LLMClient
    CareerTracker ..> MatchScorer

    class App {
        <<composition root>>
        +job_hunt()
        +post_hunt(min_score)
        +career_watch(only)
        +tracker()
    }
    App ..> Pipeline : wires concrete classes
```

## Design patterns and principles used

| Pattern / principle | Where | Why it is there |
|---|---|---|
| **Interface + polymorphism** | `sources/base.py` `JobSource` | Greenhouse, Lever, Workday, D. E. Shaw's site, … each implement `_fetch()` (and optionally `description()`). Callers never check which one they have. |
| **Factory method + registry** | `SourceFactory.register("greenhouse")` | A company is plain data: `company("Stripe", ("greenhouse", "stripe"))`. Supporting a new ATS is one decorated class; nothing else changes (**Open/Closed**). |
| **Template method** | `JobSource.fetch_jobs`, `pipelines/base.py` `Pipeline.run` | The fixed steps (normalise, loop, stop early, summarise) live once in the base class; subclasses fill in only what differs. |
| **Chain of responsibility** | `screening/rules.py` `ScreeningChain`, `Company.open_roles` | Rules are asked in turn and the first rejection wins, before any paid LLM call. A company's sources are tried in turn until one returns jobs. |
| **Strategy** | `LLMClient`, `Notifier`, `PostSource` | The same evaluator runs on Groq, the Claude CLI or the Claude API. The post hunt uses a search API or a browser depending on configuration. |
| **Composite** | `FallbackLLM`, `SinkGroup` | A list of clients or sinks behaves as one. `SinkGroup` isolates failures, so a broken sheet never blocks the alert. |
| **Observer** | `Sink.publish` | Recording destinations subscribe to "this job matched"; the pipeline doesn't know how many there are. |
| **Repository** | `storage/` | Pipelines ask `should_process` / `save`; SQL and JSON formats stay in one place. |
| **Dependency inversion** | `app.py` | High-level pipelines depend on interfaces; concrete classes are chosen only in the composition root. |
| **Single responsibility** | everywhere | Fetching, screening, scoring, notifying, recording and persisting are separate classes with separate tests. |
| **KISS / YAGNI** | | No DI framework, no plugin loader, no async: a registry dict and constructors are enough at this scale. |

## Run it locally

```bash
python -m venv .venv && . .venv/bin/activate      # Windows: .venv\Scripts\Activate.ps1
pip install -e ".[dev]"                            # add ".[posts]" for the Playwright post source
cp .env.example .env                               # fill in what you need; missing features are skipped
python -m pytest
python -m jobhunter watch --discover --only Stripe,Rubrik -v   # dry run: no state, no alerts
```

## Configuration

Everything is read from environment variables in `config/settings.py` (GitHub repo secrets and variables in CI).

| Variable | Used by | Notes |
|---|---|---|
| `GROQ_API_KEY` (or `OPENAI_API_KEY`) | hunt, posts | job and post evaluation |
| `CLAUDE_CODE_OAUTH_TOKEN` / `ANTHROPIC_API_KEY` | watch | tracker match score; the token (from `claude setup-token`) uses a Claude subscription |
| `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` | all | alerts |
| `GOOGLE_SHEET_ID`, `GOOGLE_CREDS_JSON` | all | service-account JSON or a path to it |
| `NOTION_API_KEY`, `NOTION_DATABASE_ID` | hunt | optional Kanban card per match |
| `LINKEDIN_LI_AT_COOKIE` / `BRAVE_API_KEY` / `SERPER_API_KEY` | posts | `POST_SOURCE=auto\|web\|browser\|both` |
| `SEARCH_QUERIES`, `SEARCH_LOCATION`, `MIN_MATCH_SCORE`, `PAGES_PER_QUERY` | hunt | queries one per line or `\|\|` separated |
| `BLOCKED_COMPANIES`, `MAX_MIN_YEARS` | hunt, posts | extra blocklist names; experience ceiling |
| `CAREER_ALERT_ALL_CITIES`, `CAREER_ALL_LOCATIONS`, `CAREER_SCORE_MODEL`, `CAREER_SCORE_MAX` | watch | alerts default to Bengaluru and remote |

Candidate profiles live in `config/candidates.py`; target companies in `companies/catalog.py`.

## GitHub Actions

| Workflow | Schedule | Command |
|---|---|---|
| `hunt.yml` | every 4 h | `python -m jobhunter hunt` |
| `post_hunt.yml` | every 4 h | `python -m jobhunter posts --min-score 70` |
| `career_watch.yml` | self-looping every 90 min (cron every 3 h is only a backstop) | `python -m jobhunter watch` |
| `tests.yml` | every push and PR | lint and `pytest` |

Each run commits its state file back to `main`, so the next run knows what it has already seen.

## Adding a company or an ATS

```python
# companies/catalog.py
company("Acme", ("greenhouse", "acme"), ("lever", "acme"))   # sources tried in order

# sources/ats.py
@SourceFactory.register("smartrecruiters")
class SmartRecruitersSource(JobSource):
    def _fetch(self) -> list[Job]:
        data = self.http.get_json(f"https://api.smartrecruiters.com/v1/companies/{self.arg}/postings")
        return [Job(p["id"], p["name"], p["location"]["city"], p["ref"]) for p in data["content"]]
```

Check it with `python -m jobhunter watch --discover --only Acme`.

## Safety

The tool only reads public pages and APIs. It never applies, comments or messages anyone. Scraped text is put in
fenced blocks in the prompts, and the model is told to treat it only as data. The model is also told never to
credit skills the candidate doesn't have.
