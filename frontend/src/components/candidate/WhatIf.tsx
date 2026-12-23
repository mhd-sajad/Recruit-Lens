import React, { useState } from "react";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { api, errorText } from "../../lib/api";
import { KIND_NAMES, score100, STATUS_NAMES, type Kind, type Status } from "../../lib/labels";
import type { Screening } from "../../types/api";
import { Button } from "../common/Button";
import { ResultPill, Score } from "../common/Marks";
import { Notice } from "../common/StateViews";

const LEVELS = [0, 1, 2, 3, 4];
const LEVEL_NAMES = ["Ignore", "Low", "Medium", "High", "Highest"];

/** Try other answers and other weights. Nothing here is saved. */
export const WhatIf: React.FC<{ id: string; screening: Screening }> = ({ id, screening }) => {
  const [statuses, setStatuses] = useState<Record<string, Status>>({});
  const [levels, setLevels] = useState<Partial<Record<Kind, number>>>({});
  const kinds = (Object.keys(KIND_NAMES) as Kind[]).filter((k) => screening.requirements.some((r) => r.kind === k));
  // Without a change the server uses the real weights.
  const group_weights = Object.keys(levels).length
    ? Object.fromEntries(kinds.map((k) => [k, levels[k] ?? 2]))
    : undefined;
  const allIgnored = !!group_weights && kinds.every((k) => !group_weights[k]);
  const body = { statuses, group_weights };
  const result = useQuery({
    queryKey: ["what-if", id, body],
    queryFn: () => api.whatIf(id, body),
    enabled: !allIgnored,
    placeholderData: keepPreviousData,
  });
  const changed = Object.keys(statuses).length > 0 || !!group_weights;

  return (
    <div className="space-y-5">
      <div className="card flex flex-wrap items-center gap-x-8 gap-y-3 p-5" aria-live="polite">
        <div>
          <p className="text-sm text-muted">Saved result</p>
          <p className="flex items-center gap-2">
            <Score score={screening.score / 100} className="text-2xl" />
            <ResultPill result={screening.label} />
          </p>
        </div>
        {result.data && (
          <div>
            <p className="text-sm text-muted">With your changes</p>
            <p className="flex items-center gap-2">
              <span className="font-display text-2xl font-semibold tabular-nums">{score100(result.data.new_score)}</span>
              <ResultPill result={result.data.new_tier} />
            </p>
          </div>
        )}
        {changed && (
          <Button
            variant="secondary"
            className="ml-auto"
            onClick={() => {
              setStatuses({});
              setLevels({});
            }}
          >
            Reset
          </Button>
        )}
      </div>
      {allIgnored && <Notice>Keep at least one kind of requirement.</Notice>}
      {result.error && <Notice tone="bad">{errorText(result.error)}</Notice>}
      <div className="grid gap-5 lg:grid-cols-2">
        <fieldset className="card p-5">
          <legend className="sr-only">Other answers</legend>
          <h3 className="mb-3 font-semibold" aria-hidden>
            Other answers
          </h3>
          <ul className="space-y-2">
            {screening.requirements.map((r) => (
              <li key={`${r.kind}-${r.name}`}>
                <label className="flex items-center justify-between gap-3 text-sm">
                  {r.name}
                  <select
                    className="field w-auto"
                    value={statuses[r.name] ?? r.status}
                    onChange={(e) => {
                      const status = e.target.value as Status;
                      const others = Object.entries(statuses).filter(([name]) => name !== r.name);
                      setStatuses(Object.fromEntries(status === r.status ? others : [...others, [r.name, status]]));
                    }}
                  >
                    {Object.entries(STATUS_NAMES).map(([value, name]) => (
                      <option key={value} value={value}>
                        {name}
                      </option>
                    ))}
                  </select>
                </label>
              </li>
            ))}
          </ul>
        </fieldset>
        <fieldset className="card p-5">
          <legend className="sr-only">How much each kind counts</legend>
          <h3 className="mb-3 font-semibold" aria-hidden>
            How much each kind counts
          </h3>
          <ul className="space-y-2">
            {kinds.map((k) => (
              <li key={k}>
                <label className="flex items-center justify-between gap-3 text-sm">
                  {KIND_NAMES[k]}
                  <select
                    className="field w-auto"
                    value={group_weights ? (levels[k] ?? 2) : ""}
                    onChange={(e) => setLevels({ ...levels, [k]: Number(e.target.value) })}
                  >
                    {!group_weights && <option value="">As saved</option>}
                    {LEVELS.map((l) => (
                      <option key={l} value={l}>
                        {LEVEL_NAMES[l]}
                      </option>
                    ))}
                  </select>
                </label>
              </li>
            ))}
          </ul>
          <p className="mt-3 text-sm text-muted">When you change one, the others start at Medium.</p>
        </fieldset>
      </div>
    </div>
  );
};
