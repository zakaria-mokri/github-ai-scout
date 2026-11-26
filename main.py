
import asyncio
import json
import logging

from contextlib import asynccontextmanager
from pathlib import Path

import httpx

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

import storage

from analyzer import (
    calculate_signals,
    fallback_review,
    ollama_review,
    alternative_query,
    rank_alternatives
)

from github_client import (
    GitHubClient,
    GitHubError,
    parse_repo_url
)

from monitor import scan_watchlist, scheduler, next_scan_at, _active, _scheduled

from config import (
    OLLAMA_URL,
    OLLAMA_MODEL,
    GITHUB_TOKEN,
    TELEGRAM_BOT_TOKEN,
    TELEGRAM_CHAT_ID
)


# ============================================================
# GITHUB AI SCOUT v1.1
# Quality Scoring + Purpose Compatibility + Smart Alternatives
# ============================================================

logging.basicConfig(level=logging.INFO)

logger = logging.getLogger("github-ai-scout")

ROOT = Path(__file__).resolve().parent


# ============================================================
# 1. APPLICATION LIFECYCLE
# ============================================================

@asynccontextmanager
async def lifespan(app: FastAPI):

    storage.initialize()

    stop = asyncio.Event()

    task = asyncio.create_task(scheduler(stop))

    logger.info("GitHub AI Scout started.")

    try:
        yield
    finally:
        stop.set()
        await task
        logger.info("GitHub AI Scout stopped.")


app = FastAPI(
    title="GitHub AI Scout",
    description=(
        "Free, self-hosted repository intelligence "
        "powered by GitHub and Ollama."
    ),
    version="1.1.0",
    lifespan=lifespan
)

app.mount(
    "/static",
    StaticFiles(directory=ROOT / "static"),
    name="static"
)


# ============================================================
# 2. REQUEST MODELS
# ============================================================

class AnalysisInput(BaseModel):

    url: str = Field(
        min_length=20,
        max_length=400
    )

    purpose: str = Field(
        default="",
        max_length=500
    )


class WatchInput(BaseModel):

    keywords: list[str] = Field(
        min_length=1,
        max_length=8
    )

    interval_minutes: int = Field(
        default=60,
        ge=15,
        le=10080
    )


# ============================================================
# 3. WEB DASHBOARD
# ============================================================

@app.get("/")
async def index():

    return FileResponse(
        ROOT / "static" / "index.html"
    )


# ============================================================
# 4. SYSTEM HEALTH CHECK
# ============================================================

@app.get("/api/health")
async def health():

    available = False
    models = []

    try:
        async with httpx.AsyncClient(timeout=3) as client:

            response = await client.get(
                f"{OLLAMA_URL}/api/tags"
            )

            response.raise_for_status()

            models = [
                model.get("name")
                for model in response.json().get(
                    "models", []
                )
            ]

            available = True

    except (httpx.HTTPError, ValueError):
        logger.warning(
            "Unable to contact local Ollama API."
        )

    return {
        "app": "ok",
        "version": "1.1.0",
        "ollama_reachable": available,
        "model": OLLAMA_MODEL,
        "model_installed": OLLAMA_MODEL in models,
        "github_token_set": bool(GITHUB_TOKEN),
        "telegram_ready": bool(
            TELEGRAM_BOT_TOKEN
            and TELEGRAM_CHAT_ID
        )
    }


# ============================================================
# 5. AI REPOSITORY ANALYSIS
# ============================================================

