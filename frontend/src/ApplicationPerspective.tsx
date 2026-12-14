import { useEffect, useRef, useState } from 'react';
import { Link, useSearchParams } from 'react-router';
import { ArrowRight, ChevronDown } from 'lucide-react';
import { api, formatNumber } from './api';
import { useRemote } from './hooks';
import { ErrorBox, Loading } from './ui';
import { displayValue, outcomes, PerspectivePage, score, signed } from './WorkplaceShell';
import type { Catalog, WorkplaceCohort, WorkplacePlan } from './workplaceTypes';

const providerLabel = (model: string) => model.endsWith('120b') ? 'GPT-OSS 120B' : 'GPT-OSS 20B';
const highlighted = ['job_satisfaction_score', 'manager_support_score', 'work_hours_per_week'];

function ModelSignals({ data, catalog }: { data: WorkplaceCohort; catalog: Catalog }) {
  const burnout = data.predictions[catalog.study.preferred.burnout];
  const intention = data.predictions[catalog.study.preferred.intention];
  return <>
    <dl className="app-estimates">
      <div><dt>Average burnout estimate</dt><dd>{score(burnout, 'burnout')}<small> / 10</small><span>CatBoost</span></dd></div>
      <div><dt>Intention to leave estimate</dt><dd>{score(intention, 'intention')}<span>Logistic regression</span></dd></div>
    </dl>
    <dl className="app-factor-list">
      {highlighted.map(id => {
        const signal = data.signals.find(item => item.id === id);
        return signal && <div key={id}><dt>{signal.label}</dt><dd>{signal.mean.toFixed(1)}{id === 'work_hours_per_week' ? ' h' : ' / 10'}</dd></div>;
      })}
    </dl>
  </>;
}

function ModelDetails({ data, catalog }: { data: WorkplaceCohort; catalog: Catalog }) {
  return <details className="perspective-disclosure application-details">
    <summary>See more model results<ChevronDown size={17} /></summary>
    <div className="disclosure-body">
      <div className="perspective-table-scroll" tabIndex={0} role="region" aria-label="Model comparisons">
        <table className="perspective-table">
          <thead><tr><th scope="col">Model</th><th scope="col">Outcome</th><th scope="col">Average estimate</th></tr></thead>
          <tbody>{catalog.models.map(model => {
            const estimate = data.predictions[model.id];
            if (estimate === undefined) return null;
            return <tr key={model.id}><th scope="row">{model.family}<small>{model.variant}</small></th><td>{outcomes[model.task]}</td><td>{score(estimate, model.task)}{model.task === 'burnout' ? ' / 10' : ''}</td></tr>;
          })}</tbody>
        </table>
      </div>
      <p>The next table shows how each estimate changes when the model swaps in a typical training value for one factor.</p>
      <div className="perspective-table-scroll" tabIndex={0} role="region" aria-label="Factor comparisons">
        <table className="perspective-table">
          <thead><tr><th scope="col">Factor</th><th scope="col">Sample average</th><th scope="col">Typical training value</th><th scope="col">Burnout change</th><th scope="col">Intention to leave change</th></tr></thead>
          <tbody>{data.signals.map(item => <tr key={item.id}><th scope="row">{item.label}</th><td>{displayValue(item.mean)}</td><td>{displayValue(item.reference)}</td><td>{item.burnout_delta === null ? 'Unavailable' : `${signed(item.burnout_delta, 2)} points`}</td><td>{item.intention_delta === null ? 'Unavailable' : `${signed(item.intention_delta * 100, 2)} pp`}</td></tr>)}</tbody>
        </table>
      </div>
      <p className="perspective-caption">pp means percentage points. Real workplace effects still need testing.</p>
    </div>
  </details>;
}

function sampleEvidence(action: WorkplacePlan['actions'][number]) {
  const mean = action.evidence.sample_mean.toFixed(1);
  if (action.topic === 'workload') return `This team averaged ${mean} work hours a week.`;
  if (action.topic === 'recovery') return `This team averaged ${mean} hours of sleep a night.`;
  return `${action.evidence.factor} averaged ${mean} out of 10 in this sample.`;
}

