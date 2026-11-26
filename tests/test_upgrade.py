"""v1 upgrade tests. All GitHub/Ollama calls are mocked; no paid services."""
import asyncio
import json
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

import analyzer
import main
import monitor
import storage
from github_client import GitHubRateLimit


def sample():
    now = datetime.now(timezone.utc).isoformat()
    return {
        'repo': {'name': 'editor', 'full_name': 'someone/editor', 'description': 'video editing',
                 'created_at': now, 'pushed_at': now, 'stargazers_count': 400,
                 'forks_count': 90, 'license': {'spdx_id': 'MIT'}, 'has_issues': True,
                 'topics': ['video-editor'], 'html_url': 'https://github.com/someone/editor',
                 'language': 'Python', 'default_branch': 'main'},
        'paths': ['tests/test_editor.py', '.github/workflows/ci.yml', 'package-lock.json', 'CONTRIBUTING.md'],
        'readme': 'Installation usage example. ' * 50, 'tree_truncated': False,
        'latest_release': {'name': 'v1'}
    }


def test_quality_never_claims_100_from_metadata():
    signals = analyzer.calculate_signals(sample())
    assert 0 < signals['score'] <= 95
    assert signals['breakdown']['evidence_adjustment'] == -5
    shot = sample()
    shot['repo']['archived'] = True
    assert analyzer.calculate_signals(shot)['score'] < signals['score']


def test_purpose_and_json_score_validation():
    assert 'video editor' in analyzer.alternative_query(sample()['repo'], 'I need video editing with MP4 export')
    fallback = analyzer.fallback_review(sample()['repo'], analyzer.calculate_signals(sample()))
    good = analyzer.clean_review({'purpose_fit_score': 85, 'verdict': 'Recommended'}, fallback, True)
    assert good['purpose_fit_score'] == 85
    bad = analyzer.clean_review({'purpose_fit_score': 0, 'verdict': 'Recommended'}, fallback, True)
    assert bad['verdict'] == 'Avoid'
    assert analyzer.clean_review({'purpose_fit_score': True}, fallback, True)['purpose_fit_score'] is None


def test_schema_migration_scan_events_and_alert_queue(tmp_path, monkeypatch):
    import sqlite3
    db = tmp_path / 'legacy.db'
    con = sqlite3.connect(db)
    con.executescript('''
        CREATE TABLE watchlists(id INTEGER PRIMARY KEY,keywords TEXT NOT NULL,
        interval_minutes INTEGER NOT NULL,enabled INTEGER NOT NULL,created_at TEXT NOT NULL,
        last_checked_at TEXT,last_error TEXT);
        CREATE TABLE discoveries(id INTEGER PRIMARY KEY,watchlist_id INTEGER,
        repo_full_name TEXT,repo_url TEXT,description TEXT,language TEXT,
        stars INTEGER,repo_created_at TEXT,discovered_at TEXT,match_score INTEGER,
        match_reason TEXT,UNIQUE(watchlist_id,repo_full_name));
        CREATE TABLE analyses(id INTEGER PRIMARY KEY,repo_full_name TEXT,purpose TEXT,
        report_json TEXT,created_at TEXT);
    ''')
    con.execute('INSERT INTO watchlists VALUES(?,?,?,?,?,?,?)',
                (1,'["video editing"]',60,1,datetime.now(timezone.utc).isoformat(),None,None))
    con.commit();con.close()
    monkeypatch.setattr(storage, 'DB_PATH', db)
    storage.initialize()
    storage.initialize() # migrations are idempotent
    assert storage.get_watchlist(1)['failure_count'] == 0
    storage.mark_scan_started(1)
    storage.mark_scan_failed(1, 'mock rate limit', retry_after=180)
    watch = storage.get_watchlist(1)
    assert watch['failure_count'] == 1 and watch['last_success_at'] is None
    assert watch['next_retry_at'] is not None
    assert not monitor.is_scan_due(watch, datetime.now(timezone.utc))
    storage.mark_scan_succeeded(1, 2, 10, partial=True)
    watch = storage.get_watchlist(1)
    assert watch['failure_count'] == 0 and watch['last_scan_partial'] == 1
    assert watch['last_success_at'] is not None
    assert len(storage.monitor_summary()['events']) == 2
    sample_item = {'full_name': 'user/video-editor', 'html_url': 'https://github.com/user/video-editor',
                   'match_score': 85}
    assert storage.queue_alerts(1, [sample_item], 55) == 1
    assert storage.queue_alerts(1, [sample_item], 55) == 0
    claimed = storage.claim_due_alerts()
    assert len(claimed) == 1
    storage.mark_alert_failed(claimed[0]['id'], 'mock failure')
    assert storage.claim_due_alerts() == []  # deferred
    storage.initialize()  # does not erase pending queue
    assert storage.monitor_summary()['stats']['pending_alerts'] == 1


def test_due_logic_retry_and_initial():
    now = datetime.now(timezone.utc)
    watch = {'id': 999999, 'enabled': 1, 'failure_count': 2,
             'last_attempt_at': (now - timedelta(minutes=20)).isoformat(),
             'last_success_at': None, 'last_error': 'failed', 'interval_minutes': 60,
             'next_retry_at': None}
    assert not monitor.is_scan_due(watch, now)
    watch['last_attempt_at'] = (now - timedelta(minutes=31)).isoformat()
    assert monitor.is_scan_due(watch, now)
    watch['next_retry_at'] = (now + timedelta(minutes=10)).isoformat()
    assert not monitor.is_scan_due(watch, now)