@app.post("/api/analyze")
async def analyze(data: AnalysisInput):

    # --------------------------------------------
    # STEP A: Validate repository URL
    # --------------------------------------------

    try:
        owner, name = parse_repo_url(data.url)

    except ValueError as error:
        raise HTTPException(
            status_code=422,
            detail=str(error)
        )

    purpose = data.purpose.strip()

    try:

        # ----------------------------------------
        # STEP B: Fetch repository information
        # ----------------------------------------

        async with GitHubClient() as client:

            snapshot = await client.repo_snapshot(
                owner,
                name
            )

            repo = snapshot["repo"]

            logger.info(
                "Analyzing repository: %s",
                repo["full_name"]
            )

            # ------------------------------------
            # STEP C: Repository quality score
            # ------------------------------------

            signals = calculate_signals(snapshot)

            quality_score = signals["score"]

            logger.info(
                "Repository quality score: %s",
                quality_score
            )

            # ------------------------------------
            # STEP D: AI purpose evaluation
            # ------------------------------------

            ai_used = False
            ai_error = None

            try:

                review = await ollama_review(
                    snapshot,
                    signals,
                    purpose
                )

                ai_used = True

                logger.info(
                    "Ollama analysis completed."
                )

            except (
                httpx.HTTPError,
                ValueError,
                KeyError,
                TypeError
            ) as error:

                logger.warning(
                    "Ollama analysis failed: %s",
                    error
                )

                ai_error = (
                    "Local AI unavailable: "
                    + str(error)[:180]
                    + ". Showing evidence-based "
                    "baseline checks instead."
                )

                review = fallback_review(
                    repo,
                    signals
                )

            # ------------------------------------
            # STEP E: Purpose compatibility score
            # ------------------------------------

            purpose_fit_score = review.get(
                "purpose_fit_score"
            )

            if not purpose:
                purpose_fit_score = None

            logger.info(
                "Purpose compatibility score: %s",
                purpose_fit_score
            )

            # ------------------------------------
            # STEP F: Smart alternative discovery
            # ------------------------------------

            recommendations = []

            alternative_error = None

            try:

                search_query = alternative_query(
                    repo,
                    purpose=purpose,
                    fit_score=purpose_fit_score
                )

                logger.info(
                    "Alternative search query: %s",
                    search_query
                )

                search_query += (
                    " archived:false fork:false"
                )

                found = await client.search(
                    search_query,
                    sort="stars",
                    per_page=25
                )

                recommendations = rank_alternatives(
                    found,
                    repo,
                    purpose=purpose
                )

                logger.info(
                    "Found %s alternative candidates.",
                    len(recommendations)
                )

            except (
                GitHubError,
                httpx.HTTPError
            ) as error:

                alternative_error = str(error)

                logger.warning(
                    "Alternative discovery failed: %s",
                    error
                )

        # ----------------------------------------
        # STEP G: Build complete report
        # ----------------------------------------

        report = {

            "repo": {
                "full_name": repo["full_name"],
                "url": repo["html_url"],
                "description": repo.get(
                    "description"
                ),
                "stars": repo.get(
                    "stargazers_count"
                ),
                "forks": repo.get(
                    "forks_count"
                ),
                "language": repo.get(
                    "language"
                ),
                "topics": repo.get(
                    "topics", []
                ),
                "created_at": repo.get(
                    "created_at"
                ),
                "pushed_at": repo.get(
                    "pushed_at"
                )
            },

            # Original field preserved for
            # backward compatibility.
            "score": quality_score,

            # New separate scores.
            "quality_score": quality_score,

            "purpose_fit_score": purpose_fit_score,

            "purpose": purpose,

            # Repository evidence.
            "signals": signals,

            # AI evaluation.
            "review": review,

            # Purpose-aware alternative candidates.
            "alternatives": recommendations,

            "alternatives_error": alternative_error,

            # Ollama status.
            "ai_used": ai_used,

            "ai_error": ai_error,

            "disclaimer": (
                "Repository quality is calculated from "
                "heuristic metadata indicators. "
                "Purpose compatibility is an AI estimate "
                "based on available repository evidence. "
                "Alternative matches are search candidates, "
                "not verified functional equivalents. "
                "This is not a security audit. "
                "Inspect and test repositories before "
                "using them in production."
            )
        }

        # ----------------------------------------
        # STEP H: Save analysis to database
        # ----------------------------------------

        storage.save_analysis(
            repo["full_name"],
            purpose,
            report
        )

        logger.info(
            "Analysis saved successfully: %s",
            repo["full_name"]
        )

        return report

    except GitHubError as error:

        raise HTTPException(
            status_code=502,
            detail=str(error)
        )

    except httpx.HTTPError as error:

        raise HTTPException(
            status_code=502,
            detail=(
                "Network error contacting GitHub: "
                + str(error)[:100]
            )
        )


