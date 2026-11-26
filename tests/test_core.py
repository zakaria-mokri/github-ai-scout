import pytest
from fastapi.testclient import TestClient
import storage
from analyzer import calculate_signals, alternative_query, rank_alternatives, fallback_review
from github_client import parse_repo_url
from monitor import relevance_score
from main import app


def test_parse_url_valid():
    assert parse_repo_url('https://github.com/fastapi/fastapi') == ('fastapi','fastapi')
    assert parse_repo_url('https://github.com/a/b.git') == ('a','b')


@pytest.mark.parametrize('url', ['https://evil.com/a/b','http://github.com/a/b','https://github.com/a/b/issues','https://github.com/a','https://github.com.evil.com/a/b'])
def test_url_validation(url):
    with pytest.raises(ValueError):
        parse_repo_url(url)


def sample_snapshot():
    return {'repo': {'name':'sample','full_name':'example/sample','description':'Video editing tool','created_at':'2025-01-01T00:00:00Z','pushed_at':'2026-11-01T00:00:00Z','stargazers_count':85,'forks_count':10,'license':{'spdx_id':'MIT'},'has_issues':True,'topics':['video-editing']}, 'paths':['README.md','tests/test_app.py','.github/workflows/test.yml','package-lock.json'],'readme':'Installation and usage example. '*60,'tree_truncated':False,'latest_release':{'name':'v1.0'}}


def test_score_and_baseline():
    shot = sample_snapshot()
    signals = calculate_signals(shot)
    assert 0 <= signals['score'] <= 100
    assert signals['has_tests'] and signals['has_ci']
    assert signals['has_license']
    out=fallback_review(shot['repo'], signals)
    assert out['pros'] and out['risks']


def test_relevance_and_alternatives():
    repo = sample_snapshot()['repo']
    assert alternative_query(repo).startswith('topic:')
    score, reason = relevance_score({'name':'video-editing-tool','description':'Tool for video editing','topics':['video-editing'], 'created_at':'2026-11-01T00:00:00Z', 'pushed_at':'2026-11-01T00:00:00Z','stargazers_count':3}, 'video editing')
    assert score >= 35 and 'video editing' in reason
    items=[{'full_name':'example/sample','archived':False}, {'full_name':'elsewhere/editor','html_url':'https://github.com/elsewhere/editor','stargazers_count':50,'forks_count':10,'pushed_at':'2026-10-10T00:00:00Z'}]
    assert len(rank_alternatives(items,repo))==1


def test_web_and_watchlist(tmp_path,monkeypatch):
    monkeypatch.setattr(storage,'DB_PATH',tmp_path/'scout.db')
    with TestClient(app) as client:
        assert client.get('/').status_code==200
        assert client.get('/api/watchlists').json()==[]
        r=client.post('/api/watchlists',json={'keywords':['video editing','subtitles'],'interval_minutes':30})
        assert r.status_code==201
        watcher=r.json()['id']
        assert client.get('/api/watchlists').json()[0]['keywords']==['video editing','subtitles']
        assert client.get('/api/discoveries').json()==[]
        assert client.delete(f'/api/watchlists/{watcher}').status_code==200
        assert client.get('/api/watchlists').json()==[]
