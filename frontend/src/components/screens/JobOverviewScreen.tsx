import React, { useState } from "react";
import { Download, Pencil, UserPlus } from "lucide-react";
import { useAuth } from "../../context/AuthContext";
import { api, download, errorText } from "../../lib/api";
import { day, EDUCATION, plural, RESULTS, stageName, STAGES } from "../../lib/labels";
import { useAction, useCandidates, useJob, useResumes } from "../../lib/queries";
import { Link, type Route } from "../../lib/router";
import type { JobResponse, ResumeResponse } from "../../types/api";
import { Button, ButtonLink } from "../common/Button";
import { Confirm } from "../common/Confirm";
import { Bar, Pill, ResultPill, Score } from "../common/Marks";
import { Page, Section } from "../common/Page";
import { Empty, Loaded, Notice } from "../common/StateViews";
import { useToast } from "../common/Toast";

export const ExportButtons: React.FC<{ jobId: string }> = ({ jobId }) => {
  const { showToast } = useToast();
  const save = (kind: "csv" | "pdf") =>
    download(`evaluations/job/${jobId}/export/${kind}`).catch((e) => showToast(errorText(e), "error"));
  const icon = <Download size={16} aria-hidden />;
  return (
    <>
      <Button variant="secondary" icon={icon} onClick={() => void save("csv")}>
        All as CSV
      </Button>
      <Button variant="secondary" icon={icon} onClick={() => void save("pdf")}>
        Shortlist as PDF
      </Button>
    </>
  );
};

/** Files that could not be read have no result, so this is the only place they show up. */
const ProblemFiles: React.FC<{ resumes: ResumeResponse[] }> = ({ resumes }) => {
  const { canEdit } = useAuth();
  const [removing, setRemoving] = useState<ResumeResponse | null>(null);
  const remove = useAction((id: string) => api.deleteResume(id), {
    refresh: [["resumes"], ["jobs"], ["candidates"]],
    done: "File erased",
  });
  const problems = resumes.filter((r) => r.status === "error");
  if (!problems.length) return null;
  return (
    <Section title="Files that could not be read">
      <ul className="divide-y text-sm">
        {problems.map((r) => (
          <li key={r.id} className="flex flex-wrap items-center gap-3 py-2">
            <span className="min-w-0 flex-1 truncate font-medium">{r.filename}</span>
            {r.signed_url && (
              <a href={r.signed_url} target="_blank" rel="noreferrer" className="link">
                Open file
              </a>
            )}
            {canEdit && (
              <Button variant="ghost" onClick={() => setRemoving(r)}>
                Erase
              </Button>
            )}
          </li>
        ))}
      </ul>
      {removing && (
        <Confirm
          danger
          title="Erase this file?"
          text={`${removing.filename} will be erased from this job. It cannot be undone.`}
          action="Erase"
          onConfirm={() => remove.mutateAsync(removing.id)}
          onClose={() => setRemoving(null)}
        />
      )}
    </Section>
  );
};

const Overview: React.FC<{ job: JobResponse }> = ({ job }) => {
  const { canEdit } = useAuth();
  const candidates = useCandidates(job.id).data ?? [];
  const resumes = useResumes(job.id).data ?? [];
  const check = useAction(() => api.screenJob(job.id), { refresh: [["jobs"]] });
  const { must_have_skills, nice_to_have_skills, min_years_experience, min_education_rank } = job.requirements_json;
  const checked = Object.values(job.result_counts).reduce((a, b) => a + b, 0);
  const unchecked = job.applicants_count - checked - job.unreadable_count;

  if (!job.applicants_count) {
    return (
      <Empty title="No candidates yet" text="Add resumes to see how they match this job.">
        {canEdit && <ButtonLink href={`/jobs/${job.id}/candidates/add`}>Add candidates</ButtonLink>}
      </Empty>
    );
  }
  return (
    <>
      {unchecked > 0 && !job.active_task_id && (
        <Notice>
          <span className="mr-3">{plural(unchecked, "resume has", "resumes have")} not been checked.</span>
          {canEdit && (
            <button type="button" className="underline" onClick={() => check.mutate(undefined)}>
              Check now
            </button>
          )}
        </Notice>
      )}
      <div className="grid gap-6 lg:grid-cols-2">
        <Section title="Results">
          <div className="space-y-3">
            {RESULTS.map((r) => (
              <Bar key={r} label={<ResultPill result={r} />} value={job.result_counts[r] ?? 0} max={checked} />
            ))}
          </div>
        </Section>
        <Section title="Pipeline" aside={<Link className="link text-sm" href={`/jobs/${job.id}/pipeline`}>Open board</Link>}>
          <div className="space-y-3">
            {STAGES.filter((s) => job.stage_counts[s]).map((s) => (
              <Bar key={s} label={stageName(s)} value={job.stage_counts[s]!} max={checked} />
            ))}
          </div>
        </Section>
        <Section
          title="Highest scores"
          aside={<Link className="link text-sm" href={`/jobs/${job.id}/candidates`}>See all</Link>}
        >
          <ol className="divide-y">
            {candidates.slice(0, 5).map((c) => (
              <li key={c.id} className="flex items-center gap-3 py-2.5 text-sm">
                <Score score={c.total_score} className="w-8 text-lg" />
                <Link href={`/jobs/${job.id}/candidates/${c.id}`} className="link min-w-0 flex-1 truncate">
                  {c.candidate_name}
                </Link>
                <ResultPill result={c.tier} />
              </li>
            ))}
          </ol>
        </Section>
        <Section title="What this job asks for">
          <dl className="space-y-3 text-sm">
            {(
              [
                ["Must have", must_have_skills],
                ["Nice to have", nice_to_have_skills],
              ] as const
            ).map(
              ([label, skills]) =>
                skills.length > 0 && (
                  <div key={label}>
                    <dt className="mb-1.5 text-muted">{label}</dt>
                    <dd className="flex flex-wrap gap-1.5">
                      {skills.map((s) => (
                        <Pill key={s}>{s}</Pill>
                      ))}
                    </dd>
                  </div>
                )
            )}
            {min_years_experience > 0 && (
              <div>
                <dt className="text-muted">Experience</dt>
                <dd>At least {plural(min_years_experience, "year")}</dd>
              </div>
            )}
            {min_education_rank > 0 && (
              <div>
                <dt className="text-muted">Education</dt>
                <dd>{EDUCATION[min_education_rank]} or higher</dd>
              </div>
            )}
          </dl>
        </Section>
      </div>
      <ProblemFiles resumes={resumes} />
    </>
  );
};

export const JobOverviewScreen: React.FC<{ route: Route }> = ({ route }) => {
  const { canEdit } = useAuth();
  return (
    <Loaded query={useJob(route.jobId)} what="job">
      {(job) => (
        <Page
          title={job.title}
          text={`${job.department ? `${job.department} · ` : ""}Created ${day(job.created_at)}${job.status === "closed" ? " · Closed" : ""}`}
          actions={
            <>
              {job.applicants_count > 0 && <ExportButtons jobId={job.id} />}
              {canEdit && (
                <>
                  <ButtonLink variant="secondary" href={`/jobs/${job.id}/edit`} icon={<Pencil size={15} aria-hidden />}>
                    Edit job
                  </ButtonLink>
                  <ButtonLink href={`/jobs/${job.id}/candidates/add`} icon={<UserPlus size={16} aria-hidden />}>
                    Add candidates
                  </ButtonLink>
                </>
              )}
            </>
          }
        >
          <Overview job={job} />
        </Page>
      )}
    </Loaded>
  );
};
