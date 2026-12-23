import React, { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "../../lib/api";
import { actionName, moment, stageName } from "../../lib/labels";
import { useJobs } from "../../lib/queries";
import { Page } from "../common/Page";
import { Empty, Loaded } from "../common/StateViews";

function describe(details: Record<string, unknown>): string {
  const { from_stage, to_stage, title, notes, updated_fields, changed, type, count } = details;
  const list = updated_fields ?? changed;
  return [
    title,
    from_stage && to_stage && `${stageName(String(from_stage))} to ${stageName(String(to_stage))}`,
    notes,
    Array.isArray(list) && `Changed: ${list.join(", ").replaceAll("_", " ")}`,
    type && String(type).replaceAll("_", " "),
    count && `${String(count)} files`,
  ]
    .filter(Boolean)
    .join(". ");
}

export const AuditScreen: React.FC = () => {
  const [jobId, setJobId] = useState("");
  const jobs = useJobs().data ?? [];
  const logs = useQuery({ queryKey: ["audit", jobId], queryFn: () => api.auditLogs(jobId), staleTime: 0 });
  return (
    <Page title="Activity log" text="What you did in Recruit Lens, newest first. The last 200 entries are shown.">
      <label className="flex flex-wrap items-center gap-2 text-sm font-medium">
        Job
        <select className="field w-auto max-w-full font-normal" value={jobId} onChange={(e) => setJobId(e.target.value)}>
          <option value="">All</option>
          {jobs.map((j) => (
            <option key={j.id} value={j.id}>
              {j.title}
            </option>
          ))}
        </select>
      </label>
      <Loaded query={logs}>
        {(all) =>
          all.length ? (
            <div className="card overflow-x-auto" tabIndex={0} role="region" aria-label="Activity">
              <table className="w-full text-left text-sm">
                <thead className="border-b text-muted">
                  <tr>
                    <th className="px-4 py-3 font-medium">When</th>
                    <th className="px-4 py-3 font-medium">What</th>
                    <th className="px-4 py-3 font-medium">Details</th>
                  </tr>
                </thead>
                <tbody className="divide-y">
                  {all.map((log) => (
                    <tr key={log.id}>
                      <td className="px-4 py-2.5 whitespace-nowrap text-muted">{moment(log.created_at)}</td>
                      <td className="px-4 py-2.5 font-medium">{actionName(log.action)}</td>
                      <td className="px-4 py-2.5">{describe(log.details)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <Empty title="Nothing here yet" />
          )
        }
      </Loaded>
    </Page>
  );
};
