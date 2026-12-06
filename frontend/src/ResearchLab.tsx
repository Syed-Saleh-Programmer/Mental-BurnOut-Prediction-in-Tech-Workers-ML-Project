import { Link, useSearchParams } from 'react-router';
import { useState, type CSSProperties, type ReactNode } from 'react';
import { ArrowDownToLine, ArrowRight, ChevronDown, SlidersHorizontal } from 'lucide-react';
import { formatNumber, saveText } from './api';
import { useRemote } from './hooks';
import { ErrorBox, Loading } from './ui';
import { displayValue, familyNames, metricNames, outcomes, PerspectivePage, score, signed } from './WorkplaceShell';
import type { Catalog, ModelExample, Outcome, ResearchModel, SampleFactor, StudyEvidence } from './workplaceTypes';

function useRetry() {
  const [version, setVersion] = useState(0);
  return [version, () => setVersion(v => v + 1)] as const;
}

function ResearchTable({ headers, children }: { headers: string[]; children: ReactNode }) {
  return <div className="perspective-table-scroll" tabIndex={0} role="region" aria-label={`${headers[0]} results`}>
    <table className="perspective-table"><thead><tr>{headers.map(header => <th scope="col" key={header}>{header}</th>)}</tr></thead><tbody>{children}</tbody></table>
  </div>;
}

function studyModel(model: string) {
  const [, scope, family] = model.split('__');
  return `${familyNames[family] ?? family}${scope === 'workplace' ? ' (workplace inputs)' : ''}`;
}

const sampleLabels: Record<string, string> = { typical: 'Typical example', workload: 'Long hours, less sleep',
  support: 'Lower manager support', satisfaction: 'Lower job satisfaction' };

const factorDirections: Record<string, string> = {
  lower_at_higher_values: 'Lower estimate as the factor rises',
  higher_at_higher_values: 'Higher estimate as the factor rises',
  nonlinear_or_inconsistent: 'No clear pattern',
};

const factorEvidence: Record<string, string> = {
  potentially_protective_association: 'Potentially protective',
  contrary_association: 'Opposite of what the study expected',
  inconsistent_joint_evidence_across_folds: 'Results varied across tests',
  insufficient_or_nonmonotonic_evidence: 'No clear evidence',
  insufficient_stability_evidence: 'Too few checks to tell',
};

