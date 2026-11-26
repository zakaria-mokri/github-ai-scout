# Testing Evidence and Acceptance Notes

## Automated regressions — PASS

The user's last Mac run printed `17 passed in 0.37s` after installing pytest in the project virtual environment. Python byte-compilation and `node --check static/app.js` both succeeded. Four live local routes returned HTTP success: health, watchlists, discoveries, history. Ollama's `/api/tags` listed `qwen3.5:9b`.

An isolated recheck of the uploaded source also produced **17 passed** and a clean Node syntax check. These tests are primarily mocked; they are not claims of complete production coverage or an independent external penetration test.

| Area | Evidence | Result |
|---|---|---|
| Input and metadata | unit tests in `tests/test_core.py` | Passed |
| New quality score ceiling | `tests/test_upgrade.py` | Passed |
| JSON fit score validation | `tests/test_upgrade.py` | Passed |
| SQLite migration and alert queue | Temporary-file database test | Passed |
| Retry backoff decision | Tests and manual simulation | Passed |
| Scanner deduplication | Mock GitHub search + temporary SQLite | Passed |
| FastAPI analysis and monitoring endpoints | Mocked `TestClient` | Passed |
| GitHub pagination/rate-limit response | Mock HTTP transport | Passed |
| Telegram queue delivery accounting | Mock notification transport | Passed |

## Manual end-to-end tests observed on user's Mac

| Workflow | Evidence observed | Outcome |
|---|---|---|
| Ollama ready | `/api/tags` returned model `qwen3.5:9b` | Pass |
| AI reviews | Dashboard labeled Ollama AI review and provided recommendations | Pass |
| Good fit and bad fit | Video editor vs unsuitable local-LLM server generated different suitability estimates | Pass |
| Saved report reopen | Report reopened with quality + compatibility scores | Pass |
| Manual keyword scan | Scanned three keyword queries and saved new discoveries | Pass |
| Automatic scan | New watchlist ran without pressing Scan now, discovering matches | Pass |
| Backoff logic | After two failures, 20 min => False and 31 min => True | Pass (simulation only) |
| Monitoring dashboard | Watchlists, scan events, partial coverage and counts populated | Pass |
| GitHub rate-limit lookup | Dashboard showed API resource quota information | Pass |

## Not verified and not claimed

- Full overnight / long-running uptime under real traffic.
- Actual Telegram end-to-end delivery with user bot credentials; only mocked queue/delivery tests.
- Real outage then recovery across multiple retries and restarts, beyond decision simulation.
- Performance at scale, security audit, authenticated access, multi-worker deployment, or exhaustive search coverage.
- Correctness of every AI judgment or completeness of every alternative candidate.

## Acceptance decision

**Development-stage acceptance:** core user flows and automated regressions are verified, suitable for engineering handover and deployment planning. **Production acceptance:** outside current handover scope; the receiving team must perform security, operations and deployment acceptance.
