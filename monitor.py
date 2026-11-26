"""In-process GitHub monitoring, retry scheduling, and durable Telegram alerts.

Run one Uvicorn worker. Background jobs stop when the machine/process stops.
"""
import asyncio
import json
import logging
import time
from datetime import datetime, timedelta, timezone

import httpx
import storage
from analyzer import days_since
from config import TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID, ALERT_MIN_SCORE
from github_client import GitHubClient, GitHubRateLimit

logger = logging.getLogger(__name__)
_active = set()
_scheduled = set()
_search_lock = asyncio.Lock()
_delivery_lock = asyncio.Lock()
_next_search_at = 0.0

SEARCH_DELAY_SECONDS = 7
SCHEDULER_INTERVAL_SECONDS = 45
SEARCH_PAGE_SIZE = 50
MAX_PAGES_PER_KEYWORD = 3
MAX_LOOKBACK_DAYS = 30
BASE_RETRY_MINUTES = 15
MAX_RETRY_MINUTES = 360


def parse_timestamp(value):
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value.replace('Z', '+00:00'))
        return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)
    except (ValueError, TypeError, AttributeError):
        return None


def relevance_score(repo, keyword):
    """Fast keyword match; NOT a verification of project functionality."""
    title = (repo.get('name') or '').lower().replace('-', ' ').replace('_', ' ')
    desc = (repo.get('description') or '').lower()
    topics = ' '.join(repo.get('topics') or []).lower().replace('-', ' ')
    terms = [t.lower() for t in keyword.split() if len(t) > 1]
    if not terms:
        return 0, 'No searchable terms'
    title_hits = sum(term in title for term in terms)
    desc_hits = sum(term in desc for term in terms)
    topic_hits = sum(term in topics for term in terms)
    relevance = round(65 * max(title_hits/len(terms), .7*desc_hits/len(terms), .85*topic_hits/len(terms)))
    created = days_since(repo.get('created_at'))
    pushed = days_since(repo.get('pushed_at'))
    freshness = 15 if created <= 3 else 10 if created <= 14 else 4
    activity = 10 if pushed <= 7 else 5
    popularity = min(10, 2*(repo.get('stargazers_count') or 0))
    score = min(100, relevance + freshness + activity + popularity)
    return score, f'Matched "{keyword}"; new repo, {repo.get("stargazers_count", 0)} stars'


async def _search_page(client, query, page):
    """Share a small gap between searches to reduce secondary rate limits."""
    global _next_search_at
    async with _search_lock:
        wait = _next_search_at - time.monotonic()
        if wait > 0:
            await asyncio.sleep(wait)
        _next_search_at = time.monotonic() + SEARCH_DELAY_SECONDS
        return await client.search_with_meta(query, sort='created', per_page=SEARCH_PAGE_SIZE, page=page)


async def search_github(client, query):
    """Fetch up to three GitHub result pages, expose incompleteness."""
    items = []
    incomplete = False
    total = 0
    for page in range(1, MAX_PAGES_PER_KEYWORD + 1):
        result = await _search_page(client, query, page)
        batch = result['items']
        total = result.get('total_count', 0)
        incomplete |= result.get('incomplete_results', False)
        items.extend(batch)
        if len(batch) < SEARCH_PAGE_SIZE or len(items) >= min(total, 1000):
            break
    capped = incomplete or total > len(items)
    return items, capped


def search_window(watch):
    now = datetime.now(timezone.utc)
    last_success = parse_timestamp(watch.get('last_success_at'))
    desired = last_success - timedelta(hours=3) if last_success else now - timedelta(days=7)
    earliest = now - timedelta(days=MAX_LOOKBACK_DAYS)
    return max(desired, earliest).strftime('%Y-%m-%d'), desired < earliest


async def scan_watchlist(watch_id):
    if watch_id in _active:
        return {'status': 'already_running', 'new': 0}
    watch = storage.get_watchlist(watch_id)
    if not watch:
        raise ValueError('Watchlist not found')
    _active.add(watch_id)
    try:
        storage.mark_scan_started(watch_id)
        since, coverage_gap = search_window(watch)
        keywords = json.loads(watch['keywords'])
        matches = {}
        partial = coverage_gap
        async with GitHubClient() as github:
            for keyword in keywords[:8]:
                if not keyword.strip():
                    continue
                query = (f'{keyword} in:name,description,readme created:>={since} '
                         'fork:false archived:false')
                logger.info('Scanning watchlist %s: %s', watch_id, keyword)
                items, capped = await search_github(github, query)
                if capped:
                    logger.warning('Search results for %r were capped or incomplete.', keyword)
                partial |= capped
                for item in items:
                    score, reason = relevance_score(item, keyword)
                    if score < 35 or not item.get('full_name'):
                        continue
                    key = item['full_name'].lower()
                    if key not in matches or score > matches[key]['match_score']:
                        matches[key] = {**item, 'match_score': score, 'match_reason': reason}
        if not storage.get_watchlist(watch_id):
            return {'status': 'deleted', 'new': 0}
        new_items = storage.insert_discoveries(watch_id, list(matches.values()))
        storage.mark_scan_succeeded(watch_id, len(new_items), len(matches), partial)
        if TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID:
            storage.queue_alerts(watch_id, new_items, ALERT_MIN_SCORE, limit=5)
        logger.info('Watchlist %s completed: %s new repositories%s', watch_id,
                    len(new_items), ' (partial coverage)' if partial else '')
        return {'status':'ok', 'new':len(new_items), 'searched_from':since,
                'coverage_gap':coverage_gap, 'result_cap_hit':partial}
    except asyncio.CancelledError:
        raise
    except Exception as ex:
        retry = ex.retry_after if isinstance(ex, GitHubRateLimit) else None
        storage.mark_scan_failed(watch_id, str(ex), retry_after=retry)
        logger.exception('Watchlist %s scan failed', watch_id)
        raise
    finally:
        _active.discard(watch_id)


