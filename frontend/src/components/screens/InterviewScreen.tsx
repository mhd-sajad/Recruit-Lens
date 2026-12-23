import React, { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Printer } from "lucide-react";
import { useAuth } from "../../context/AuthContext";
import { api } from "../../lib/api";
import { moment, RECOMMENDATIONS, type Recommendation } from "../../lib/labels";
import { useAction, useCandidate } from "../../lib/queries";
import { Link, type Route } from "../../lib/router";
import type { EvaluationDetailResponse } from "../../types/api";
import { Button } from "../common/Button";
import { Page, Section } from "../common/Page";
import { Loaded } from "../common/StateViews";

const RATINGS = [
  ["overall", "Overall"],
  ["technical", "Skills for the job"],
  ["communication", "Communication"],
] as const;
const MAX_NOTES = 10000;

interface Draft {
  answers: Record<string, string>;
  interviewer: string;
  overall: number;
  technical: number;
  communication: number;
  recommendation: Recommendation | "";
  strengths: string;
  concerns: string;
}

const Interview: React.FC<{ candidate: EvaluationDetailResponse }> = ({ candidate: c }) => {
  const { user } = useAuth();
  const key = `interview-${c.id}`;
  const empty: Draft = {
    answers: {},
    interviewer: user?.full_name ?? "",
    overall: 0,
    technical: 0,
    communication: 0,
    recommendation: "",
    strengths: "",
    concerns: "",
  };
  // Typed during a live interview, so a reload must not lose it. Gone when the tab closes.
  const [draft, setDraft] = useState<Draft>(() => {
    const saved = sessionStorage.getItem(key);
    return saved ? { ...empty, ...(JSON.parse(saved) as Draft) } : empty;
  });
  const change = (part: Partial<Draft>) => {
    const next = { ...draft, ...part };
    setDraft(next);
    sessionStorage.setItem(key, JSON.stringify(next));
  };
  const feedback = useQuery({ queryKey: ["feedback", c.id], queryFn: () => api.feedback(c.id) });
  // The draft keeps answers to questions that were rewritten since, so nothing typed disappears.
  const notes = Object.entries(draft.answers)
    .filter(([, answer]) => answer.trim())
    .map(([question, answer]) => `${question}\n${answer.trim()}`)
    .join("\n\n");
  const save = useAction(
    () =>
      api.saveFeedback(c.id, {
        interviewer_name: draft.interviewer.trim(),
        overall_score: draft.overall,
        technical_rating: draft.technical,
        communication_rating: draft.communication,
        recommendation: draft.recommendation as Recommendation,
        strengths: draft.strengths,
        concerns: draft.concerns,
        notes,
      }),
    {
      refresh: [["feedback", c.id]],
      done: "Feedback saved",
      onDone: () => {
        sessionStorage.removeItem(key);
        setDraft(empty);
      },
    }
  );
  const passage = (id: string | null) => c.passages.find((p) => p.id === id);

  return (
    <div className="grid items-start gap-6 xl:grid-cols-[minmax(0,1fr)_22rem]">
      <div className="space-y-6">
        <Section title="Questions">
          <ol className="space-y-6">
            {c.questions.map((q, i) => (
              <li key={q.question} className="text-sm">
                <p className="font-medium" id={`question-${i}`}>
                  {i + 1}. {q.question}
                </p>
                <p className="mt-1 text-muted">
                  {q.about}: {q.why}
                </p>
                {passage(q.citation) && (
                  <blockquote className="mt-2 border-l-2 pl-3 text-muted">“{passage(q.citation)!.text}”</blockquote>
                )}
                <textarea
                  rows={3}
                  aria-labelledby={`question-${i}`}
                  className="field mt-2"
                  placeholder="Answer and notes"
                  value={draft.answers[q.question] ?? ""}
                  onChange={(e) => change({ answers: { ...draft.answers, [q.question]: e.target.value } })}
                />
              </li>
            ))}
          </ol>
          {!c.questions.length && <p className="text-sm text-muted">There are no questions for this candidate yet.</p>}
        </Section>
        {!!feedback.data?.length && (
          <Section title="Saved feedback">
            <ul className="divide-y text-sm">
              {feedback.data.map((f) => (
                <li key={f.id} className="space-y-1 py-4 first:pt-0 last:pb-0">
                  <p className="flex flex-wrap justify-between gap-2">
                    <span className="font-medium">
                      {f.interviewer_name}: {RECOMMENDATIONS[f.recommendation as Recommendation]}, {f.overall_score} of 5
                    </span>
                    <time className="text-muted">{moment(f.created_at)}</time>
                  </p>
                  {f.strengths && <p>Strengths: {f.strengths}</p>}
                  {f.concerns && <p>Concerns: {f.concerns}</p>}
                  {f.notes && <p className="whitespace-pre-wrap text-muted">{f.notes}</p>}
                </li>
              ))}
            </ul>
          </Section>
        )}
      </div>
      <form
        className="no-print"
        onSubmit={(e) => {
          e.preventDefault();
          save.mutate(undefined);
        }}
      >
        <Section title="Your feedback">
          <div className="space-y-4">
            <label className="label">
              Interviewer
              <input
                required
                minLength={2}
                maxLength={255}
                className="field mt-1 font-normal"
                value={draft.interviewer}
                onChange={(e) => change({ interviewer: e.target.value })}
              />
            </label>
            {RATINGS.map(([field, label]) => (
              <fieldset key={field}>
                <legend className="label">{label}</legend>
                <div className="flex gap-1.5">
                  {[1, 2, 3, 4, 5].map((n) => (
                    <label
                      key={n}
                      className="flex h-9 flex-1 items-center justify-center rounded-lg border border-field text-sm has-checked:border-transparent has-checked:bg-blue-600 has-checked:text-white has-focus-visible:outline-2 has-focus-visible:outline-accent"
                    >
                      <input
                        type="radio"
                        required
                        name={field}
                        className="sr-only"
                        checked={draft[field] === n}
                        onChange={() => change({ [field]: n })}
                      />
                      {n}
                    </label>
                  ))}
                </div>
              </fieldset>
            ))}
            <p className="text-sm text-muted">1 is poor, 5 is excellent.</p>
            <label className="label">
              Would you hire this person?
              <select
                required
                className="field mt-1 font-normal"
                value={draft.recommendation}
                onChange={(e) => change({ recommendation: e.target.value as Recommendation })}
              >
                <option value="" disabled>
                  Choose
                </option>
                {Object.entries(RECOMMENDATIONS).map(([value, name]) => (
                  <option key={value} value={value}>
                    {name}
                  </option>
                ))}
              </select>
            </label>
            {(["strengths", "concerns"] as const).map((field) => (
              <label key={field} className="label capitalize">
                {field}
                <textarea
                  rows={2}
                  maxLength={3000}
                  className="field mt-1 font-normal normal-case"
                  value={draft[field]}
                  onChange={(e) => change({ [field]: e.target.value })}
                />
              </label>
            ))}
            {notes.length > MAX_NOTES && (
              <p role="alert" className="text-sm text-bad">
                Your answers are {notes.length - MAX_NOTES} characters too long to save.
              </p>
            )}
            <Button type="submit" className="w-full" busy={save.isPending} disabled={notes.length > MAX_NOTES}>
              Save feedback
            </Button>
          </div>
        </Section>
      </form>
    </div>
  );
};

export const InterviewScreen: React.FC<{ route: Route }> = ({ route }) => (
  <Loaded query={useCandidate(route.candidateId)} what="candidate">
    {(c) => (
      <Page
        title={`Interview with ${c.candidate_name}`}
        text={
          <>
            {c.job_title}.{" "}
            <Link href={`/jobs/${c.job_id}/candidates/${c.id}`} className="link">
              Back to candidate
            </Link>
          </>
        }
        actions={
          <Button variant="secondary" icon={<Printer size={16} aria-hidden />} onClick={() => window.print()}>
            Print
          </Button>
        }
      >
        <Interview key={c.id} candidate={c} />
      </Page>
    )}
  </Loaded>
);