function Findings({ catalog }: { catalog: Catalog }) {
  const [version, retry] = useRetry();
  const result = useRemote<StudyEvidence>('/workplace/evidence', version);
  const [protection, setProtection] = useState('burnout__full__catboost');
  if (result.error) return <ErrorBox message={result.error.message} retry={retry} />;
  if (!result.data) return <Loading label="Loading study findings" />;
  const { followup, burnout, protective, interactions, actions } = result.data;
  const factors = catalog.study.factor_labels;
  const models = Array.from(new Set(protective.map(row => row.model)));
  return <section className="study-findings" aria-label="Study findings">
    <div className="finding-lead perspective-panel">
      <div className="section-heading"><h2>What the study found</h2><p>The study used {formatNumber(catalog.study.n)} synthetic employee records, made up for research.</p></div>
      <div className="finding-summary"><div><h3>Manager support</h3><p>Manager support made burnout estimates slightly more accurate. It made little difference to predictions of intention to leave.</p></div><div><h3>Job satisfaction</h3><p>Job satisfaction helped predict intention to leave, even with burnout included.</p></div></div>
      <details className="perspective-disclosure"><summary>See the numbers<ChevronDown size={17} /></summary><div className="disclosure-body">
        <p>We tested six model versions, leaving out one factor at a time. Every intention-to-leave model kept burnout.</p>
        <ResearchTable headers={['Factor', 'Outcome and model', 'With factor', 'Without factor', 'Difference and 95% interval']}>
          {followup.map(row => <tr key={`${row.factor}-${row.task}-${row.family}`}><th scope="row">{factors[row.factor]}</th><td>{outcomes[row.task]}<small>{familyNames[row.family]}, {metricNames[row.primary_metric]}</small></td><td>{row.with_factor.toFixed(4)}</td><td>{row.without_factor.toFixed(4)}</td><td>{signed(row.with_minus_without, 6)}<small>{signed(row.lower_95, 6)} to {signed(row.upper_95, 6)}</small></td></tr>)}
        </ResearchTable>
        <p className="perspective-caption">Lower mean absolute error and higher average precision are better. We used the same test records for each comparison.</p>
      </div></details>
    </div>
    <details className="perspective-disclosure"><summary>Does burnout help predict intention to leave?<ChevronDown size={17} /></summary><div className="disclosure-body">
      <p>Average precision rose slightly in all five models when we included burnout.</p>
      <ResearchTable headers={['Model', 'Gain in average precision', 'Paired 95% interval']}>{burnout.map(row => <tr key={row.family}><th scope="row">{familyNames[row.family]}</th><td>{signed(row.estimate)}</td><td>{signed(row.lower_95)} to {signed(row.upper_95)}</td></tr>)}</ResearchTable>
    </div></details>
    <details className="perspective-disclosure"><summary>Potentially protective factors<ChevronDown size={17} /></summary><div className="disclosure-body">
      <p>These checks show which factors went along with lower estimates. We still need to test them in real workplaces.</p>
      <div className="perspective-field"><label htmlFor="evidence-model">Model</label><select id="evidence-model" value={protection} onChange={e => setProtection(e.target.value)}>{models.map(model => <option key={model} value={model}>{outcomes[model.split('__')[0] as Outcome]}, {studyModel(model)}</option>)}</select></div>
      <ResearchTable headers={['Factor', 'Pattern', 'What the tests showed']}>{protective.filter(row => row.model === protection).map(row => <tr key={row.feature}><th scope="row">{factors[row.feature]}</th><td>{factorDirections[row.direction]}</td><td>{factorEvidence[row.protective_status]}</td></tr>)}</ResearchTable>
    </div></details>
    <details className="perspective-disclosure"><summary>How factors interact<ChevronDown size={17} /></summary><div className="disclosure-body">
      <p>We checked whether one factor mattered more when another was high or low. The differences were small or varied across models.</p>
      <ResearchTable headers={['Factors', 'Outcome and model', 'Interaction contrast']}>{interactions.map(row => <tr key={`${row.model}-${row.first_factor}-${row.second_factor}`}><th scope="row">{factors[row.first_factor]} and {factors[row.second_factor]}</th><td>{outcomes[row.task]}<small>{studyModel(row.model)}</small></td><td>{row.interaction_contrast === null ? 'Unavailable' : signed(row.interaction_contrast, 6)}<small>{row.scale}</small></td></tr>)}</ResearchTable>
    </div></details>
    <details className="perspective-disclosure"><summary>Workplace ideas to test<ChevronDown size={17} /></summary><div className="disclosure-body">
      <p>The study found mixed evidence for these ideas. Their effects still need testing.</p>
      <ResearchTable headers={['Area', 'What to try']}>{actions.map(row => <tr key={row.condition}><th scope="row">{row.condition}</th><td>{row.proposed_action}</td></tr>)}</ResearchTable>
      <Link className="perspective-link" to="/application">Open workplace support <ArrowRight size={16} /></Link>
    </div></details>
  </section>;
}

function downloadExample(model: ResearchModel, example: ModelExample, sample: string) {
  const csv = (value: string | number) => `"${String(value).replaceAll('"', '""')}"`;
  const rows = [
    ['Outcome', 'Model', 'Variant', 'Sample', 'Prediction', 'Factor', 'Sample value', 'Reference value', 'Reference prediction', 'Change'],
    ...example.factors.map(factor => [outcomes[model.task], model.family, model.variant, sample, example.value,
      factor.label, factor.observed, factor.reference, factor.estimate, factor.delta]),
  ];
  saveText(rows.map(row => row.map(csv).join(',')).join('\r\n'), `workwell-${model.id}-${example.sample}.csv`);
}

