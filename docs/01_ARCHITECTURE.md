# Architecture and Engineering Design

## Objective and requirements

GitHub AI Scout is a local-first web application that lets a user (1) paste a public GitHub repository URL; (2) receive a heuristic quality assessment, strengths, risks, and a local LLM-generated purpose-fit assessment; (3) see related or purpose-matched repository candidates; and (4) monitor saved GitHub keyword watchlists for newly created repositories. The solution avoids per-call cloud LLM charges by using a local Ollama service.

## Actual technology stack

| Layer | Implemented technology | Why it exists |
|---|---|---|
| Browser UI | HTML, CSS, vanilla JavaScript | Local dashboard, forms, charts/status, reports, monitoring and comparisons |
| Server | Python + FastAPI + Uvicorn | JSON API, data orchestration and scheduler lifespan |
| GitHub integration | `httpx` async REST client | Snapshot metadata, README, file tree, latest release, search and rate-limit lookup |
| AI | Ollama `/api/chat` + `qwen3.5:9b` | Local structured JSON review and suitability estimate |
| State | SQLite, WAL mode | Watchlists, deduplicated discoveries, scan events, alert queue, analysis history |
| Scheduling | `asyncio` in-process task | Checks due watchlists; retry and shutdown handling |
| Alerts | Optional Telegram Bot API | Queued, retried new-discovery notifications |
| Packaging | Python requirements, Dockerfile, Compose | Installation alternatives; deployment not performed by developer |

**Important:** The running v1.0 UI is not built in Next.js or React. It is a static HTML/CSS/JS UI served by FastAPI.

## Context diagram

```mermaid
flowchart LR
    Person[End user] --> Browser[Browser UI]
    Browser --> API[FastAPI service]
    API --> GitHub[GitHub REST API]
    API --> Ollama[Local Ollama + Qwen]
    API --> DB[(SQLite)]
    API --> Scheduler[asyncio scheduler]
    Scheduler --> GitHub
    Scheduler --> DB
    Scheduler --> Telegram[Optional Telegram Bot API]
```

## Repo evaluation flow

```mermaid
sequenceDiagram
    participant U as Browser
    participant A as FastAPI
    participant G as GitHub API
    participant L as Local Ollama
    participant D as SQLite
    U->>A: POST /api/analyze {url,purpose}
    A->>G: GET repo, README, tree, latest release
    G-->>A: Repository snapshot
    A->>A: calculate_signals(snapshot)
    A->>L: POST /api/chat structured review
    alt AI returns valid JSON
        L-->>A: strengths, risks, fit score, verdict
    else AI unavailable/invalid
        A->>A: fallback_review (fit score null)
    end
    A->>G: GitHub search for alternatives
    G-->>A: Search candidates
    A->>A: rank_alternatives
    A->>D: save_analysis(report)
    A-->>U: Complete report JSON
```

**Quality versus compatibility:** `calculate_signals` scores observable project metadata. `ollama_review` asks Qwen for textual review, verdict, and `purpose_fit_score` (0–100 or null). `clean_review` constrains formats; an extreme mismatch can force the verdict to Avoid. There is no comprehensive execution-based validation of a repository's code.

## Quality formula (observable heuristic)

| Category | Maximum score |
|---|---:|
| README and documentation | 20 |
| Tests/CI/lockfiles/contributing file presence | 20 |
| Recency of latest push | 20 |
| GitHub license metadata present | 15 |
| Stars and forks thresholds | 10 |
| Latest release and issues enabled | 15 |
| Evidence adjustment | -5 by default; additional -10 if archived; -3 if tree truncated |

Raw score is capped at 100, and adjustments are applied afterward. A score of 95 is not a verification of code quality or security.

## Scheduled discovery flow

```mermaid
flowchart TD
    Tick[Scheduler wake every 45 s] --> Due{Watchlist due?}
    Due -- No --> Sleep[Wait for next cycle]
    Due -- Yes --> Start[Mark scan attempt]
    Start --> Search[Search new repos with GitHub filters]
    Search --> Match[Keyword + freshness + activity + popularity score]
    Match --> DeDupe[Deduplicate by watchlist + repo name]
    DeDupe --> Save[Persist discoveries and scan event]
    Save --> Queue[Queue Telegram alerts if configured]
    Search -->|Rate-limit or failure| Backoff[Record error + retry/backoff]
    Backoff --> Tick
```

## Processing and boundaries

- **GitHub** is the sole external repository-data source; no arbitrary repository URL fetching is performed by the REST client.
- **LLM content is untrusted:** README, description, paths and metadata are passed as data, not executable instructions; prompt-injection risks remain, as with any LLM.
- **Database consistency:** `storage.py` migrates schema and maintains watchlist, scan, queued alert and saved-report records.
- **Scheduler topology:** exactly one Uvicorn process/worker should run the in-process scheduler; this is not a multi-replica distributed job queue.
- **Running project code:** the analyzer does **not** clone and execute arbitrary repositories as part of normal evaluation.

## Module responsibilities

| Source | Principal role |
|---|---|
| `main.py` | Application lifecycle, request models and API endpoints |
| `github_client.py` | GitHub requests, URL validation, rate-limit exceptions, pagination |
| `analyzer.py` | Quality signals, local AI prompt/response validation, alternative search |
| `monitor.py` | Scheduled scans, relevance and retry logic, Telegram delivery |
| `storage.py` | Schema migration, transactions, reports, scan events and queue |
| `static/app.js` | UI navigation, fetch calls, report rendering and monitoring |
| `tests/` | Mocked component, API and persistence tests |
