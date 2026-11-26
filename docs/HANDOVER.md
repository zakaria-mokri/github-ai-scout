# GitHub AI Scout v1.0 — Submission Guide

**Handover status:** local development and core functional validation complete; deployment is owned by the receiving team. This package is a source-code and engineering-documentation handover, **not** a claim of production readiness or a completed deployment.

## What to review

1. **`docs/ENGINEERING_HANDOVER.pdf`** — illustrated executive/engineering handover briefing.
2. **`docs/01_ARCHITECTURE.md`** — implementation architecture and end-to-end request/data flows.
3. **`docs/02_API_AND_DATA.md`** — route contracts, persistence, error/fallback behavior.
4. **`docs/03_LOCAL_SETUP.md`** — reproducible local setup, configuration and tests.
5. **`docs/04_TEST_AND_ACCEPTANCE.md`** — evidence and limits of verification.
6. **`docs/05_LIMITATIONS_AND_SECURITY.md`** — constraints, open engineering risks, and licensing.
7. **`docs/06_DEPLOYMENT_HANDOFF.md`** — actions assigned to the receiving deployment/operations team.
8. **`README.md`** — original project overview; `CHANGELOG.md` — v1.0 feature changes.

## Package contents

- FastAPI backend (`main.py`) and GitHub REST client (`github_client.py`).
- Metadata and AI evaluator (`analyzer.py`).
- Background scheduler/Telegram queue (`monitor.py`) and SQLite data layer (`storage.py`).
- HTML/CSS/vanilla JavaScript dashboard (`static/`).
- Mocked regression tests (`tests/`), requirements, Docker artifacts and `.env.example`.

## Test evidence

- User's Mac: 17/17 Python automated tests passed (0.37 s); Python and JS syntax checks passed; `/api/health`, `/api/watchlists`, `/api/discoveries`, `/api/history` responded successfully; `qwen3.5:9b` visible via Ollama API.
- User's manual checks: AI analysis, fit scoring (including good/bad fit), alternative search, persistence and reopen, manual and scheduled scans, Monitoring screen, GitHub rate-limit lookup.
- Package recheck in isolated environment: 17/17 tests and JS syntax checks passed. See `docs/04_TEST_AND_ACCEPTANCE.md`.

## Handover cautions

- The packaged code **does not** include API secrets, local model weights, Python virtual environments, or user databases.
- Repository analysis is not a source-code security audit. Fit scores are LLM estimates and alternatives are candidates to verify.
- **No `LICENSE` file is present** in the uploaded source. Ownership and redistribution terms must be approved by the responsible organization before public publication.
- Local web server has no authentication; deployment team owns secure deployment and ongoing operations.
