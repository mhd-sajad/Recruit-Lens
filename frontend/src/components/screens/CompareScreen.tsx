import React from "react";
import { useQueries } from "@tanstack/react-query";
import { api, errorText } from "../../lib/api";
import { KIND_NAMES, stageName, years } from "../../lib/labels";
import { Link, type Route } from "../../lib/router";
import { ButtonLink } from "../common/Button";
import { ResultPill, Score, StatusMark } from "../common/Marks";
import { Page } from "../common/Page";
import { Empty, Loading, Notice } from "../common/StateViews";

export const CompareScreen: React.FC<{ route: Route }> = ({ route }) => {
  const list = `/jobs/${route.jobId}/candidates`;
  const ids = [...new Set((route.query.get("ids") ?? "").split(",").filter(Boolean))].slice(0, 3);
  const queries = useQueries({
    queries: ids.map((id) => ({ queryKey: ["candidate", id], queryFn: () => api.candidate(id) })),
  });
  // The address can be typed by hand, and people from two jobs were asked different things.
  const people = queries.flatMap((q) => (q.data?.job_id === route.jobId ? q.data : []));
  const error = queries.find((q) => q.error)?.error;
  const rows = people[0]?.screening?.requirements ?? [];

  return (
    <Page
      title="Compare candidates"
      actions={
        <ButtonLink variant="secondary" href={list}>
          Choose others
        </ButtonLink>
      }
    >
      {error && <Notice tone="bad">{errorText(error)}</Notice>}
      {queries.some((q) => q.isPending) ? (
        <Loading />
      ) : people.length < 2 ? (
        <Empty title="Choose two or three candidates" text="Tick them in the list of candidates, then press Compare.">
          <ButtonLink href={list}>Go to candidates</ButtonLink>
        </Empty>
      ) : (
        <div className="card overflow-x-auto" tabIndex={0} role="region" aria-label="Comparison">
          <table className="w-full min-w-[40rem] table-fixed text-left align-top text-sm">
            <thead className="border-b">
              <tr>
                <td className="w-44 p-4" />
                {people.map((c) => (
                  <th key={c.id} scope="col" className="p-4 align-top font-normal">
                    <Link href={`${list}/${c.id}`} className="link text-base">
                      {c.candidate_name}
                    </Link>
                    <span className="block text-muted">{c.candidate_title}</span>
                    <span className="mt-2 flex items-center gap-2">
                      <Score score={c.total_score} className="text-2xl" />
                      <ResultPill result={c.tier} />
                    </span>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y">
              {rows.map((row) => (
                <tr key={`${row.kind}-${row.name}`}>
                  <th scope="row" className="p-4 align-top font-medium">
                    {row.name}
                    <span className="block font-normal text-muted">{KIND_NAMES[row.kind]}</span>
                  </th>
                  {people.map((c) => {
                    const result = c.screening?.requirements.find((r) => r.kind === row.kind && r.name === row.name);
                    return (
                      <td key={c.id} className="p-4 align-top">
                        {result ? (
                          <>
                            <StatusMark status={result.status} />
                            <span className="mt-1 block text-muted">
                              {result.evidence[0] ? `“${result.evidence[0].quote.trim()}”` : result.detail}
                            </span>
                          </>
                        ) : (
                          <span className="text-muted">Not checked yet</span>
                        )}
                      </td>
                    );
                  })}
                </tr>
              ))}
              {(
                [
                  ["Years found", (c) => years(c.screening?.years ?? null)],
                  ["Stage", (c) => stageName(c.stage)],
                  ["Warnings", (c) => c.warnings.join(" ") || "None"],
                ] as [string, (c: (typeof people)[number]) => string][]
              ).map(([label, value]) => (
                <tr key={label}>
                  <th scope="row" className="p-4 align-top font-medium">
                    {label}
                  </th>
                  {people.map((c) => (
                    <td key={c.id} className="p-4 align-top">
                      {value(c)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Page>
  );
};
