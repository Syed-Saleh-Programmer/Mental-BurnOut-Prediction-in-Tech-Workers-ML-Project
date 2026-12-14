import io
import json
from urllib.error import URLError

from fastapi.testclient import TestClient

from backend.main import app
from backend import workplace


def test_all_models_offer_held_out_examples_and_followup_predictor_sets(client):
    catalog = client.get('/api/workplace/catalog').json()
    assert len(catalog['models']) == catalog['study']['model_n'] == 29
    assert len(catalog['samples']) == 4
    for model in catalog['models']:
        response = client.get('/api/workplace/example', params={'model': model['id'], 'sample': 'satisfaction'})
        assert response.is_success
        example = response.json()
        assert len(example['factors']) == model['features']
        if model['task'] == 'intention':
            assert 0 <= example['value'] <= 1
        if model['id'].endswith('without_job_satisfaction_score'):
            features = {factor['id'] for factor in example['factors']}
            assert 'job_satisfaction_score' not in features and 'burnout_score' in features
    assert client.get('/api/workplace/example', params={'model': '../model', 'sample': 'satisfaction'}).status_code == 404
    evidence = client.get('/api/workplace/evidence').json()
    assert len(evidence['followup']) == 6 and evidence['interactions'] and evidence['protective']


def test_local_guidance_uses_the_selected_team_sample(client, monkeypatch):
    monkeypatch.delenv('GROQ_API_KEY', raising=False)
    cohort = client.get('/api/workplace/cohort/remote').json()
    response = client.post('/api/workplace/recommendations', json={'cohort': 'remote'})
    assert response.is_success
    plan = response.json()
    assert cohort['n'] == 240 and len(cohort['predictions']) == 10
    assert plan['source'] == 'study' and plan['status'] == 'not_configured'
    expected = {signal['label']: signal['mean'] for signal in cohort['signals']}
    assert all(item['evidence']['sample_mean'] == expected[item['evidence']['factor']] for item in plan['actions'])
    assert client.post('/api/workplace/recommendations', json={'cohort': 'remote', 'model': 'other'}).status_code == 422


def test_groq_payload_is_server_side_and_constrained_to_aggregate_evidence(monkeypatch):
    client = TestClient(app)
    monkeypatch.setenv('GROQ_API_KEY', 'test-workplace-key')
    payloads = []

    def provider(request, timeout):
        assert request.full_url == 'https://api.groq.com/openai/v1/chat/completions'
        assert request.get_header('Authorization') == 'Bearer test-workplace-key'
        assert request.get_header('Accept') == 'application/json'
        assert request.get_header('User-agent') == 'Workwell/1.0'
        assert timeout == 25
        payload = json.loads(request.data)
        assert payload['model'] == 'openai/gpt-oss-120b'
        assert payload['response_format']['json_schema']['strict'] is True
        signals = json.loads(payload['messages'][1]['content'])
        assert set(signals) == {'source', 'sample_size', 'model_averages', 'factors'}
        assert set(signals['model_averages']) == {'burnout', 'intention'}
        assert signals['sample_size'] == 240
        assert 'employee_id' not in payload['messages'][1]['content']
        assert any(item['studied_comparisons'] for item in signals['factors'])
        payloads.append(payload)
        response = {'actions': [{'topic': 'support', 'action': 'Offer weekly team check-ins.', 'check': 'Ask about resolved blockers.'},
                                {'topic': 'workload', 'action': 'Review deadlines and workload together.', 'check': 'Compare hours during the next two weeks.'}]}
        return io.BytesIO(json.dumps({'choices': [{'message': {'content': json.dumps(response)}}]}).encode())

    monkeypatch.setattr(workplace, 'urlopen', provider)
    for _ in range(2):
        response = client.post('/api/workplace/recommendations', json={'cohort': 'remote', 'model': 'openai/gpt-oss-120b'})
        assert response.is_success and response.json()['source'] == 'groq'
        assert response.json()['actions'][0]['evidence']['factor'] == 'Manager support'
        assert 'test-workplace-key' not in response.text
    assert len(payloads) == 1

    def unavailable(*args, **kwargs):
        raise URLError('offline')

    monkeypatch.setattr(workplace, 'urlopen', unavailable)
    plan = client.post('/api/workplace/recommendations', json={'cohort': 'hybrid'}).json()
    assert plan['source'] == 'study' and plan['status'] == 'provider_unavailable'
