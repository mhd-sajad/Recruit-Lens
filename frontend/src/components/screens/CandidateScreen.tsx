import React, { useState } from "react";
import { Download, ExternalLink, MessagesSquare, Sparkles, Trash2 } from "lucide-react";
import { useAuth } from "../../context/AuthContext";
import { api, download, errorText } from "../../lib/api";
import {
  EMAIL_TYPES,
  KIND_NAMES,
  moment,
  STAGES,
  stageAction,
  stageName,
  years,
  type EmailType,
  type Kind,
} from "../../lib/labels";
import { useAction, useCandidate } from "../../lib/queries";
import { Link, navigate, type Route } from "../../lib/router";
import type { EvaluationDetailResponse, RequirementResult } from "../../types/api";
import { Ask } from "../candidate/Ask";
import { Cited, placeOf, Quote, ResumeText, type Place } from "../candidate/Quote";
import { useStageMove } from "../candidate/StageMove";
import { WhatIf } from "../candidate/WhatIf";
import { Button, ButtonLink } from "../common/Button";
import { Confirm } from "../common/Confirm";
import { Pill, ResultPill, Score, StatusMark } from "../common/Marks";
import { Page, Section } from "../common/Page";
import { Loaded, Notice } from "../common/StateViews";
import { useToast } from "../common/Toast";

const Checklist: React.FC<{ requirements: RequirementResult[]; onOpen: (place: Place) => void }> = ({
  requirements,
  onOpen,
}) => (
  <div className="space-y-6">
    {(Object.keys(KIND_NAMES) as Kind[]).map((kind) => {
      const items = requirements.filter((r) => r.kind === kind);
      return (
        items.length > 0 && (
          <section key={kind}>
            <h3 className="mb-2 font-semibold">{KIND_NAMES[kind]}</h3>
            <ul className="card divide-y">
              {items.map((r) => (
                <li key={r.name} className="grid items-start gap-x-4 gap-y-2 p-4 sm:grid-cols-[7rem_1fr_auto]">
                  <StatusMark status={r.status} />
                  <div className="min-w-0 space-y-2">
                    <p className="text-sm">
                      <span className="font-medium">{r.name}</span>
                      {r.detail !== "Found" && <span className="block text-muted">{r.detail}</span>}
                    </p>
                    {r.evidence.map((e) => (
                      <Quote key={`${e.start}-${e.end}`} place={placeOf(e)} section={e.section} onOpen={onOpen} />
                    ))}
                  </div>
                  <span className="text-sm text-muted tabular-nums">
                    {r.points} of {r.max_points} points
                  </span>
                </li>
              ))}
            </ul>
          </section>
        )
      );
    })}
  </div>
);

const History: React.FC<{ candidate: EvaluationDetailResponse }> = ({ candidate }) => {
  const [note, setNote] = useState("");
  const add = useAction((text: string) => api.addNote(candidate.id, text), {
    refresh: [["candidate", candidate.id]],
    onDone: () => setNote(""),
  });
  return (
    <div className="space-y-5">
      <form
        className="space-y-2"
        onSubmit={(e) => {
          e.preventDefault();
          add.mutate(note.trim());
        }}
      >
        <label className="label">
          Add a note
          <textarea
            rows={2}
            maxLength={2000}
            className="field mt-1 font-normal"
            value={note}
            onChange={(e) => setNote(e.target.value)}
          />
        </label>
        <Button type="submit" variant="secondary" busy={add.isPending} disabled={!note.trim()}>
          Save note
        </Button>
      </form>
      {candidate.history.length === 0 ? (
        <p className="text-sm text-muted">No decisions or notes yet.</p>
      ) : (
        <ol className="card divide-y text-sm">
          {candidate.history.map((h) => (
            <li key={h.created_at} className="p-4">
              <p className="flex flex-wrap justify-between gap-2">
                <span className="font-medium">
                  {h.from_stage === h.to_stage ? "Note" : `${stageName(h.from_stage)} to ${stageName(h.to_stage)}`}
                </span>
                <time className="text-muted">{moment(h.created_at)}</time>
              </p>
              {h.notes && <p className="mt-1 whitespace-pre-wrap">{h.notes}</p>}
            </li>
          ))}
        </ol>
      )}
    </div>
  );
};

