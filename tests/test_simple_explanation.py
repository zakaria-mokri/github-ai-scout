"""v1.1 plain-language report tests (all local, without GitHub or Ollama)."""

import asyncio
import json
from datetime import datetime, timezone

from fastapi.testclient import TestClient

import analyzer
import main
import storage


def sample_snapshot():
    now = datetime.now(timezone.utc).isoformat()
    return {
        'repo': {
            'name': 'demo-editor', 'full_name': 'demo/demo-editor',
            'html_url': 'https://github.com/demo/demo-editor',
            'description': 'A simple tool for editing videos', 'created_at': now,
            'pushed_at': now, 'stargazers_count': 17, 'forks_count': 1,
            'license': {'spdx_id': 'MIT'}, 'has_issues': True,
            'language': 'Python', 'topics': ['video-editor']
        },
        'readme': 'How to install and use this tool. ' * 60,
        'paths': ['README.md', 'tests/test_demo.py', '.github/workflows/test.yml'],
        'tree_truncated': False, 'latest_release': None
    }


def test_plain_language_metadata_fallback_never_invents_features():
    snapshot = sample_snapshot()
    fallback = analyzer.fallback_review(snapshot['repo'], analyzer.calculate_signals(snapshot))
    simple = fallback['simple_explanation']
    assert set(simple) == {'what_it_does', 'everyday_example', 'benefits', 'risks', 'bottom_line'}
    assert 'describe' in simple['what_it_does']
    assert isinstance(simple['benefits'], list) and simple['benefits']
    assert isinstance(simple['risks'], list) and simple['risks']
    assert fallback['purpose_fit_score'] is None
    assert fallback['simple_explanation_ai'] is False


def test_model_simple_explanation_validation_and_safe_defaults():
    snapshot = sample_snapshot()
    fallback = analyzer.fallback_review(snapshot['repo'], analyzer.calculate_signals(snapshot))
    review = analyzer.clean_review({
        'verdict': 'Recommended', 'purpose_fit_score': 72,
        'simple_explanation': {
            'what_it_does': '  It helps you edit videos.  ',
            'everyday_example': 'Like scissors and tape for video clips.',
            'benefits': ['  You can trim clips.  ', 999, 'You can try new ideas.'],
            'risks': ['Learning it may take practice.'],
            'bottom_line': 'Try it on a short video.'
        }
    }, fallback, purpose_provided=True)
    assert review['purpose_fit_score'] == 72
    assert review['simple_explanation_ai'] is True
    assert review['simple_explanation']['what_it_does'] == 'It helps you edit videos.'
    assert review['simple_explanation']['benefits'] == ['You can trim clips.', 'You can try new ideas.']
    assert review['simple_explanation']['bottom_line'] == 'Try it on a short video.'
    missing = analyzer.clean_review({'simple_explanation': {'risks': []}}, fallback, True)
    assert missing['simple_explanation_ai'] is False
    assert missing['simple_explanation']['risks'] == fallback['simple_explanation']['risks']
    assert missing['simple_explanation']['what_it_does'] == fallback['simple_explanation']['what_it_does']


def test_api_and_history_include_simple_section_without_db_migration(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, 'DB_PATH', tmp_path / 'scout.db')

    class FakeGitHub:
        async def __aenter__(self): return self
        async def __aexit__(self, *_): return None
        async def repo_snapshot(self, *args): return sample_snapshot()
        async def search(self, *args, **kwargs): return []

    async def fake_ai(snapshot, signals, purpose):
        return analyzer.clean_review({
            'summary': 'A video editor',
            'verdict': 'Recommended',
            'purpose_fit_score': 88,
            'simple_explanation': {
                'what_it_does': 'It helps people put video clips together.',
                'everyday_example': 'Like building a movie from small blocks.',
                'benefits': ['Can help make a video story.'],
                'risks': ['It might need practice.'],
                'bottom_line': 'Try it for a short clip.'
            }
        }, analyzer.fallback_review(snapshot['repo'], signals), True)

    monkeypatch.setattr(main, 'GitHubClient', FakeGitHub)
    monkeypatch.setattr(main, 'ollama_review', fake_ai)
    with TestClient(main.app) as client:
        response = client.post('/api/analyze', json={
            'url': 'https://github.com/demo/demo-editor',
            'purpose': 'edit videos'})
        assert response.status_code == 200
        report = response.json()
        assert report['review']['simple_explanation']['what_it_does'].startswith('It helps')
        assert report['purpose_fit_score'] == 88
        saved = client.get('/api/history').json()
        assert saved[0]['report']['review']['simple_explanation'] == report['review']['simple_explanation']


def test_ollama_prompt_and_nested_json_are_handled_without_network(monkeypatch):
    snapshot = sample_snapshot()
    signals = analyzer.calculate_signals(snapshot)

    class FakeResponse:
        def raise_for_status(self): pass
        def json(self):
            return {'message': {'content': json.dumps({
                'summary': 'Helpful project', 'verdict': 'Worth trying',
                'purpose_fit_score': 76, 'pros': ['README'], 'cons': ['Limited data'],
                'risks': ['Not audited'], 'fit_for_purpose': 'A reasonable match',
                'recommendation': 'Test with a sample',
                'simple_explanation': {
                    'what_it_does': 'This helps put video clips together.',
                    'everyday_example': 'Like cutting paper and gluing pieces together.',
                    'benefits': ['Make a little movie'],
                    'risks': ['Some tools may take time to learn'],
                    'bottom_line': 'Try it first on a tiny project.'
                }
            })}}

    class FakeClient:
        def __init__(self, *args, **kwargs): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *args): pass
        async def post(self, url, json):
            system = json['messages'][0]['content']
            assert 'EXPLAIN IT BETTER' in system
            assert 'simple_explanation' in system
            assert json['model'] == analyzer.OLLAMA_MODEL
            return FakeResponse()

    monkeypatch.setattr(analyzer.httpx, 'AsyncClient', FakeClient)
    review = asyncio.run(analyzer.ollama_review(snapshot, signals, 'Make a short movie'))
    assert review['simple_explanation']['benefits'] == ['Make a little movie']
    assert review['purpose_fit_score'] == 76
