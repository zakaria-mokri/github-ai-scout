# GitHub AI Scout — v1.1 update

## Added
- A plain-language “Explain it better” card in each new repository analysis.
- Simple “what it does,” repository-specific analogy, benefits, risks, and takeaway.
- Evidence-limited metadata fallback when Ollama cannot complete an analysis.
- Compatibility with existing saved reports; no database change.
- Regression coverage for the new JSON fields and fallback behavior.

## Preserved
- Existing analysis scores and AI review, alternatives, watchlists, monitoring, alerts, and reports.

---

# GitHub AI Scout — v1.0 upgrade

## Added
- Monitoring dashboard with scan events, next due time, failure details, discovered counts, and queued/sent Telegram alerts.
- On-demand GitHub API rate limit lookup.
- Paginated repository discovery (up to 150 items per keyword) with visible partial-coverage warnings.
- Exponential scan retry/backoff and rate-limit-aware next retry.
- SQLite schema migration and durable retryable Telegram alert queue.
- Saved report side-by-side comparison.
- More cautious metadata-based quality scores (explicit -5 evidence adjustment, archived/truncated deductions).
- New mocked regression/integration tests for GitHub and Ollama pathways, SQLite migration, monitoring and notifications.

## Preserved
- Repository analyzer and local Ollama/Qwen integration.
- Watchlists and existing discoveries.
- Historical reports and v0.2 purpose-fit scores.
- Existing `.env`, `.venv` and database files when installed using the provided installer.

## Known limitations
- Local scheduler requires one active process and an awake computer.
- GitHub indexing and query caps can omit matches.
- Metadata quality and AI fit scores are not security reviews.
- Telegram retries are at-least-once, so a crash can duplicate a delivered message.
- An internet connection is still necessary to search GitHub; AI inference remains local.
