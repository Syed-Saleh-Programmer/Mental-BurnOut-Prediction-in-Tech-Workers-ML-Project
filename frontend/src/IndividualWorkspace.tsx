import { useEffect, useState, type ReactNode } from 'react';
import { Link, Navigate, NavLink, Outlet, Route, Routes, useLocation } from 'react-router';
import { ArrowDownToLine, ArrowLeft, ArrowLeftRight, ArrowRight, Check, Compass, Leaf, RotateCcw, ShieldCheck } from 'lucide-react';
import { IndividualProvider, useIndividual } from './IndividualContext';
import { SelfAssessment } from './SelfAssessment';
import { Brand, ErrorBox, Loading } from './ui';
import { api, saveText } from './api';
import type { CheckInFactor } from './types';

interface Scenario { comparisons: (CheckInFactor & { current: number | null; planned: number | null; delta: number | null })[]; suggestions: { title: string; text: string }[]; method: string }
function Layout() {
  const { data } = useIndividual(); const location = useLocation();
  const exploring = location.pathname.endsWith('explore');
  const summary = location.pathname.endsWith('results');
  return <div className="individual-app">
    <header className="individual-header"><div className="individual-brand"><Brand /><span className="personal-space">Personal space</span></div><Link className="button secondary" to="/"><ArrowLeftRight size={15} />Switch experience</Link></header>
    <div className="individual-nav-bar"><div className="individual-navigation"><nav aria-label="Individual navigation">
      <NavLink end to="/individual"><span className="journey-number">{data.result ? <Check size={13} /> : '01'}</span>Your check-in</NavLink>
      {data.result ? <><NavLink to="/individual/results"><span className="journey-number">02</span>Your summary</NavLink><NavLink to="/individual/explore"><span className="journey-number">03</span>Explore changes</NavLink></> : <><span aria-disabled="true"><span className="journey-number">02</span>Your summary</span><span aria-disabled="true"><span className="journey-number">03</span>Explore changes</span></>}
    </nav><span className="privacy-status"><ShieldCheck size={14} />Private by design</span></div></div>
    <main id="main" className="individual-main"><div className="individual-heading"><div><span className="individual-eyebrow">{exploring ? 'Small changes, more possibility' : summary ? 'Your personal perspective' : 'A moment for yourself'}</span><h1>{exploring ? 'Make room for a different balance.' : summary ? 'A clearer picture of where you are.' : 'How are you feeling at work?'}</h1><p>{exploring ? 'Consider a few practical changes. Start with what feels manageable.' : summary ? 'Your experience matters. Here’s what your check-in tells you.' : 'Check in with your energy, rest, and support. Take it at your own pace.'}</p></div><span className="individual-heading-note">{exploring ? <Compass size={18} /> : <Leaf size={18} />}<span>{exploring ? 'One change at a time' : 'A little perspective goes a long way'}</span></span></div><Outlet /></main>
    <footer className="individual-footer"><span>Workwell <span className="footer-dot">·</span> A little perspective for your working life.</span><span><ShieldCheck size={14} />A personal reflection, not a diagnosis.</span></footer>
  </div>;
}
function ResultOnly({ children }: { children: ReactNode }) { const { data } = useIndividual(); return data.result ? children : <Navigate to="/individual" replace />; }