# ============================================================
# 6. SAVED ANALYSIS REPORTS
# ============================================================

@app.get("/api/history")
async def history():

    return storage.history()


@app.get("/api/monitor/status")
async def monitoring_status():
    """Local persisted scan health; does not call GitHub or Ollama."""
    watches = storage.all_watchlists()
    return {
        "summary": storage.monitor_summary(),
        "watchlists": [
            {
                "id": w["id"],
                "keywords": json.loads(w["keywords"]),
                "interval_minutes": w["interval_minutes"],
                "enabled": bool(w["enabled"]),
                "running": w["id"] in _active or w["id"] in _scheduled,
                "last_attempt_at": w.get("last_attempt_at"),
                "last_success_at": w.get("last_success_at"),
                "last_error": w.get("last_error"),
                "failure_count": w.get("failure_count", 0),
                "last_scan_new": w.get("last_scan_new", 0),
                "last_scan_candidates": w.get("last_scan_candidates", 0),
                "last_scan_partial": bool(w.get("last_scan_partial", 0)),
                "next_due_at": next_scan_at(w).isoformat() if next_scan_at(w) else None,
            }
            for w in watches
        ],
    }


@app.get("/api/github/rate-limit")
async def github_rate_limit():
    """Optional live request, made only when the user requests a quota check."""
    try:
        async with GitHubClient() as github:
            resources = await github.rate_limit()
        return {"core": resources.get("core"), "search": resources.get("search"),
                "code_search": resources.get("code_search"), "authenticated": bool(GITHUB_TOKEN)}
    except (httpx.HTTPError, GitHubError) as error:
        raise HTTPException(502, f"Could not check GitHub rate limit: {str(error)[:140]}")


# ============================================================
# 7. WATCHLIST MANAGEMENT
# ============================================================

@app.get("/api/watchlists")
async def get_watchlists():

    return [
        {
            **watchlist,
            "keywords": json.loads(
                watchlist["keywords"]
            )
        }
        for watchlist in storage.all_watchlists()
    ]


@app.post(
    "/api/watchlists",
    status_code=201
)
async def create_watchlist(data: WatchInput):

    keywords = list(
        dict.fromkeys(
            keyword.strip()
            for keyword in data.keywords
            if keyword.strip()
        )
    )

    if (
        not keywords
        or any(
            len(keyword) > 60
            for keyword in keywords
        )
    ):

        raise HTTPException(
            status_code=422,
            detail=(
                "Each keyword must be between "
                "1 and 60 characters."
            )
        )

    if len(storage.all_watchlists()) >= 20:

        raise HTTPException(
            status_code=422,
            detail=(
                "Maximum 20 watchlists for "
                "this lightweight deployment."
            )
        )

    watch_id = storage.add_watchlist(
        keywords,
        data.interval_minutes
    )

    return {
        "id": watch_id,
        "keywords": keywords,
        "interval_minutes": data.interval_minutes
    }


@app.delete("/api/watchlists/{watch_id}")
async def delete_watchlist(watch_id: int):

    if not storage.delete_watchlist(watch_id):

        raise HTTPException(
            status_code=404,
            detail="Watchlist not found"
        )

    return {"ok": True}


# ============================================================
# 8. MANUAL WATCHLIST SCANNING
# ============================================================

@app.post("/api/watchlists/{watch_id}/scan")
async def scan(watch_id: int):

    if not storage.get_watchlist(watch_id):

        raise HTTPException(
            status_code=404,
            detail="Watchlist not found"
        )

    try:

        return await scan_watchlist(watch_id)

    except (
        GitHubError,
        httpx.HTTPError
    ) as error:

        raise HTTPException(
            status_code=502,
            detail=str(error)
        )


# ============================================================
# 9. GITHUB DISCOVERIES
# ============================================================

@app.get("/api/discoveries")
async def get_discoveries():

    result = storage.discoveries()

    for discovery in result:

        discovery["keywords"] = (
            json.loads(discovery["keywords"])
            if discovery["keywords"]
            else []
        )

    return result