const Actions: React.FC<{ candidate: EvaluationDetailResponse }> = ({ candidate: c }) => {
  const { isBlind } = useAuth();
  const { ask, dialog } = useStageMove();
  const { showToast } = useToast();
  const [erasing, setErasing] = useState(false);
  const email = useAction((email_type: EmailType) => api.createEmail({ evaluation_id: c.id, email_type }), {
    refresh: [["emails"]],
    onDone: (created) => navigate(`/emails?id=${created.id}`),
  });
  const erase = useAction(() => api.deleteCandidate(c.id), {
    done: "Candidate erased",
    onDone: () => navigate(`/jobs/${c.job_id}/candidates`, { replace: true }),
    refresh: [["candidates"], ["jobs"], ["emails"]],
  });

  return (
    <>
      <Section title="Decision" aside={<Pill tone="info">{stageName(c.stage)}</Pill>}>
        <div className="flex flex-wrap gap-2">
          {STAGES.filter((s) => c.next_stages.includes(s)).map((to, i) => (
            <Button
              key={to}
              variant={i === 0 && to !== "rejected" && to !== "screened" ? "primary" : "secondary"}
              onClick={() => ask({ id: c.id, name: c.candidate_name, to })}
            >
              {stageAction(to)}
            </Button>
          ))}
          {!c.next_stages.length && <p className="text-sm text-muted">This is the last stage.</p>}
        </div>
      </Section>
      <Section title="Write an email">
        {isBlind ? (
          <p className="text-sm text-muted">Turn off blind review in Settings to write to this person.</p>
        ) : (
          <div className="flex flex-wrap gap-2">
            {(Object.keys(EMAIL_TYPES) as EmailType[]).map((t) => (
              <Button key={t} variant="secondary" disabled={email.isPending} onClick={() => email.mutate(t)}>
                {EMAIL_TYPES[t]}
              </Button>
            ))}
          </div>
        )}
      </Section>
      <Section title="Personal data">
        <div className="flex flex-wrap gap-2">
          <Button
            variant="secondary"
            icon={<Download size={16} aria-hidden />}
            onClick={() => download(`evaluations/${c.id}/export`).catch((e) => showToast(errorText(e), "error"))}
          >
            Export
          </Button>
          <Button variant="secondary" icon={<Trash2 size={16} aria-hidden />} onClick={() => setErasing(true)}>
            Erase candidate
          </Button>
        </div>
      </Section>
      {dialog}
      {erasing && (
        <Confirm
          danger
          title={`Erase ${c.candidate_name}?`}
          text="This erases the resume file, the result, notes, interview feedback and emails. It cannot be undone."
          action="Erase"
          onConfirm={() => erase.mutateAsync(undefined)}
          onClose={() => setErasing(false)}
        />
      )}
    </>
  );
};

const TABS = {
  checklist: "Checklist",
  questions: "Questions",
  whatif: "What-if",
  resume: "Resume",
  history: "Notes and history",
};
type Tab = keyof typeof TABS;

