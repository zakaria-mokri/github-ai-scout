# API Contracts and Data Structures

The API is defined in `main.py`. All paths below are relative to the local server at `http://127.0.0.1:8000`. The service is not authenticated; do not expose it publicly as-is.

## Route inventory

| Method | Path | Purpose |
|---|---|---|
| GET | `/` | Serve the browser UI |
| GET | `/api/health` | Backend + Ollama model presence + configuration flags |
| POST | `/api/analyze` | Analyze a public GitHub repository and save its report |
| GET | `/api/history` | Return saved analysis reports |
| GET | `/api/monitor/status` | Return persisted scan health, watchlist metrics and recent scan events |
| GET | `/api/github/rate-limit` | On-demand GitHub API quota lookup |
| GET | `/api/watchlists` | List saved keyword watchlists |
| POST | `/api/watchlists` | Create a watchlist |
| DELETE | `/api/watchlists/{watch_id}` | Delete a watchlist and related discoveries |
| POST | `/api/watchlists/{watch_id}/scan` | Trigger an immediate scan |
| GET | `/api/discoveries` | List latest discovery matches |

## Example: analyze request

```http
POST /api/analyze
Content-Type: application/json

{"url":"https://github.com/ollama/ollama", "purpose":"Run local AI models via Python"}
```

A successful response includes (among other properties): `repo`, `score` (legacy alias), `quality_score`, `purpose_fit_score` (nullable), `purpose`, `signals`, `review`, `alternatives`, `ai_used`, `ai_error`, `alternatives_error`, and `disclaimer`. The response is also saved in `analyses.report_json`.

When Ollama fails, `ai_used` becomes `false`, `ai_error` explains the issue, and the metadata-only fallback review remains available. `purpose_fit_score` is null rather than invented. When alternative search fails, analysis can still return with `alternatives_error`.

## Example: create watchlist

```http
POST /api/watchlists
Content-Type: application/json

{"keywords":["video editing","AI subtitles"],"interval_minutes":60}
```

Input constraints: 1–8 keywords, each at most 60 characters; interval 15–10,080 minutes. This lightweight app allows at most 20 watchlists. The scan endpoint returns `status`, `new`, and scan coverage fields (e.g. `searched_from`, `result_cap_hit`).

## SQLite tables

| Table | Purpose | Notable fields |
|---|---|---|
| `watchlists` | User subscriptions and scan progress | `keywords`, `interval_minutes`, `last_attempt_at`, `last_success_at`, `failure_count`, `next_retry_at` |
| `discoveries` | Deduplicated repository matches | unique (`watchlist_id`,`repo_full_name`), `match_score`, `discovered_at` |
| `analyses` | Persisted GitHub/AI reports | `repo_full_name`, `purpose`, `report_json`, `created_at` |
| `scan_events` | Auditable attempt outcomes | `status`, `new_count`, `candidates_count`, `partial`, `created_at` |
| `notification_queue` | Durable Telegram outbox | `status`, `attempts`, `next_attempt_at`, `sent_at`, `last_error` |

SQLite uses WAL mode locally. Do not make a handover backup by copying only `scout.db` while the application is running; use SQLite backup APIs or shut down cleanly and back up all consistent state.

## Errors and API rates

- Invalid repository URL or invalid watchlist input: FastAPI validation errors (422).
- Unknown watchlist: 404.
- GitHub failures are typically mapped to 502 for interactive requests; rate-limit handling in the monitor records failures and retry delays.
- Rate-limit `/api/github/rate-limit` is a **live** request triggered on demand; Monitoring status reads local database state.
- GitHub search retrieves up to three 50-item pages per keyword and records partial results when capped or flagged by GitHub. These are not exhaustive coverage guarantees.
