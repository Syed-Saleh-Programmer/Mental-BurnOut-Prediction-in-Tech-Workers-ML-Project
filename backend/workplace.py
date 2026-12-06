from __future__ import annotations

import json
import logging
import os
from functools import lru_cache
from typing import Annotated, Literal
from urllib.error import URLError
from urllib.request import Request as ProviderRequest, urlopen

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from backend.paths import DATA_DIR


router = APIRouter(prefix='/api/workplace', tags=['Workplace research and guidance'])
logger = logging.getLogger('workwell.workplace')
DEMO_PATH = DATA_DIR / 'demo' / 'workplace_research.json'
ProviderModel = Literal['openai/gpt-oss-20b', 'openai/gpt-oss-120b']
PROVIDER_MODELS = ('openai/gpt-oss-20b', 'openai/gpt-oss-120b')
Topic = Literal['satisfaction', 'support', 'workload', 'recovery']
ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=6, max_length=440)]

TOPICS = {
    'satisfaction': {'factor': 'job_satisfaction_score', 'title': 'Improve job satisfaction',
                     'action': 'Ask what makes work harder for the team. Pick one problem that comes up often and agree on a small change to try.',
                     'check': 'In four weeks, ask the team the same questions in another anonymous survey. Review what changed together.'},
    'support': {'factor': 'manager_support_score', 'title': 'Make manager support easier to get',
                'action': 'Set up short, regular check-ins. Ask what is getting in the way and agree on who will help.',
                'check': 'After two weeks, ask whether the team got the help they needed.'},
    'workload': {'factor': 'work_hours_per_week', 'title': 'Review workload and deadlines',
                 'action': 'Review what’s due in the next two weeks. If there is too much to do, decide what can wait or who else can help.',
                 'check': 'In two weeks, check whether hours fell and whether the most important work got done.'},
    'recovery': {'factor': 'sleep_hours_per_night', 'title': 'Protect recovery time',
                 'action': 'Agree on when messages can wait and who covers when someone is on leave. Make time for breaks.',
                 'check': 'Ask whether people can take breaks and finish work on time.'},
}


class GuidanceRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    cohort: str = Field(min_length=1, max_length=24)
    model: ProviderModel = 'openai/gpt-oss-20b'


class Recommendation(BaseModel):
    model_config = ConfigDict(extra='forbid')
    topic: Topic
    action: ShortText
    check: ShortText


class ProviderPlan(BaseModel):
    model_config = ConfigDict(extra='forbid')
    actions: list[Recommendation] = Field(min_length=2, max_length=3)


@lru_cache(maxsize=1)
def demo_data() -> dict:
    try:
        return json.loads(DEMO_PATH.read_text(encoding='utf-8'))
    except (OSError, ValueError) as exc:
        logger.error('The workplace demo data could not be read.')
        raise HTTPException(503, detail='The preloaded research data are unavailable.') from exc


def cohort_data(cohort_id: str) -> dict:
    result = demo_data()['cohorts'].get(cohort_id)
    if result is None:
        raise HTTPException(404, detail='This preloaded sample does not exist.')
    return result


@router.get('/catalog')
def catalog():
    data = demo_data()
    return {'study': data['study'], 'models': data['models'], 'samples': data['samples'],
            'cohorts': [{key: cohort[key] for key in ('id', 'label', 'n')} for cohort in data['cohorts'].values()],
            'guidance': {'configured': bool(os.getenv('GROQ_API_KEY', '').strip()), 'models': PROVIDER_MODELS}}


@router.get('/evidence')
def evidence():
    return demo_data()['evidence']


@router.get('/example')
def example(model: Annotated[str, Query(max_length=100)], sample: Annotated[str, Query(max_length=24)]):
    result = demo_data()['examples'].get(model, {}).get(sample)
    if result is None:
        raise HTTPException(404, detail='This model or preloaded example does not exist.')
    return {'model': model, 'sample': sample, **result}


@router.get('/cohort/{cohort_id}')
def cohort(cohort_id: str):
    return cohort_data(cohort_id)


