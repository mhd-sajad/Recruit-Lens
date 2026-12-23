import { useState } from "react";
import { api } from "../../lib/api";
import { stageAction, stageName } from "../../lib/labels";
import { useAction } from "../../lib/queries";
import { Confirm } from "../common/Confirm";

interface Move {
  id: string;
  name: string;
  to: string;
}

/** Every stage change goes through here, so the reason is asked for the same way everywhere. */
export function useStageMove() {
  const [move, setMove] = useState<Move | null>(null);
  const save = useAction(({ id, to, notes }: { id: string; to: string; notes: string }) => api.moveStage(id, to, notes), {
    refresh: [["candidate"], ["candidates"], ["jobs"]],
  });
  const rejecting = move?.to === "rejected";
  const dialog = move && (
    <Confirm
      title={`${stageAction(move.to)}: ${move.name}`}
      text={
        rejecting
          ? "Only your team sees the reason. The candidate is not told until you send an email."
          : `The stage becomes “${stageName(move.to)}”.`
      }
      reason={{ label: rejecting ? "Reason" : "Note (optional)", required: rejecting }}
      action={stageAction(move.to)}
      danger={rejecting}
      onConfirm={(notes) => save.mutateAsync({ id: move.id, to: move.to, notes })}
      onClose={() => setMove(null)}
    />
  );
  return { ask: setMove, dialog };
}