function Plan({ catalog, cohort }: { catalog: Catalog; cohort: WorkplaceCohort }) {
  const [model, setModel] = useState(catalog.guidance.models[0]);
  const [plan, setPlan] = useState<WorkplacePlan | null>(null);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState('');
  const controller = useRef<AbortController | null>(null);
  useEffect(() => () => controller.current?.abort(), []);

  async function generate() {
    controller.current?.abort();
    const request = new AbortController();
    controller.current = request;
    setPending(true); setError(''); setPlan(null);
    try {
      const response = await api<WorkplacePlan>('/workplace/recommendations', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ cohort: cohort.id, model }), signal: request.signal,
      });
      if (!request.signal.aborted) setPlan(response);
    } catch (failure) {
      if (!request.signal.aborted) setError(failure instanceof Error ? failure.message : 'We couldn’t load the ideas.');
    } finally {
      if (!request.signal.aborted) setPending(false);
    }
  }

  return <section className="perspective-panel plan-panel" aria-labelledby="plan-title">
    <div className="section-heading"><h2 id="plan-title">Support ideas</h2><p>{catalog.guidance.configured ? 'Use the sample results to find ideas for this team.' : 'See what the study suggests for this team.'}</p></div>
    <div className="plan-controls">
      {catalog.guidance.configured && <div className="perspective-field"><label htmlFor="guidance-model">AI model</label><select id="guidance-model" value={model} disabled={pending} onChange={event => { setModel(event.target.value); setPlan(null); setError(''); }}>
        {catalog.guidance.models.map(option => <option key={option} value={option}>{providerLabel(option)} on Groq</option>)}
      </select></div>}
      <button type="button" className="perspective-button primary-action" disabled={pending} onClick={generate}>
        {pending ? 'Finding ideas…' : 'Get support ideas'}<ArrowRight size={18} aria-hidden="true" />
      </button>
    </div>
    {catalog.guidance.configured && <p className="perspective-caption">Groq uses team averages and study findings.</p>}
    {pending && <span className="sr-only" role="status">Finding ideas…</span>}
    {error && <ErrorBox message={error} retry={generate} />}
    {plan && <div className="plan-results" aria-live="polite">
      <div className="plan-status" role="status">{plan.source === 'groq' && plan.model ? `Generated with ${providerLabel(plan.model)} on Groq` : plan.status === 'provider_unavailable' ? 'Groq is unavailable. Here are ideas from the study.' : 'Ideas from the study'}</div>
      <ol>
        {plan.actions.map(action => <li key={action.topic}>
          <h3>{action.title}</h3><p>{action.action}</p>
          <div className="plan-evidence"><strong>How to check</strong><p>{action.check}</p><small>{sampleEvidence(action)}</small></div>
        </li>)}
      </ol>
      <p className="perspective-caption">These ideas still need testing in real workplaces.</p>
    </div>}
  </section>;
}

function ApplicationDemo({ catalog }: { catalog: Catalog }) {
  const [params, setParams] = useSearchParams();
  const [version, setVersion] = useState(0);
  const selected = catalog.cohorts.find(item => item.id === params.get('sample')) ?? catalog.cohorts[0];
  const result = useRemote<WorkplaceCohort>(`/workplace/cohort/${selected.id}`, version);
  const cohort = result.data?.id === selected.id ? result.data : null;
  return <div className="application-content">
    <section className="perspective-panel application-demo" aria-labelledby="sample-title">
      <div className="application-demo-head"><div className="section-heading"><h2 id="sample-title">Sample team</h2><p>{formatNumber(selected.n)} made-up employee records from the study.</p></div>
        <div className="perspective-field"><label htmlFor="team-sample">Choose a team</label><select id="team-sample" value={selected.id} onChange={e => setParams({ sample: e.target.value }, { replace: true })}>
          {catalog.cohorts.map(item => <option key={item.id} value={item.id}>{item.label}</option>)}
        </select></div>
      </div>
      {result.error ? <ErrorBox message={result.error.message} retry={() => setVersion(v => v + 1)} /> : cohort ? <ModelSignals data={cohort} catalog={catalog} /> : <p className="perspective-caption" role="status">Loading results…</p>}
    </section>
    {cohort && <Plan key={cohort.id} cohort={cohort} catalog={catalog} />}
    {cohort && <ModelDetails data={cohort} catalog={catalog} />}
  </div>;
}

export default function ApplicationPerspective() {
  const [version, setVersion] = useState(0);
  const result = useRemote<Catalog>('/workplace/catalog', version);
  return <PerspectivePage title="Workplace support" description="Pick a sample team, see its results, and get ideas for helping at work.">
    {result.error ? <ErrorBox message={result.error.message} retry={() => setVersion(v => v + 1)} /> : result.data ? <ApplicationDemo catalog={result.data} /> : <Loading label="Loading sample teams" />}
    <nav className="application-workspaces" aria-label="Other workplace tools">
      <Link className="perspective-link" to="/hr">HR workspace <ArrowRight size={16} aria-hidden="true" /></Link>
      <Link className="perspective-link" to="/individual">Personal check-in <ArrowRight size={16} aria-hidden="true" /></Link>
    </nav>
  </PerspectivePage>;
}