def retry_delay_minutes(failure_count):
    failures = max(1, int(failure_count or 1))
    return min(MAX_RETRY_MINUTES, BASE_RETRY_MINUTES * 2 ** min(failures-1, 5))


def next_scan_at(watch):
    """Return UTC next due time; None means disabled or never attempted."""
    if not watch.get('enabled'):
        return None
    last_attempt = parse_timestamp(watch.get('last_attempt_at'))
    failures = int(watch.get('failure_count') or 0)
    if failures:
        backoff = (last_attempt + timedelta(minutes=retry_delay_minutes(failures))) if last_attempt else None
        ratelimit = parse_timestamp(watch.get('next_retry_at'))
        return max([v for v in (backoff, ratelimit) if v], default=None)
    last_success = parse_timestamp(watch.get('last_success_at'))
    if not last_success and not watch.get('last_error'):
        last_success = parse_timestamp(watch.get('last_checked_at'))
    return (last_success + timedelta(minutes=max(15, int(watch['interval_minutes'])))) if last_success else None


def is_scan_due(watch, now):
    if not watch.get('enabled') or watch['id'] in _active or watch['id'] in _scheduled:
        return False
    due = next_scan_at(watch)
    return due is None or now >= due


async def notify_telegram(item, watch_id):
    """Returns (success, reason, retry_after) for durable queue handling."""
    message = (f'🔎 GitHub AI Scout · Watchlist #{watch_id}\n'
               f'{item["repo_full_name"]}\nMatch: {item["match_score"]}/100\n{item["repo_url"]}')
    try:
        async with httpx.AsyncClient(timeout=12) as client:
            response = await client.post(
                f'https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage',
                json={'chat_id': TELEGRAM_CHAT_ID, 'text': message})
            if response.status_code == 429:
                try:
                    retry = response.json().get('parameters', {}).get('retry_after', 60)
                except ValueError:
                    retry = 60
                return False, 'Telegram rate limited', int(retry)
            response.raise_for_status()
            if response.json().get('ok') is not True:
                return False, 'Telegram API reported failure', None
            return True, None, None
    except (httpx.HTTPError, ValueError) as ex:
        return False, f'Telegram delivery error: {type(ex).__name__}', None


async def deliver_pending_alerts():
    if not (TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID) or _delivery_lock.locked():
        return
    async with _delivery_lock:
        for item in storage.claim_due_alerts(limit=5):
            try:
                ok, reason, retry = await notify_telegram(item, item['watchlist_id'])
                if ok:
                    storage.mark_alert_sent(item['id'])
                else:
                    storage.mark_alert_failed(item['id'], reason, retry_after=retry)
            except asyncio.CancelledError:
                storage.mark_alert_failed(item['id'], 'Shutdown during delivery', 60)
                raise
            except Exception:
                logger.exception('Unexpected Telegram delivery error')
                storage.mark_alert_failed(item['id'], 'Unexpected delivery error')


async def _safe_scan(watch_id):
    try:
        await scan_watchlist(watch_id)
    except asyncio.CancelledError:
        raise
    except Exception:
        pass  # scan_watchlist already recorded and logged the failure
    finally:
        _scheduled.discard(watch_id)


async def scheduler(stop):
    logger.info('GitHub AI Scout scheduler started.')
    tasks = set()
    try:
        while not stop.is_set():
            try:
                now = datetime.now(timezone.utc)
                for watch in storage.all_watchlists():
                    if stop.is_set():
                        break
                    if not is_scan_due(watch, now):
                        continue
                    wid = watch['id']
                    _scheduled.add(wid)
                    task = asyncio.create_task(_safe_scan(wid))
                    tasks.add(task)
                    task.add_done_callback(tasks.discard)
                task = asyncio.create_task(deliver_pending_alerts())
                tasks.add(task)
                task.add_done_callback(tasks.discard)
            except Exception:
                logger.exception('Scheduler cycle error')
            try:
                await asyncio.wait_for(stop.wait(), timeout=SCHEDULER_INTERVAL_SECONDS)
            except asyncio.TimeoutError:
                pass
    finally:
        for task in list(tasks):
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        logger.info('GitHub AI Scout scheduler stopped.')
