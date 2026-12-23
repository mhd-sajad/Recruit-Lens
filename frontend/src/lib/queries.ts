import { useMutation, useQuery, useQueryClient, type QueryKey } from "@tanstack/react-query";
import { useToast } from "../components/common/Toast";
import { api, ApiError, errorText } from "./api";

const POLL_MS = 1500;

export const useJobs = (enabled = true) =>
  useQuery({
    queryKey: ["jobs"],
    queryFn: api.jobs,
    enabled,
    refetchInterval: (q) => q.state.data?.some((j) => j.active_task_id) && POLL_MS,
  });

export const useJob = (id: string) =>
  useQuery({
    queryKey: ["jobs", id],
    queryFn: () => api.job(id),
    enabled: !!id,
    refetchInterval: (q) => (q.state.data?.active_task_id ? POLL_MS : false),
  });

/** The ranked list. It fills up while resumes are being checked. */
export const useCandidates = (jobId: string) => {
  const job = useJob(jobId).data;
  return useQuery({
    // The task is part of the key, so the last results are fetched when the work ends.
    queryKey: ["candidates", jobId, job?.active_task_id ?? "idle", job?.updated_at],
    queryFn: () => api.candidates(jobId),
    enabled: !!job,
    placeholderData: (previous, query) => (query?.queryKey[1] === jobId ? previous : undefined),
    refetchInterval: job?.active_task_id ? POLL_MS : false,
  });
};

export const useResumes = (jobId: string) => {
  const job = useJob(jobId).data;
  return useQuery({
    queryKey: ["resumes", jobId, job?.active_task_id ?? "idle"],
    queryFn: () => api.resumes(jobId),
    enabled: !!job,
    placeholderData: (previous, query) => (query?.queryKey[1] === jobId ? previous : undefined),
  });
};

export const useCandidate = (id: string) =>
  useQuery({ queryKey: ["candidate", id], queryFn: () => api.candidate(id), enabled: !!id });

export const useEmails = () => useQuery({ queryKey: ["emails"], queryFn: api.emails });

/** A change on the server: refresh what it affects, and always show why it failed. */
export function useAction<Input, Output>(
  run: (input: Input) => Promise<Output>,
  options: { refresh?: QueryKey[]; done?: string; onDone?: (output: Output, input: Input) => void } = {}
) {
  const client = useQueryClient();
  const { showToast } = useToast();
  return useMutation({
    mutationFn: run,
    onSuccess: async (output, input) => {
      if (options.done) showToast(options.done, "success");
      options.onDone?.(output, input);
      await Promise.all((options.refresh ?? []).map((queryKey) => client.invalidateQueries({ queryKey })));
    },
    onError: (error) => showToast(errorText(error), "error"),
  });
}

export const isMissing = (error: unknown) => error instanceof ApiError && error.status === 404;
