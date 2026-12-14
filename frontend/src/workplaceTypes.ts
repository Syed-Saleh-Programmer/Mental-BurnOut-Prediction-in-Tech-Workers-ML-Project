export type Outcome = 'burnout' | 'intention';
export type SampleValue = number | string;

export interface ResearchModel {
  id: string;
  task: Outcome;
  family: string;
  variant: string;
  reference: string | null;
  preferred: boolean;
  test_n: number;
  features: number;
  threshold: number | null;
  metrics: Record<string, number>;
}

export interface Catalog {
  study: { n: number; test_n: number; model_n: number; preferred: Record<Outcome, string>; factor_labels: Record<string, string> };
  models: ResearchModel[];
  samples: { id: string; label: string; work_mode: string; burnout: number; intention: boolean }[];
  cohorts: { id: string; label: string; n: number }[];
  guidance: { configured: boolean; models: string[] };
}

export interface SampleFactor {
  id: string;
  label: string;
  observed: SampleValue;
  reference: SampleValue;
  estimate: number;
  delta: number;
  curve: [SampleValue, number][];
}

export interface ModelExample {
  model: string;
  sample: string;
  value: number;
  factors: SampleFactor[];
}

export interface FactorComparison {
  factor: string;
  task: Outcome;
  family: string;
  primary_metric: string;
  with_factor: number;
  without_factor: number;
  with_minus_without: number;
  lower_95: number;
  upper_95: number;
}

export interface StudyEvidence {
  followup: FactorComparison[];
  burnout: { family: string; estimate: number; lower_95: number; upper_95: number }[];
  protective: { model: string; task: Outcome; feature: string; direction: string; importance_mean: number; protective_status: string }[];
  interactions: { model: string; task: Outcome; first_factor: string; second_factor: string; interaction_contrast: number | null; scale: string }[];
  actions: { condition: string; proposed_action: string; external_evidence: string }[];
}

export interface CohortSignal {
  id: string;
  label: string;
  mean: number;
  reference: number;
  burnout_delta: number | null;
  intention_delta: number | null;
}

export interface WorkplaceCohort {
  id: string;
  label: string;
  n: number;
  predictions: Record<string, number>;
  signals: CohortSignal[];
}

export interface WorkplacePlan {
  cohort: string;
  source: 'study' | 'groq';
  status: 'generated' | 'not_configured' | 'provider_unavailable';
  model: string | null;
  actions: { topic: string; title: string; action: string; check: string; evidence: {
    factor: string;
    sample_mean: number;
    training_reference: number;
  } }[];
}
