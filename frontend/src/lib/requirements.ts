import type { JobRequirements, RequirementsEdit } from "../types/api";

/** What the recruiter edits. Importance only matters relative to the other items. */
export interface Requirements {
  must: { name: string; importance: number }[];
  nice: string[];
  years: number;
  education: number;
}

export const NO_REQUIREMENTS: Requirements = { must: [], nice: [], years: 0, education: 0 };

export function toForm(
  read: Pick<JobRequirements, "must_have_skills" | "nice_to_have_skills" | "min_education_rank"> & {
    min_years_experience: number | null;
  },
  weights: Record<string, number> = {}
): Requirements {
  const names = read.must_have_skills;
  const known = names.flatMap((n) => weights[n] ?? []);
  const largest = Math.max(...known, 0);
  const average = known.reduce((a, b) => a + b, 0) / (known.length || 1);
  // An average item sits in the middle of the slider, unless the largest would not fit.
  const scale = Math.min(5 / average, 10 / largest);
  return {
    must: names.map((name) => ({
      name,
      importance: largest ? (weights[name] ?? average) * scale : 5,
    })),
    nice: read.nice_to_have_skills,
    years: read.min_years_experience ?? 0,
    education: read.min_education_rank,
  };
}

export function fromForm(form: Requirements): { requirements: RequirementsEdit; weights: Record<string, number> } {
  const total = form.must.reduce((sum, m) => sum + m.importance, 0) || 1;
  return {
    requirements: {
      must_have_skills: form.must.map((m) => m.name),
      nice_to_have_skills: form.nice,
      min_years_experience: form.years,
      min_education_rank: form.education,
    },
    weights: Object.fromEntries(form.must.map((m) => [m.name, Number((m.importance / total).toFixed(4))])),
  };
}