const Candidate: React.FC<{ candidate: EvaluationDetailResponse }> = ({ candidate: c }) => {
  const { canEdit } = useAuth();
  const { showToast } = useToast();
  const [tab, setTab] = useState<Tab>("checklist");
  const [place, setPlace] = useState<Place | null>(null);
  const open = (target: Place) => {
    setPlace(target);
    setTab("resume");
  };
  const openPassage = (id: string) => {
    const passage = c.passages.find((p) => p.id === id);
    if (passage) open(placeOf(passage));
  };
  const write = useAction(() => api.write(c.id), {
    refresh: [["candidate", c.id]],
    onDone: ({ source }) =>
      showToast(
        source === "llm" ? "Summary and questions written" : "AI is not available, so the standard text was kept",
        source === "llm" ? "success" : "info"
      ),
  });
  const tabs = Object.keys(TABS) as Tab[];

  return (
    <div className="grid items-start gap-6 xl:grid-cols-[minmax(0,1fr)_20rem]">
      <div className="min-w-0 space-y-6">
        {c.warnings.map((w) => (
          <Notice key={w}>{w}</Notice>
        ))}
        {c.screening ? (
          <Section
            title="Summary"
            aside={
              canEdit && (
                <Button
                  variant="secondary"
                  icon={<Sparkles size={16} aria-hidden />}
                  busy={write.isPending}
                  onClick={() => write.mutate(undefined)}
                >
                  {write.isPending ? "Writing" : c.summary_source === "llm" ? "Write again" : "Write with AI"}
                </Button>
              )
            }
          >
            {write.isPending && (
              <p role="status" className="mb-3 text-sm text-muted">
                This can take a minute or two. You can keep reading meanwhile.
              </p>
            )}
            <ul className="space-y-2 text-sm">
              {c.summary.map((s) => (
                <li key={s.text}>
                  <Cited text={s.text} citations={s.citations} passages={c.passages} onOpen={openPassage} />
                </li>
              ))}
            </ul>
          </Section>
        ) : (
          <Notice>This result comes from an older version. It is worked out again when the app checks resumes.</Notice>
        )}

        <div>
          <div role="tablist" aria-label="Candidate details" className="mb-5 flex gap-1 overflow-x-auto border-b">
            {tabs.map((t, i) => (
              <button
                key={t}
                type="button"
                role="tab"
                id={`tab-${t}`}
                aria-selected={tab === t}
                aria-controls="tab-panel"
                tabIndex={tab === t ? 0 : -1}
                onClick={() => setTab(t)}
                onKeyDown={(e) => {
                  const step = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
                  if (!step) return;
                  const next = tabs[(i + step + tabs.length) % tabs.length]!;
                  setTab(next);
                  document.getElementById(`tab-${next}`)?.focus();
                }}
                className={`border-b-2 px-3 py-2 text-sm font-medium whitespace-nowrap ${
                  tab === t ? "border-accent text-accent" : "border-transparent text-muted hover:text-ink"
                }`}
              >
                {TABS[t]}
              </button>
            ))}
          </div>
          <div role="tabpanel" id="tab-panel" aria-labelledby={`tab-${tab}`}>
            {tab === "checklist" && c.screening && (
              <Checklist requirements={c.screening.requirements} onOpen={open} />
            )}
            {tab === "questions" && (
              <ol className="card divide-y">
                {c.questions.map((q) => (
                  <li key={q.question} className="p-4 text-sm">
                    <p className="font-medium">
                      <Cited text={q.question} citations={[q.citation]} passages={c.passages} onOpen={openPassage} />
                    </p>
                    <p className="mt-1 text-muted">
                      {q.about}: {q.why}
                    </p>
                  </li>
                ))}
                {!c.questions.length && <li className="p-4 text-sm text-muted">No questions yet.</li>}
              </ol>
            )}
            {tab === "whatif" && c.screening && <WhatIf id={c.id} screening={c.screening} />}
            {tab === "resume" && <ResumeText text={c.raw_text} place={place} />}
            {tab === "history" && <History candidate={c} />}
          </div>
        </div>
      </div>
      <aside className="space-y-6" aria-label="Actions">
        {canEdit && <Actions candidate={c} />}
        <Ask id={c.id} passages={c.passages} onOpen={open} />
      </aside>
    </div>
  );
};

export const CandidateScreen: React.FC<{ route: Route }> = ({ route }) => (
  <Loaded query={useCandidate(route.candidateId)} what="candidate">
    {(c) => (
      <Page
        title={c.candidate_name}
        text={
          <>
            <p>
              {c.candidate_title && `${c.candidate_title} · `}for{" "}
              <Link href={`/jobs/${c.job_id}`} className="link">
                {c.job_title}
              </Link>
            </p>
            <p>{[c.candidate_email, c.candidate_phone].filter(Boolean).join(" · ")}</p>
            <div className="mt-3 flex flex-wrap items-center gap-3 text-ink">
              <Score score={c.total_score} className="text-3xl" />
              <span className="text-muted">of 100</span>
              <ResultPill result={c.tier} />
              {c.screening && (
                <span>
                  {c.screening.reason}. Experience: {years(c.screening.years).toLowerCase()}.
                </span>
              )}
            </div>
          </>
        }
        actions={
          <>
            {c.download_url && (
              <a
                href={c.download_url}
                target="_blank"
                rel="noreferrer"
                className="inline-flex min-h-9 items-center gap-2 rounded-lg border border-field bg-surface px-3.5 text-sm font-medium hover:bg-subtle"
              >
                <ExternalLink size={16} aria-hidden /> Original file
              </a>
            )}
            <ButtonLink
              variant="secondary"
              href={`/jobs/${c.job_id}/candidates/${c.id}/interview`}
              icon={<MessagesSquare size={16} aria-hidden />}
            >
              Interview page
            </ButtonLink>
          </>
        }
      >
        <Candidate key={c.id} candidate={c} />
      </Page>
    )}
  </Loaded>
);
