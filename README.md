# GitHub AI Scout

**Local-first AI-powered GitHub repository discovery, analysis, and monitoring.**

GitHub AI Scout helps developers and decision-makers discover open-source projects, understand how they work, evaluate their suitability for specific use cases, and monitor new repositories matching their interests.

The application combines public GitHub repository information with local AI analysis powered by Ollama. No paid AI API subscription is required.

**Version:** 1.1  
**Status:** Functional prototype / internal evaluation  
**Architecture:** Self-hosted web application

---

## Key Features

### Repository Analysis
Analyze a GitHub repository based on a specific user requirement.

- Repository quality assessment
- Purpose compatibility scoring
- AI-generated summary and evaluation
- Strengths, limitations, and potential risks
- Alternative repository recommendations

### Explain It Better
A dedicated plain-English explanation designed for readers without a technical background.

Every new analysis can include:

- What the repository actually does
- A simple, everyday analogy
- Practical benefits
- Important risks and limitations
- A one-sentence recommendation

### Smart Watchlists
Create keyword-based watchlists to discover relevant GitHub repositories and monitor new matches.

### Discovery and Monitoring
Explore discovered repositories, review scan activity, and monitor watchlist execution.

### Saved Analysis Reports
Store completed repository analyses locally and reopen them later.

---

## Technology Stack

| Component | Technology |
|---|---|
| Backend | Python, FastAPI |
| Frontend | HTML, CSS, JavaScript |
| AI engine | Ollama |
| AI model | Qwen 3.5 9B |
| Database | SQLite |
| Repository data | GitHub public API |
| Server | Uvicorn |
| Testing | pytest |

## Getting Started

### Prerequisites

- Python and pip
- Ollama installed and running
- Git
- Internet connection for fetching GitHub repository information

### 1. Install the AI model

`ollama pull qwen3.5:9b`

Ensure Ollama is running locally.

### 2. Create a Python environment

`python3 -m venv .venv`

Activate it:

**macOS / Linux:** `source .venv/bin/activate`

### 3. Install dependencies

`python -m pip install -r requirements.txt`

Review `.env.example` for supported configuration options.

### 4. Start the application

`OLLAMA_MODEL=qwen3.5:9b python -m uvicorn main:app --host 127.0.0.1 --port 8000 --workers 1`

Open your browser at:

**http://127.0.0.1:8000**

---

## Example Use Case

A user wants to find a free, open-source video editor for creating YouTube content.

They submit:

**Repository:** `https://github.com/mltframework/shotcut`

**Purpose:** "I need a free video editor for making YouTube videos, adding transitions, cutting clips, and exporting MP4 files."

GitHub AI Scout evaluates the repository's suitability and generates a report, including a simplified explanation of how the software works, its benefits, and possible limitations.

---

## Testing

Install development dependencies:

`python -m pip install -r requirements-dev.txt`

Run the automated test suite:

`python -m pytest -q`

The v1.1 upgrade was previously validated with 21 passing automated tests. Run the tests again in your own environment to verify the current version.

---

## Project Structure

- `main.py` — Web application and API routes
- `analyzer.py` — AI-based repository evaluation
- `github_client.py` — GitHub repository data retrieval
- `monitor.py` — Watchlist scheduling and discovery
- `storage.py` — Local database operations
- `config.py` — Application configuration
- `static/` — Web interface
- `tests/` — Automated tests
- `docs/` — Engineering and handover documentation

## Security and Limitations

GitHub AI Scout is designed primarily for local, self-hosted evaluation.

- AI-generated scores and recommendations are estimates, not formal security audits.
- Repository information may be incomplete or outdated.
- GitHub API rate limits can affect discovery coverage.
- The application does not guarantee that third-party software is safe or appropriate for production use.
- Additional security review, authentication, deployment hardening, and operational validation are required before public production deployment.

## Development Status

Version 1.1 includes the plain-English **Explain It Better** feature, alongside repository evaluation, watchlists, discovery, monitoring, and saved reports.

Deployment and production operations are outside the current development handover scope.

## License

No redistribution license is specified in this repository. Reuse and publication permissions should be confirmed with the project owner.

---

*GitHub AI Scout is an independent project and is not affiliated with GitHub or Ollama.*