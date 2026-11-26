"""Small async GitHub REST client. Only fixed api.github.com URLs are fetched."""
import base64
import re
from urllib.parse import quote, urlparse
import httpx
from config import GITHUB_TOKEN

BASE = "https://api.github.com"
VALID_PART = re.compile(r"^[A-Za-z0-9_.-]{1,100}$")

class GitHubError(Exception):
    pass

class GitHubRateLimit(GitHubError):
    def __init__(self, message, retry_after=900):
        super().__init__(message)
        self.retry_after = max(60, min(int(retry_after), 3600))


def parse_repo_url(text):
    parsed = urlparse(text.strip())
    if parsed.scheme != "https" or parsed.netloc.lower() != "github.com" or parsed.username or parsed.password:
        raise ValueError("Enter a public https://github.com/owner/repo URL.")
    parts = [p for p in parsed.path.strip("/").split("/") if p]
    if len(parts) != 2 or not all(VALID_PART.fullmatch(p) for p in parts):
        raise ValueError("Use a repository URL such as https://github.com/owner/repo.")
    return parts[0], parts[1].removesuffix(".git")


class GitHubClient:
    def __init__(self):
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "GitHub-AI-Scout/1.0",
        }
        if GITHUB_TOKEN:
            headers["Authorization"] = f"Bearer {GITHUB_TOKEN}"
        self.client = httpx.AsyncClient(headers=headers, timeout=httpx.Timeout(25), follow_redirects=False)
        self.last_rate = {}

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        await self.client.aclose()

    async def _request(self, path, params=None, optional=False):
        response = await self.client.get(f"{BASE}{path}", params=params)
        headers = response.headers
        self.last_rate = {
            "limit": _number(headers.get("x-ratelimit-limit")),
            "remaining": _number(headers.get("x-ratelimit-remaining")),
            "reset": _number(headers.get("x-ratelimit-reset")),
            "resource": headers.get("x-ratelimit-resource"),
        }
        if response.status_code == 404 and optional:
            return None
        if response.status_code == 404:
            raise GitHubError("Repository not found or is private.")
        if response.status_code in (403, 429):
            import time
            retry = _number(headers.get("retry-after"))
            reset = _number(headers.get("x-ratelimit-reset"))
            wait = retry if retry is not None else max(60, reset - time.time()) if reset else 900
            raise GitHubRateLimit("GitHub API throttled the request. Try again later or configure a free token.", wait)
        if response.status_code >= 400:
            raise GitHubError(f"GitHub API returned HTTP {response.status_code}.")
        try:
            return response.json()
        except ValueError as ex:
            raise GitHubError("GitHub returned invalid JSON.") from ex

    async def get(self, path, params=None, optional=False):
        return await self._request(path, params, optional)

    async def repo_snapshot(self, owner, repo):
        root = "/repos/" + quote(owner, safe="") + "/" + quote(repo, safe="")
        info = await self.get(root)
        readme_result = await self.get(root + "/readme", optional=True)
        readme = ""
        if readme_result:
            try:
                readme = base64.b64decode(readme_result.get("content", "")).decode("utf-8", errors="replace")[:11000]
            except (ValueError, TypeError):
                pass
        tree_result = await self.get(
            root + "/git/trees/" + quote(info["default_branch"], safe=""),
            params={"recursive": 1}, optional=True)
        paths = [x["path"] for x in (tree_result or {}).get("tree", []) if x.get("type") == "blob"][:3500]
        release = await self.get(root + "/releases/latest", optional=True)
        return {
            "repo": info, "readme": readme, "paths": paths,
            "tree_truncated": bool((tree_result or {}).get("truncated")),
            "latest_release": {"name": release.get("name"), "published_at": release.get("published_at")} if release else None,
        }

    async def search_with_meta(self, query, sort="best-match", per_page=50, page=1):
        params = {
            "q": query, "per_page": max(1, min(int(per_page), 100)),
            "page": max(1, min(int(page), 10)),
        }
        if sort != "best-match":
            params.update({"sort": sort, "order": "desc"})
        result = await self.get("/search/repositories", params=params)
        return {
            "items": result.get("items", []),
            "total_count": result.get("total_count", 0),
            "incomplete_results": bool(result.get("incomplete_results")),
            "rate": dict(self.last_rate),
        }

    async def search(self, query, sort="best-match", per_page=30):
        return (await self.search_with_meta(query, sort=sort, per_page=per_page))["items"]

    async def rate_limit(self):
        result = await self.get("/rate_limit")
        return result.get("resources", {})


def _number(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None
