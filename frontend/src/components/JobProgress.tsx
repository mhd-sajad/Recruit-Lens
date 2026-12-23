import React, { useEffect, useRef } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Loader2 } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { api } from "../lib/api";
import { useAction, useJob } from "../lib/queries";
import { Button } from "./common/Button";

/** Shown on every page of a job while its resumes are being checked. */
export const JobProgress: React.FC<{ jobId: string }> = ({ jobId }) => {
  const { canEdit } = useAuth();
  const client = useQueryClient();
  const taskId = useJob(jobId).data?.active_task_id;
  const task = useQuery({
    queryKey: ["task", taskId],
    queryFn: () => api.task(taskId!),
    enabled: !!taskId,
    refetchInterval: 1500,
  }).data;
  const stop = useAction((id: string) => api.cancelTask(id), {
    refresh: [["jobs"]],
    done: "Stopped. Resumes that were already checked are kept.",
  });

  // An open candidate page may have a new result once the work ends.
  const before = useRef(taskId);
  useEffect(() => {
    if (before.current && !taskId) void client.invalidateQueries({ queryKey: ["candidate"] });
    before.current = taskId;
  }, [taskId, client]);

  if (!taskId) return null;
  const waiting = !task || task.status === "pending";
  return (
    <div role="status" className="no-print card flex flex-wrap items-center gap-3 px-4 py-3 text-sm">
      <Loader2 size={18} className="animate-spin text-accent" aria-hidden />
      <span className="flex-1">
        {waiting ? "Waiting to check resumes" : `Checking resumes: ${task.progress} of ${task.total}`}
      </span>
      {canEdit && (
        <Button variant="ghost" busy={stop.isPending} onClick={() => stop.mutate(taskId)}>
          Stop
        </Button>
      )}
    </div>
  );
};
