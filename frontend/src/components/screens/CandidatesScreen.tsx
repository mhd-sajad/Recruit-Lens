import React, { useState } from "react";
import { TriangleAlert } from "lucide-react";
import { useAuth } from "../../context/AuthContext";
import { RESULTS, stageName, STAGES, years } from "../../lib/labels";
import { useCandidates, useJob } from "../../lib/queries";
import { Link, type Route } from "../../lib/router";
import type { EvaluationSummaryResponse } from "../../types/api";
import { ButtonLink } from "../common/Button";
import { ResultPill, Score } from "../common/Marks";
import { Page } from "../common/Page";
import { Empty, Loaded } from "../common/StateViews";
import { ExportButtons } from "./JobOverviewScreen";

const MAX_COMPARED = 3;

const Table: React.FC<{ jobId: string; all: EvaluationSummaryResponse[] }> = ({ jobId, all }) => {
  const [search, setSearch] = useState("");
  const [result, setResult] = useState("");
  const [stage, setStage] = useState("");
  const [picked, setPicked] = useState<string[]>([]);
  const words = search.trim().toLowerCase();
  const rows = all
    .map((c, i) => ({ ...c, rank: i + 1 }))
    .filter(
      (c) =>
        (!result || c.tier === result) &&
        (!stage || c.stage === stage) &&
        (!words ||
          [c.candidate_name, c.candidate_title, ...c.matched_skills].some((t) => t?.toLowerCase().includes(words)))
    );

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        <input
          type="search"
          aria-label="Search candidates"
          placeholder="Search name, title or skill"
          className="field max-w-72"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
        <select aria-label="Result" className="field w-auto" value={result} onChange={(e) => setResult(e.target.value)}>
          <option value="">All results</option>
          {RESULTS.map((r) => (
            <option key={r}>{r}</option>
          ))}
        </select>
        <select aria-label="Stage" className="field w-auto" value={stage} onChange={(e) => setStage(e.target.value)}>
          <option value="">All stages</option>
          {STAGES.map((s) => (
            <option key={s} value={s}>
              {stageName(s)}
            </option>
          ))}
        </select>
        <span className="text-sm text-muted">
          {rows.length === all.length ? `${all.length} in total` : `${rows.length} of ${all.length}`}
        </span>
        <span className="ml-auto text-sm">
          {picked.length >= 2 ? (
            <ButtonLink href={`/jobs/${jobId}/compare?ids=${picked.join(",")}`}>Compare {picked.length}</ButtonLink>
          ) : (
            <span className="text-muted">Tick two or three to compare</span>
          )}
        </span>
      </div>
      <div className="card overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="border-b text-muted">
            <tr>
              <th className="w-10 py-3 pl-4">
                <span className="sr-only">Compare</span>
              </th>
              <th className="px-2 py-3 font-medium">Score</th>
              <th className="px-3 py-3 font-medium">Candidate</th>
              <th className="hidden px-3 py-3 font-medium sm:table-cell">Result</th>
              <th className="hidden px-3 py-3 font-medium md:table-cell">Not fully shown</th>
              <th className="hidden px-3 py-3 font-medium whitespace-nowrap lg:table-cell">Experience</th>
              <th className="hidden px-3 py-3 font-medium sm:table-cell">Stage</th>
            </tr>
          </thead>
          <tbody className="divide-y">
            {rows.map((c) => (
              <tr key={c.id} className="align-top hover:bg-subtle/50">
                <td className="py-3 pl-4">
                  <input
                    type="checkbox"
                    aria-label={`Compare ${c.candidate_name}`}
                    checked={picked.includes(c.id)}
                    disabled={!picked.includes(c.id) && picked.length >= MAX_COMPARED}
                    onChange={(e) =>
                      setPicked(e.target.checked ? [...picked, c.id] : picked.filter((id) => id !== c.id))
                    }
                  />
                </td>
                <td className="px-2 py-3">
                  <Score score={c.total_score} className="text-lg leading-5" />
                </td>
                <td className="max-w-64 px-3 py-3">
                  <Link href={`/jobs/${jobId}/candidates/${c.id}`} className="link">
                    {c.candidate_name}
                  </Link>
                  {c.candidate_title && <span className="block truncate text-muted">{c.candidate_title}</span>}
                  <span className="mt-1 block sm:hidden">
                    <ResultPill result={c.tier} />
                  </span>
                  {c.warnings.length > 0 && (
                    <span className="mt-1 flex items-start gap-1.5 text-warn">
                      <TriangleAlert size={15} className="mt-0.5 shrink-0" aria-hidden />
                      {c.warnings[0]}
                    </span>
                  )}
                </td>
                <td className="hidden px-3 py-3 sm:table-cell">
                  <ResultPill result={c.tier} />
                  {c.must_have_coverage && (
                    <span className="mt-1 block text-muted">{c.must_have_coverage} must haves</span>
                  )}
                </td>
                <td className="hidden max-w-64 px-3 py-3 md:table-cell">
                  {c.missing_must_haves.length ? c.missing_must_haves.join(", ") : <span className="text-muted">None</span>}
                </td>
                <td className="hidden px-3 py-3 whitespace-nowrap lg:table-cell">{years(c.years_experience)}</td>
                <td className="hidden px-3 py-3 whitespace-nowrap sm:table-cell">{stageName(c.stage)}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {rows.length === 0 && <p className="p-8 text-center text-sm text-muted">Nobody matches these filters.</p>}
      </div>
    </div>
  );
};

export const CandidatesScreen: React.FC<{ route: Route }> = ({ route }) => {
  const { canEdit } = useAuth();
  const job = useJob(route.jobId);
  const candidates = useCandidates(route.jobId);
  return (
    <Loaded query={job} what="job">
      {({ title, active_task_id }) => (
        <Page
          title="Candidates"
          text={`${title}, highest score first`}
          actions={!!candidates.data?.length && <ExportButtons jobId={route.jobId} />}
        >
          <Loaded query={candidates}>
            {(all) =>
              all.length ? (
                <Table jobId={route.jobId} all={all} />
              ) : (
                <Empty
                  title={active_task_id ? "The first results are on their way" : "No candidates yet"}
                  text="Results show up here one by one as resumes are checked."
                >
                  {canEdit && !active_task_id && (
                    <ButtonLink href={`/jobs/${route.jobId}/candidates/add`}>Add candidates</ButtonLink>
                  )}
                </Empty>
              )
            }
          </Loaded>
        </Page>
      )}
    </Loaded>
  );
};
