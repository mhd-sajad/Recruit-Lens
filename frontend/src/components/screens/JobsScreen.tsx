import React, { useState } from "react";
import { Loader2, Plus } from "lucide-react";
import { useAuth } from "../../context/AuthContext";
import { day, plural, RESULTS } from "../../lib/labels";
import { useJobs } from "../../lib/queries";
import { Link } from "../../lib/router";
import type { JobResponse } from "../../types/api";
import { ButtonLink } from "../common/Button";
import { Pill, ResultPill } from "../common/Marks";
import { Page } from "../common/Page";
import { Empty, Loaded } from "../common/StateViews";

const JobCard: React.FC<{ job: JobResponse }> = ({ job }) => (
  <li className="card relative flex flex-col gap-3 p-5 hover:border-field">
    <div className="flex items-start justify-between gap-3">
      <h2 className="text-lg font-semibold">
        {/* The whole card is clickable, while the link itself keeps a short name. */}
        <Link href={`/jobs/${job.id}`} className="after:absolute after:inset-0">
          {job.title}
        </Link>
      </h2>
      {job.status === "closed" && <Pill>Closed</Pill>}
    </div>
    <p className="text-sm text-muted">
      {job.department && `${job.department} · `}Created {day(job.created_at)}
    </p>
    <div className="mt-auto flex flex-wrap items-center gap-2 text-sm">
      <span className="mr-1 font-medium">{plural(job.applicants_count, "candidate")}</span>
      {RESULTS.filter((r) => job.result_counts[r]).map((r) => (
        <span key={r} className="inline-flex items-center gap-1.5">
          <ResultPill result={r} />
          <span className="tabular-nums">{job.result_counts[r]}</span>
        </span>
      ))}
      {job.active_task_id && (
        <span className="inline-flex items-center gap-1.5 text-muted">
          <Loader2 size={15} className="animate-spin" aria-hidden /> Checking resumes
        </span>
      )}
    </div>
  </li>
);

export const JobsScreen: React.FC = () => {
  const { canEdit } = useAuth();
  const jobs = useJobs();
  const [showClosed, setShowClosed] = useState(false);
  const closed = jobs.data?.filter((j) => j.status === "closed").length ?? 0;
  const create = canEdit && (
    <ButtonLink href="/jobs/new" icon={<Plus size={17} aria-hidden />}>
      Create job
    </ButtonLink>
  );

  return (
    <Page title="Jobs" actions={create}>
      <Loaded query={jobs}>
        {(all) => {
          const shown = all.filter((j) => showClosed || j.status !== "closed");
          return (
            <>
              {closed > 0 && (
                <label className="flex w-fit items-center gap-2 text-sm">
                  <input type="checkbox" checked={showClosed} onChange={(e) => setShowClosed(e.target.checked)} />
                  Show {plural(closed, "closed job")}
                </label>
              )}
              {shown.length === 0 ? (
                <Empty title="No open jobs" text="Create a job from its description, then add resumes to it.">
                  {create}
                </Empty>
              ) : (
                <ul className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
                  {shown.map((job) => (
                    <JobCard key={job.id} job={job} />
                  ))}
                </ul>
              )}
            </>
          );
        }}
      </Loaded>
    </Page>
  );
};