function FactorView({ factor, outcome }: { factor: SampleFactor; outcome: Outcome }) {
  const values = factor.curve.map(([, value]) => value);
  const low = Math.min(...values);
  const span = Math.max(...values) - low;
  return <section className="factor-profile" aria-label={`${factor.label} profile`}>
    <div className="section-heading"><h3>{factor.label}</h3><p><strong>{displayValue(factor.observed)}</strong> in this example and <strong>{displayValue(factor.reference)}</strong> as a typical training value.</p></div>
    <div className="profile-rows" aria-label="Estimates at different values">
      <div className="profile-row profile-labels"><span>Value</span><span /><span>Estimate</span></div>
      {factor.curve.map(([setting, prediction]) => <div className="profile-row" key={setting}>
        <span title={displayValue(setting)}>{displayValue(setting)}</span>
        <span className="profile-track" aria-hidden="true"><i style={{ '--profile-position': `${span > 0 ? 6 + ((prediction - low) / span) * 88 : 50}%` } as CSSProperties} /></span>
        <strong>{score(prediction, outcome)}</strong>
      </div>)}
    </div>
    <p className="perspective-caption">The dots compare estimates for this factor.</p>
  </section>;
}

function ModelExplorer({ catalog }: { catalog: Catalog }) {
  const [params, setParams] = useSearchParams();
  const [version, retry] = useRetry();
  const task: Outcome = params.get('outcome') === 'intention' ? 'intention' : 'burnout';
  const models = catalog.models.filter(model => model.task === task);
  const preferred = catalog.study.preferred[task];
  const model = models.find(option => option.id === params.get('model')) ?? models.find(option => option.id === preferred)!;
  const sample = catalog.samples.find(option => option.id === params.get('sample')) ?? catalog.samples[0];
  const set = (entries: Record<string, string>) => setParams(old => {
    const next = new URLSearchParams(old);
    for (const [key, value] of Object.entries(entries)) value ? next.set(key, value) : next.delete(key);
    return next;
  }, { replace: true });
  const pathFor = (id: string) => `/workplace/example?${new URLSearchParams({ model: id, sample: sample.id })}`;
  const current = useRemote<ModelExample>(pathFor(model.id), version);
  const comparisonModel = models.find(option => option.id === model.reference);
  const reference = useRemote<ModelExample>(comparisonModel ? pathFor(comparisonModel.id) : null, version);
  const example = current.data?.model === model.id && current.data.sample === sample.id ? current.data : null;
  const referenceValue = reference.data && reference.data.model === comparisonModel?.id && reference.data.sample === sample.id ? reference.data.value : null;
  const factor = example?.factors.find(item => item.id === params.get('factor')) ?? example?.factors.find(item => item.id === (task === 'burnout' ? 'manager_support_score' : 'job_satisfaction_score')) ?? example?.factors[0];
  return <section className="lab-body" aria-label="Try the models">
    <div className="lab-top-grid">
      <div className="perspective-panel lab-controls">
        <div className="section-heading"><h2>Choose a model</h2></div>
        <fieldset className="outcome-control"><legend>What to estimate</legend><div className="perspective-segment">
          {Object.entries(outcomes).map(([id, label]) => <button key={id} type="button" aria-pressed={id === task} onClick={() => set({ outcome: id, model: '', factor: '' })}>{label}</button>)}
        </div></fieldset>
        <div className="perspective-field"><label htmlFor="research-model">Model</label><select id="research-model" value={model.id} onChange={e => set({ model: e.target.value, factor: '' })}>
          {models.map(item => <option key={item.id} value={item.id}>{item.family}{item.variant !== 'Full model' && `, ${item.variant.toLowerCase()}`}{item.preferred ? ' (preferred)' : ''}</option>)}
        </select></div>
        <div className="perspective-field"><label htmlFor="research-example">Example</label><select id="research-example" value={sample.id} onChange={e => set({ sample: e.target.value })}>
          {catalog.samples.map(item => <option key={item.id} value={item.id}>{sampleLabels[item.id] ?? item.label}</option>)}
        </select></div>
        <p className="perspective-caption">The examples are made-up employee records from the study.</p>
      </div>
      <div className="lab-reading perspective-panel">
        <div className="lab-reading-main"><div><h2>{outcomes[task]} estimate</h2><p>{model.family}, {model.variant.toLowerCase()}</p></div>
          {current.error ? <ErrorBox message={current.error.message} retry={retry} /> : example ? <div className="estimate-line" aria-live="polite"><strong>{score(example.value, task)}</strong>{task === 'burnout' && <span>/ 10</span>}</div> : <div className="estimate-placeholder" role="status">Loading estimate…</div>}
          <div className="estimate-context"><span>{task === 'burnout' ? `Burnout in this record was ${sample.burnout.toFixed(1)} / 10` : sample.intention ? 'This record shows an intention to leave' : 'This record shows no intention to leave'}</span></div>
          {referenceValue !== null && <p className="estimate-reference">Full model ({comparisonModel?.family}) <strong>{score(referenceValue, task)}{task === 'burnout' ? ' / 10' : ''}</strong></p>}
        </div>
        <div className="lab-metrics"><div className="lab-metrics-title"><h3>How the model did</h3><span>{formatNumber(model.test_n)} test records</span></div><dl>
          {Object.entries(model.metrics).map(([name, value]) => <div key={name}><dt>{metricNames[name] ?? name}</dt><dd>{value.toFixed(3)}</dd></div>)}
          {model.threshold !== null && <div><dt>Decision threshold</dt><dd>{score(model.threshold, 'intention')}</dd></div>}
        </dl></div>
      </div>
    </div>
    {example && <div className="perspective-panel lab-factors">
      <div className="section-heading heading-with-action"><div><h2>Explore a factor</h2><p>See how the estimate changes when one factor changes.</p></div>
        <button type="button" className="perspective-button quiet" onClick={() => downloadExample(model, example, sampleLabels[sample.id] ?? sample.label)}><ArrowDownToLine size={17} />Download CSV</button>
      </div>
      {example.factors.length && factor ? <div className="lab-factor-grid">
        <div><div className="perspective-field"><label htmlFor="research-factor"><SlidersHorizontal size={16} />Factor</label><select id="research-factor" value={factor.id} onChange={e => set({ factor: e.target.value })}>
          {example.factors.map(item => <option key={item.id} value={item.id}>{item.label}</option>)}
        </select></div>
        <div className="factor-delta"><span>Change at the typical training value</span><strong>{task === 'intention' ? `${signed(factor.delta * 100, 2)} percentage points` : `${signed(factor.delta, 2)} points`}</strong></div></div>
        <FactorView factor={factor} outcome={task} />
      </div> : <p>The dummy baseline uses the same output for all sample inputs.</p>}
      <details className="perspective-disclosure"><summary>All {model.features} model inputs<ChevronDown size={17} /></summary><div className="disclosure-body">
        <ResearchTable headers={['Factor', 'Example value', 'Typical training value', 'Estimate at typical value', 'Change']}>
          {example.factors.map(item => <tr key={item.id}><th scope="row">{item.label}</th><td>{displayValue(item.observed)}</td><td>{displayValue(item.reference)}</td><td>{score(item.estimate, task)}</td><td>{task === 'intention' ? `${signed(item.delta * 100, 2)} pp` : signed(item.delta, 2)}</td></tr>)}
        </ResearchTable>
      </div></details>
      <p className="perspective-caption">Only one input changes at a time. Real workplace effects need separate testing.</p>
    </div>}
  </section>;
}

export default function ResearchLab() {
  const [version, retry] = useRetry();
  const [params, setParams] = useSearchParams();
  const showingFindings = params.get('view') === 'findings';
  const result = useRemote<Catalog>('/workplace/catalog', version);
  function setView(findings: boolean) {
    setParams(current => {
      const next = new URLSearchParams(current);
      if (findings) next.set('view', 'findings');
      else next.delete('view');
      return next;
    });
  }
  return <PerspectivePage title="Research lab" description="Try different models on the same examples and see what the study found.">
    <nav className="perspective-view-tabs" aria-label="Research sections">
      <button type="button" aria-pressed={!showingFindings} onClick={() => setView(false)}>Try the models</button>
      <button type="button" aria-pressed={showingFindings} onClick={() => setView(true)}>Study findings</button>
    </nav>
    {result.error ? <ErrorBox message={result.error.message} retry={retry} /> : !result.data ? <Loading label="Loading the models" /> : showingFindings ? <Findings catalog={result.data} /> : <ModelExplorer catalog={result.data} />}
  </PerspectivePage>;
}