function Explorer() {
  const { data, setData } = useIndividual();
  const result = data.result!;
  const current = Object.fromEntries(result.factors.map(f => [f.id, f.value]));
  const original = Object.fromEntries(result.factors.map(f => [f.id, f.value === null ? '' : String(f.value)]));
  const [values, setValues] = useState<Record<string, string>>(data.scenario || original);
  const [response, setResponse] = useState<Scenario | null>(null); const [error, setError] = useState(''); const [busy, setBusy] = useState(false); const [retry, setRetry] = useState(0);
  const planned = Object.fromEntries(result.factors.map(f => [f.id, values[f.id] === '' || values[f.id] === undefined ? null : Number(values[f.id])]));
  const body = JSON.stringify({ current, scenario: planned });
  const invalid = result.factors.some(f => { const value = planned[f.id]; return value !== null && (!Number.isFinite(value) || value < f.min || value > f.max); });
  useEffect(() => {
    if (invalid) { setResponse(null); setError('Use ratings from 0 to 10, sleep from 0 to 24 hours, and working time from 0 to 168 hours.'); setBusy(false); return; }
    const controller = new AbortController(); setError(''); setBusy(true); setResponse(null);
    const timer = window.setTimeout(() => {
      api<Scenario>('/self-assessment/scenario', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body, signal: controller.signal }).then(setResponse).catch(e => { if (!controller.signal.aborted) setError(e.message); }).finally(() => { if (!controller.signal.aborted) setBusy(false); });
    }, 300);
    return () => { window.clearTimeout(timer); controller.abort(); };
  }, [body, invalid, retry]);
  function update(id: string, value: string) { const next = { ...values, [id]: value }; setValues(next); setData({ ...data, scenario: next }); }
  function reset() { setValues(original); setData({ ...data, scenario: null }); }
  function download() { if (!response) return; saveText(['My Workwell what-if exploration', '', `Current measured CBI score: ${result.burnout.score}/100 (unchanged)`, '', ...response.comparisons.map(f => `${f.label}: current ${f.current ?? 'Not provided'}, target ${f.planned ?? 'Not provided'} ${f.unit}${f.delta === null ? '' : `; difference ${f.delta > 0 ? '+' : ''}${f.delta}`}`), '', ...response.suggestions.map(s => `${s.title}\n${s.text}`), '', response.method].join('\n'), 'workwell-what-if.txt', 'text/plain;charset=utf-8'); }
  return <><div className="scenario-toolbar"><Link className="text-button back-link" to="/individual/results"><ArrowLeft size={15} />Back to my summary</Link><span>Adjust a target to see the difference</span></div><div className="scenario-notice"><span className="scenario-notice-icon"><Leaf size={21} /></span><div><strong>Your measured score stays the same.</strong><p>Targets are a space for reflection, not a prediction of future burnout.</p></div><div className="scenario-baseline"><span>Current CBI score</span><b className="baseline-score">{result.burnout.score.toFixed(1)} / 100</b></div></div><div className="scenario-grid"><section className="panel scenario-controls"><div className="panel-heading"><div><span className="section-eyebrow">01 / Set your intentions</span><h2>Choose your targets.</h2><p>Start with your current answers, or leave a target blank.</p></div><button className="icon-button" title="Reset scenario" aria-label="Reset scenario" onClick={reset}><RotateCcw size={16} /></button></div><div className="scenario-fields">{result.factors.map(f => <div className="field" key={f.id}><label htmlFor={`scenario-${f.id}`}>{f.label}</label>{f.kind === 'rating' ? <select id={`scenario-${f.id}`} value={values[f.id] ?? ''} onChange={e => update(f.id, e.target.value)}><option value="">Not provided</option>{Array.from({ length: 11 }, (_, i) => <option value={i} key={i}>{i}{i === 0 ? `: ${f.low_label}` : i === 10 ? `: ${f.high_label}` : ''}</option>)}</select> : <div className="checkin-number"><input id={`scenario-${f.id}`} type="number" step="any" min={f.min} max={f.max} value={values[f.id] ?? ''} onChange={e => update(f.id, e.target.value)} /><span>{f.unit}</span></div>}<small>{f.kind === 'rating' ? `0 = ${f.low_label}. 10 = ${f.high_label}.` : `Current: ${current[f.id] === null ? 'Not provided' : `${current[f.id]} ${f.unit}`}`}</small></div>)}</div></section>
    <div className="scenario-comparison" aria-live="polite">{error ? <ErrorBox message={error} retry={() => setRetry(n => n + 1)} /> : busy || !response ? <Loading label="Comparing your selected targets" /> : <><section className="panel"><div className="panel-heading"><div><span className="section-eyebrow">02 / See the difference</span><h2>A different balance, on your terms.</h2><p>Differences between your entries, not predicted outcomes</p></div></div><div className="table-scroll"><table><thead><tr><th>Indicator</th><th>Current</th><th>Target</th><th>Change</th></tr></thead><tbody>{response.comparisons.map(f => <tr key={f.id}><td>{f.label}<small className="table-unit">{f.unit}</small></td><td>{f.current ?? 'Not provided'}</td><td>{f.planned ?? 'Not provided'}</td><td><span className={`scenario-delta${f.delta ? ' changed' : ''}`}>{f.delta === null ? 'Not available' : `${f.delta > 0 ? '+' : ''}${f.delta}`}</span></td></tr>)}</tbody></table></div><div className="scenario-download"><button className="text-button" onClick={download}><ArrowDownToLine size={15} />Download scenario</button></div></section><details className="scenario-prompts"><summary>Make the change practical.<ArrowRight size={16} /></summary><div className="scenario-prompt-grid">{response.suggestions.map(s => <div key={s.title}><h3>{s.title}</h3><p>{s.text}</p></div>)}</div></details><details className="scenario-method"><summary>How this comparison works</summary><p>{response.method}</p></details></>}</div></div></>;
}
export default function IndividualWorkspace() {
  return <IndividualProvider><Routes><Route element={<Layout />}><Route index element={<SelfAssessment key="checkin" />} /><Route path="results" element={<ResultOnly><SelfAssessment key="results" /></ResultOnly>} /><Route path="explore" element={<ResultOnly><Explorer /></ResultOnly>} /><Route path="*" element={<Navigate to="/individual" replace />} /></Route></Routes></IndividualProvider>;
}
