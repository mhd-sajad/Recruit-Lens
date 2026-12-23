import React, { useState } from "react";
import { useAuth } from "../../context/AuthContext";
import { stageAction, stageName, STAGES } from "../../lib/labels";
import { useCandidates, useJob } from "../../lib/queries";
import { Link, type Route } from "../../lib/router";
import type { EvaluationSummaryResponse } from "../../types/api";
import { useStageMove } from "../candidate/StageMove";
import { ButtonLink } from "../common/Button";
import { ResultPill, Score } from "../common/Marks";
import { Page } from "../common/Page";
import { Empty, Loaded } from "../common/StateViews";

const Board: React.FC<{ jobId: string; candidates: EvaluationSummaryResponse[] }> = ({ jobId, candidates }) => {
  const { canEdit } = useAuth();
  const { ask, dialog } = useStageMove();
  const [dragged, setDragged] = useState<EvaluationSummaryResponse | null>(null);
  const move = (c: EvaluationSummaryResponse, to: string) =>
    ask({ id: c.id, name: c.candidate_name ?? "Candidate", to });

  return (
    <>
      <div
        className="flex gap-3 overflow-x-auto pb-3"
        tabIndex={0}
        role="region"
        aria-label="Pipeline board"
      >
        {STAGES.map((stage) => {
          const here = candidates.filter((c) => c.stage === stage);
          const canDrop = !!dragged?.next_stages.includes(stage);
          return (
            <section
              key={stage}
              aria-labelledby={`stage-${stage}`}
              onDragOver={(e) => canDrop && e.preventDefault()}
              onDrop={(e) => {
                e.preventDefault();
                if (dragged && canDrop) move(dragged, stage);
                setDragged(null);
              }}
              className={`w-60 shrink-0 rounded-xl border p-3 ${canDrop ? "border-accent bg-accent-soft" : "bg-surface"} ${
                dragged && !canDrop && dragged.stage !== stage ? "opacity-50" : ""
              }`}
            >
              <h2 id={`stage-${stage}`} className="mb-3 flex justify-between text-sm font-semibold">
                {stageName(stage)}
                <span className="text-muted tabular-nums">{here.length}</span>
              </h2>
              <ul className="space-y-2">
                {here.map((c) => (
                  <li
                    key={c.id}
                    draggable={canEdit}
                    onDragStart={(e) => {
                      e.dataTransfer.setData("text/plain", c.id); // Firefox drags nothing without data
                      setDragged(c);
                    }}
                    onDragEnd={() => setDragged(null)}
                    className={`rounded-lg border bg-canvas p-3 text-sm ${canEdit ? "cursor-grab" : ""}`}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <Link href={`/jobs/${jobId}/candidates/${c.id}`} className="link min-w-0 break-words" draggable={false}>
                        {c.candidate_name}
                      </Link>
                      <Score score={c.total_score} />
                    </div>
                    <div className="mt-2">
                      <ResultPill result={c.tier} />
                    </div>
                    {canEdit && c.next_stages.length > 0 && (
                      <select
                        aria-label={`Move ${c.candidate_name}`}
                        className="field mt-2 py-1"
                        value=""
                        onChange={(e) => move(c, e.target.value)}
                      >
                        <option value="">Move to…</option>
                        {c.next_stages.map((s) => (
                          <option key={s} value={s}>
                            {stageAction(s)}
                          </option>
                        ))}
                      </select>
                    )}
                  </li>
                ))}
              </ul>
            </section>
          );
        })}
      </div>
      {dialog}
    </>
  );
};

export const PipelineScreen: React.FC<{ route: Route }> = ({ route }) => {
  const candidates = useCandidates(route.jobId);
  return (
    <Loaded query={useJob(route.jobId)} what="job">
      {(job) => (
        <Page title="Pipeline" text={`${job.title}. Drag a card, or use its menu, to move someone.`}>
          <Loaded query={candidates}>
            {(all) =>
              all.length ? (
                <Board jobId={job.id} candidates={all} />
              ) : (
                <Empty title="No candidates yet">
                  <ButtonLink href={`/jobs/${job.id}/candidates`}>Go to candidates</ButtonLink>
                </Empty>
              )
            }
          </Loaded>
        </Page>
      )}
    </Loaded>
  );
};
