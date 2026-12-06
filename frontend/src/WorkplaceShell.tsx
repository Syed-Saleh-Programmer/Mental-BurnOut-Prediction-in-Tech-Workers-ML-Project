import type { ReactNode } from 'react';
import { NavLink } from 'react-router';
import { BookOpen, BriefcaseBusiness } from 'lucide-react';
import { Brand } from './ui';
import { percent } from './api';
import type { Outcome, SampleValue } from './workplaceTypes';

export const outcomes = { burnout: 'Burnout', intention: 'Intention to leave' } as const;
export const metricNames: Record<string, string> = {
  mae: 'Mean absolute error', rmse: 'Root mean squared error', r2: 'R²', average_precision: 'Average precision',
  roc_auc: 'ROC-AUC', brier: 'Brier score', f1: 'F1 score',
};
export const familyNames: Record<string, string> = {
  linear: 'Logistic regression', catboost: 'CatBoost', ebm: 'Explainable Boosting Machine',
  random_forest: 'Random Forest', hist_gradient_boosting: 'Histogram Gradient Boosting',
};

export function score(value: number, outcome: Outcome, digits = 2) {
  return outcome === 'intention' ? percent(value, 1) : value.toFixed(digits);
}

export function signed(value: number, digits = 4) {
  const magnitude = Math.abs(value).toFixed(digits);
  if (Number(magnitude) === 0) return magnitude;
  return `${value < 0 ? '−' : '+'}${magnitude}`;
}

export function displayValue(value: SampleValue) {
  return typeof value === 'number' ? new Intl.NumberFormat('en-US', { maximumFractionDigits: 3 }).format(value) : value;
}

export function PerspectiveHeader() {
  return <header className="perspective-header"><div className="perspective-wrap perspective-header-inner">
    <Brand />
    <nav aria-label="Perspectives">
      <NavLink to="/research"><BookOpen size={16} />Research</NavLink>
      <NavLink to="/application"><BriefcaseBusiness size={16} />Application</NavLink>
    </nav>
  </div></header>;
}

export function PerspectivePage({ title, description, children }: { title: string; description: string; children: ReactNode }) {
  return <div className="perspective-site">
    <PerspectiveHeader />
    <main id="main" className="perspective-wrap perspective-main">
      <div className="perspective-intro"><h1>{title}</h1><p>{description}</p></div>
      {children}
    </main>
  </div>;
}
