# Receiving Team: Deployment and Operations Handoff

**This document assigns next steps to the receiving deployment/operations team, not the submitting engineer.** The project is a working local proof of product behavior, not a production-secured service.

## Pre-deployment checklist

- [ ] Confirm the organizational owner and legal license for source distribution (no `LICENSE` file is bundled).
- [ ] Select hosting topology and whether native Ollama (Apple Silicon) or isolated container Ollama is used.
- [ ] Provision sufficient memory and storage for `qwen3.5:9b`, SQLite data and reports.
- [ ] Configure Ollama model installation and `OLLAMA_URL`; do not expose Ollama's unauthenticated API.
- [ ] Choose GitHub authentication method; supply token through secrets management as needed.
- [ ] Decide Telegram delivery scope and configure `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` securely if wanted.
- [ ] Add authentication, authorization, TLS, rate limits and logging/privacy policy before any public access.
- [ ] Operate only **one** Uvicorn worker for the current in-process scheduler, or redesign scheduler for multi-instance deployment.
- [ ] Implement consistent SQLite backups, restore drills, service restarts and monitoring/alerts.
- [ ] Test GitHub rate-limiting, unexpected outages, notification retries and multi-day uptime.
- [ ] Review platform dependencies, licenses, and security vulnerabilities.

## Suggested acceptance smoke test after deployment

1. `/api/health` reports app ok and model installed.
2. `POST /api/analyze` returns a report with correct purpose/scores semantics.
3. Reopen a report from `/api/history` and confirm persistence.
4. Create watchlist, perform manual scan, then verify automatic scan without a click.
5. Open Monitoring dashboard; check scan events and rate-limit lookup.
6. Simulate transient GitHub quota error; confirm retry scheduling and visible failure.
7. If Telegram configured, verify successful delivery and queue recovery.
8. Confirm no unauthenticated public routes are exposed without compensating controls.

## Operational warning

Monitoring stops when the host or process is stopped; 24/7 operation is **not** achieved simply by running the local application on a sleeping laptop. The receiving team owns that operating requirement.
