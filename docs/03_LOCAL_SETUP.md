# Local Setup and Reproduction Guide

## Prerequisites

- macOS Apple Silicon or another supported computer; Python 3.9+ (3.10+ recommended).
- Ollama application installed and running; model `qwen3.5:9b` present for AI reviews.
- Network access for GitHub public repository metadata and searches.
- Node.js is optional, needed only for the JS syntax check.

## Install and run

```bash
cd github-ai-scout
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
ollama list
OLLAMA_MODEL=qwen3.5:9b uvicorn main:app --host 127.0.0.1 --port 8000 --workers 1
```

Open `http://127.0.0.1:8000`. The server must keep running for scanning. Keep Ollama available for AI reviews; the GitHub metadata fallback remains usable if the model is offline.

## Optional configuration

Copy `.env.example` to `.env`. Defaults work for public GitHub data with no token. Environment variables:

| Name | Default | Description |
|---|---|---|
| `OLLAMA_URL` | `http://127.0.0.1:11434` | Local Ollama HTTP API |
| `OLLAMA_MODEL` | `qwen3.5:9b` | Installed local model |
| `GITHUB_TOKEN` | empty | Optional token for higher GitHub quotas; do not commit |
| `DATABASE_PATH` | `data/scout.db` | SQLite database |
| `TELEGRAM_BOT_TOKEN` | empty | Optional Telegram bot credential |
| `TELEGRAM_CHAT_ID` | empty | Optional destination |
| `ALERT_MIN_SCORE` | `55` | Minimum discovery match score for queued alerts |

## Regression test commands

```bash
source .venv/bin/activate
python -m pytest -q
python -m compileall -q main.py analyzer.py monitor.py storage.py github_client.py config.py
node --check static/app.js
curl -fsS http://127.0.0.1:8000/api/health
curl -fsS http://127.0.0.1:8000/api/monitor/status
curl -fsS http://127.0.0.1:11434/api/tags
```

For a local functional test, paste a public URL and a purpose into the dashboard, inspect the resulting quality and fit scores, create a temporary watchlist and run one scan, then view Monitoring and Reports.

## Reproducing the saved-state test

- Analyze `https://github.com/ollama/ollama` against a video-editor goal: expect an unsuitable recommendation, but do not demand a fixed numeric score.
- Analyze a genuine video editor against a video editing goal: expect a materially better suitability assessment, subject to model variation.
- Save then reopen a report; the scores and text should remain consistent with the saved JSON.
- Trigger a keyword scan and verify the scan event appears in Monitoring. New-discovery count may be zero.

## Development versus deployment

This is a local run guide only. Public exposure, securing the network perimeter, authentication, HA scheduling, secrets management, backups and service availability are **receiving-team deployment and operations tasks**.