def study_context(cohort: dict, data: dict) -> dict:
    """Build an allowlisted prompt from aggregate model outputs and study metrics."""
    signals = {signal['id']: signal for signal in cohort['signals']}
    followup = data['evidence']['followup']
    factors = [{'topic': topic, 'factor': signals[definition['factor']]['label'],
             'sample_mean': signals[definition['factor']]['mean'],
             'training_reference': signals[definition['factor']]['reference'],
             'modeled_burnout_difference': signals[definition['factor']]['burnout_delta'],
             'modeled_intention_difference': signals[definition['factor']]['intention_delta'],
             'studied_comparisons': [{key: row[key] for key in
                  ('task', 'family', 'primary_metric', 'with_minus_without', 'lower_95', 'upper_95')}
                  for row in followup if row['factor'] == definition['factor']],
             'example_action': definition['action']}
               for topic, definition in TOPICS.items()]
    preferred = data['study']['preferred']
    return {'source': 'synthetic held-out team sample', 'sample_size': cohort['n'],
            'model_averages': {outcome: cohort['predictions'][model] for outcome, model in preferred.items()},
            'factors': factors}


def ask_groq(api_key: str, model: ProviderModel, context: dict) -> ProviderPlan:
    instructions = (
        'Write a short, practical workplace support plan for a team using only the supplied aggregate study context. '
        'Choose two or three distinct topics. Give each a specific team-level change and a safe way to check progress. '
        'Treat the model contrasts as exploratory associations on synthetic data. Near-zero results are weak evidence. '
        'Do not repeat numerical scores, estimate intervention benefits, claim causation, diagnose people, recommend '
        'individual employment decisions, or report anyone as a flight risk. Use everyday words and short sentences. '
        'Give one practical step and one way to check it for each topic. Keep each to one or two sentences.'
    )
    payload = {'model': model, 'reasoning_effort': 'low', 'max_completion_tokens': 1800,
               'messages': [{'role': 'system', 'content': instructions},
                            {'role': 'user', 'content': json.dumps(context, ensure_ascii=False)}],
               'response_format': {'type': 'json_schema', 'json_schema': {
                   'name': 'workplace_support_plan', 'strict': True, 'schema': ProviderPlan.model_json_schema()}}}
    request = ProviderRequest('https://api.groq.com/openai/v1/chat/completions',
                              data=json.dumps(payload).encode(), method='POST',
                              headers={'Authorization': f'Bearer {api_key}', 'Content-Type': 'application/json',
                                       'Accept': 'application/json', 'User-Agent': 'Workwell/1.0'})
    with urlopen(request, timeout=25) as response:
        result = json.loads(response.read(1_000_000))
    plan = ProviderPlan.model_validate_json(result['choices'][0]['message']['content'])
    if len({action.topic for action in plan.actions}) != len(plan.actions):
        raise ValueError('The provider returned repeated topics.')
    return plan


@lru_cache(maxsize=8)
def generated_plan(api_key: str, model: ProviderModel, cohort_id: str) -> ProviderPlan:
    return ask_groq(api_key, model, study_context(cohort_data(cohort_id), demo_data()))


def local_plan(context: list[dict]) -> ProviderPlan:
    def rank(item):
        # Compare movements as a fraction of each outcome's display scale.
        return max(0, -(item['modeled_burnout_difference'] or 0) / 10,
                   -(item['modeled_intention_difference'] or 0))

    ordered = sorted(context, key=rank, reverse=True)[:3]
    return ProviderPlan(actions=[Recommendation(topic=topic, action=TOPICS[topic]['action'], check=TOPICS[topic]['check'])
                                 for topic in (item['topic'] for item in ordered)])


@router.post('/recommendations')
def recommendations(body: GuidanceRequest):
    context = study_context(cohort_data(body.cohort), demo_data())['factors']
    api_key = os.getenv('GROQ_API_KEY', '').strip()
    source = 'study'
    status = 'not_configured'
    plan = None
    if api_key:
        try:
            plan = generated_plan(api_key, body.model, body.cohort)
            source, status = 'groq', 'generated'
        except (URLError, TimeoutError, ValueError, KeyError, IndexError, TypeError, OSError) as exc:
            logger.warning('Workplace guidance provider unavailable (%s).', type(exc).__name__)
            status = 'provider_unavailable'
    if plan is None:
        plan = local_plan(context)
    by_topic = {row['topic']: row for row in context}
    return {'cohort': body.cohort, 'source': source, 'status': status,
            'model': body.model if source == 'groq' else None,
            'actions': [{**item.model_dump(), 'title': TOPICS[item.topic]['title'], 'evidence': by_topic[item.topic]}
                        for item in plan.actions]}