def test_manual_scan_and_persistence_without_real_github(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, 'DB_PATH', tmp_path/'scout.db')
    storage.initialize()
    watch_id = storage.add_watchlist(['video editing'], 60)

    class FakeGitHub:
        async def __aenter__(self): return self
        async def __aexit__(self, *_): return None
        async def search_with_meta(self, query, sort='created', per_page=50, page=1):
            item = {'name': 'video-editing-app', 'full_name': 'someone/video-editing-app',
                    'description': 'video editing app', 'topics': [],
                    'created_at': datetime.now(timezone.utc).isoformat(),
                    'pushed_at': datetime.now(timezone.utc).isoformat(),
                    'stargazers_count': 0,
                    'html_url': 'https://github.com/someone/video-editing-app'}
            return {'items': [item], 'total_count': 1, 'incomplete_results': False}

    monkeypatch.setattr(monitor, 'GitHubClient', FakeGitHub)
    monkeypatch.setattr(monitor, 'SEARCH_DELAY_SECONDS', 0)
    async def run_scan():
        x = await monitor.scan_watchlist(watch_id)
        y = await monitor.scan_watchlist(watch_id)
        return x, y
    first, second = asyncio.run(run_scan())
    assert first['new'] == 1
    assert second['new'] == 0
    assert len(storage.discoveries()) == 1
    assert storage.get_watchlist(watch_id)['last_success_at']


def test_api_monitor_and_good_fit_analysis(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, 'DB_PATH', tmp_path/'scout.db')
    class FakeGitHub:
        async def __aenter__(self): return self
        async def __aexit__(self, *_): return None
        async def repo_snapshot(self, owner, name): return sample()
        async def search(self, query, **kwargs):
            return [{'full_name': 'someone/other-editor', 'html_url': 'https://github.com/someone/other-editor',
                     'name': 'other-editor', 'description': 'video editor', 'stargazers_count': 10,
                     'forks_count': 2, 'topics': [], 'language': 'Python'}]
    async def fake_ai(snapshot, signals, purpose):
        return {'summary': 'Source-based summary', 'verdict': 'Recommended',
                'pros': ['README'], 'cons': ['Unverified runtime'], 'risks': ['Not audited'],
                'fit_for_purpose': 'Video editor', 'purpose_fit_score': 90,
                'recommendation': 'Trial in sandbox'}
    monkeypatch.setattr(main, 'GitHubClient', FakeGitHub)
    monkeypatch.setattr(main, 'ollama_review', fake_ai)
    with TestClient(main.app) as client:
        result = client.post('/api/analyze', json={
            'url': 'https://github.com/someone/editor', 'purpose': 'video editing'} )
        assert result.status_code == 200, result.text
        assert result.json()['purpose_fit_score'] == 90
        assert result.json()['quality_score'] <= 95
        assert len(result.json()['alternatives']) == 1
        saved = client.get('/api/history').json()
        assert saved[0]['report']['purpose_fit_score'] == 90
        monitor_response = client.get('/api/monitor/status')
        assert monitor_response.status_code == 200
        assert monitor_response.json()['summary']['stats']['watchlists'] == 0


def test_github_api_page_size_and_rate_limit():
    import httpx
    from github_client import GitHubClient
    async def execute():
        calls = []
        def handler(request):
            calls.append(request)
            if request.url.path.endswith('/rate_limit_test'):
                return httpx.Response(429, headers={'retry-after':'120'})
            return httpx.Response(200, json={'items':[{'full_name':'sample/repo'}],
                                              'total_count':1, 'incomplete_results':False},
                                  headers={'x-ratelimit-remaining':'8'})
        async with GitHubClient() as client:
            await client.client.aclose()
            client.client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
            result = await client.search_with_meta('video editor', per_page=100, page=2)
            assert result['items'][0]['full_name'] == 'sample/repo'
            assert 'per_page=100' in str(calls[0].url)
            assert 'page=2' in str(calls[0].url)
            assert result['rate']['remaining'] == 8
            with pytest.raises(GitHubRateLimit) as ex:
                await client.get('/rate_limit_test')
            assert ex.value.retry_after == 120
    asyncio.run(execute())


def test_telegram_delivery_queue_without_network(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, 'DB_PATH', tmp_path/'db.sqlite')
    storage.initialize()
    watch_id = storage.add_watchlist(['subtitles'], 60)
    storage.queue_alerts(watch_id, [{'full_name':'abc/editor',
        'html_url':'https://github.com/abc/editor','match_score':75}])
    monkeypatch.setattr(monitor,'TELEGRAM_BOT_TOKEN', 'fake')
    monkeypatch.setattr(monitor,'TELEGRAM_CHAT_ID', '123')
    async def fake_notify(item, wid):
        assert item['repo_full_name'] == 'abc/editor'
        return True, None, None
    monkeypatch.setattr(monitor,'notify_telegram', fake_notify)
    asyncio.run(monitor.deliver_pending_alerts())
    assert storage.monitor_summary()['stats']['pending_alerts'] == 0
    assert storage.monitor_summary()['stats']['sent_alerts'] == 1
