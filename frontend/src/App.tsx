import { Component, lazy, Suspense, useEffect, type ReactNode } from 'react';
import { BrowserRouter, HashRouter, Link, Navigate, Route, Routes, useLocation } from 'react-router';
import { ArrowRight, ArrowUpRight, BookOpen, BriefcaseBusiness } from 'lucide-react';
import { Brand, Loading } from './ui';
import { PerspectiveHeader } from './WorkplaceShell';
import './workspace.css';
import './perspectives.css';

const HrWorkspace = lazy(() => import('./HrWorkspace'));
const IndividualWorkspace = lazy(() => import('./IndividualWorkspace'));
const ResearchLab = lazy(() => import('./ResearchLab'));
const ApplicationPerspective = lazy(() => import('./ApplicationPerspective'));
// Pages cannot rewrite deep SPA routes. Local/FastAPI serving keeps clean URLs.
const Router = import.meta.env.VITE_PAGES === 'true' ? HashRouter : BrowserRouter;

function Landing() {
  const location = useLocation();
  const old = new URLSearchParams(location.search);
  const view = old.get('view');
  const routes: Record<string, string> = { overview: '/hr', assessment: '/hr/model-assessment', batch: '/hr/import', dataset: '/hr/employees', research: '/hr/research', 'self-assessment': '/individual' };
  if (view && routes[view]) { old.delete('view'); return <Navigate to={`${routes[view]}${old.size ? `?${old}` : ''}`} replace />; }
  return <div className="perspective-site perspective-home"><PerspectiveHeader />
    <main id="main" className="perspective-wrap perspective-home-main">
      <div className="perspective-hero"><h1>Burnout and intention to leave</h1><p>See what the study found and explore ways to support people at work.</p></div>
      <div className="role-choices perspective-choices">
        <Link className="perspective-choice choice-research" to="/research">
          <span className="choice-top"><BookOpen size={25} /><ArrowUpRight size={24} /></span>
          <h2>Research perspective</h2><p>Try the models on sample records and see what changes the results.</p>
          <span className="choice-action">Explore the research <ArrowRight size={17} /></span>
        </Link>
        <Link className="perspective-choice choice-application" to="/application">
          <span className="choice-top"><BriefcaseBusiness size={25} /><ArrowUpRight size={24} /></span>
          <h2>Application perspective</h2><p>See a sample team’s results and get ideas for helping at work.</p>
          <span className="choice-action">Open the application <ArrowRight size={17} /></span>
        </Link>
      </div>
    </main>
  </div>;
}
function PageNotFound() { return <main id="main" className="not-found"><Brand /><h1>That page isn’t here.</h1><p>Choose a workspace to find your way back.</p><Link className="button primary" to="/">Choose a workspace<ArrowRight size={16} /></Link></main>; }
function ScrollAndTitle() { const { pathname } = useLocation(); useEffect(() => { window.scrollTo({ top: 0, behavior: 'instant' }); document.title = pathname.startsWith('/hr') ? 'Workwell | HR workspace' : pathname.startsWith('/individual') ? 'Workwell | Your wellbeing' : pathname === '/research' ? 'Workwell | Research lab' : pathname === '/application' ? 'Workwell | Workplace support' : 'Workwell | Choose your perspective'; }, [pathname]); return null; }
class ErrorBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() { return { failed: true }; }
  render() { return this.state.failed ? <main className="not-found"><h1>This view could not be displayed.</h1><p>Reload the app to start a fresh workspace.</p><a className="button primary" href={import.meta.env.BASE_URL}>Return to Workwell</a></main> : this.props.children; }
}
export default function App() {
  return <ErrorBoundary><Router><ScrollAndTitle /><a href="#main" className="skip-link" onClick={event => { event.preventDefault(); const main = document.getElementById('main'); if (main) { main.tabIndex = -1; main.focus(); main.scrollIntoView(); } }}>Skip to content</a><Suspense fallback={<main id="main" className="shell"><Loading /></main>}><Routes><Route path="/" element={<Landing />} /><Route path="/research" element={<ResearchLab />} /><Route path="/application" element={<ApplicationPerspective />} /><Route path="/hr/*" element={<HrWorkspace />} /><Route path="/individual/*" element={<IndividualWorkspace />} /><Route path="*" element={<PageNotFound />} /></Routes></Suspense></Router></ErrorBoundary>;
}
