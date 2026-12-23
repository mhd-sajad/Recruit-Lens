import type {
  AuditLogResponse,
  BackgroundTaskResponse,
  CopilotQueryResponse,
  EmailCreateRequest,
  EmailResponse,
  EmailSettingsResponse,
  EmailUpdateRequest,
  EvaluationDetailResponse,
  EvaluationSummaryResponse,
  InterviewFeedbackCreate,
  InterviewFeedbackResponse,
  JobCreateRequest,
  JobExtractRequirementsResponse,
  JobResponse,
  JobUpdateRequest,
  PasswordChangeRequest,
  ResumeResponse,
  StageTransitionResponse,
  TokenResponse,
  UploadResponse,
  UserCreateRequest,
  UserLoginRequest,
  UserResponse,
  UserSettingsResponse,
  UserSettingsUpdate,
  UserUpdateRequest,
  WhatIfRequest,
  WhatIfResponse,
  WriteResponse,
} from "../types/api";

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string
  ) {
    super(message);
    this.name = "ApiError";
  }
}

export const errorText = (error: unknown) =>
  error instanceof ApiError ? error.message : "Could not reach the server. Please try again.";

// --- Session ---

const ACCESS = "access_token";
const REFRESH = "refresh_token";
export const SESSION_ENDED = "recruit-lens:session-ended";

export const hasSession = () => !!localStorage.getItem(ACCESS);

export function saveSession(tokens: TokenResponse) {
  localStorage.setItem(ACCESS, tokens.access_token);
  localStorage.setItem(REFRESH, tokens.refresh_token);
}

export function clearSession() {
  localStorage.removeItem(ACCESS);
  localStorage.removeItem(REFRESH);
}

/** Get a new access token. A refresh token works once, so tabs take turns. */
async function renewSession(usedToken: string | null): Promise<boolean> {
  const renew = async () => {
    if (localStorage.getItem(ACCESS) !== usedToken) return hasSession(); // someone else just did it
    const refresh_token = localStorage.getItem(REFRESH);
    if (!refresh_token) return false;
    const response = await fetch("/api/v1/auth/refresh", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refresh_token }),
    });
    if (response.ok) saveSession((await response.json()) as TokenResponse);
    // A server that is restarting must not end the session.
    else if (response.status !== 401) throw new ApiError(response.status, "The server is not ready.");
    return response.ok;
  };
  if (navigator.locks) return navigator.locks.request("recruit-lens-session", renew);
  // shortcut: without locks (plain http on another computer) only one tab is protected
  pending ??= renew().finally(() => (pending = null));
  return pending;
}
let pending: Promise<boolean> | null = null;

// --- Requests ---

async function send(method: string, path: string, body?: unknown): Promise<Response> {
  const attempt = async () => {
    const token = localStorage.getItem(ACCESS);
    const headers: Record<string, string> = token ? { Authorization: `Bearer ${token}` } : {};
    const isForm = body instanceof FormData;
    if (body !== undefined && !isForm) headers["Content-Type"] = "application/json";
    const response = await fetch(`/api/v1/${path}`, {
      method,
      headers,
      body: body === undefined ? undefined : isForm ? body : JSON.stringify(body),
    });
    return { token, response };
  };

  const first = await attempt();
  let response = first.response;
  if (response.status === 401 && first.token) {
    if (await renewSession(first.token)) response = (await attempt()).response;
    if (response.status === 401) {
      clearSession();
      window.dispatchEvent(new Event(SESSION_ENDED));
    }
  }
  if (!response.ok) throw new ApiError(response.status, await readError(response));
  return response;
}

async function readError(response: Response): Promise<string> {
  try {
    const { detail } = (await response.json()) as { detail: unknown };
    if (typeof detail === "string") return detail;
    // Validation problems come as a list: name the field and what is wrong with it.
    if (Array.isArray(detail)) {
      return detail
        .map((d: { loc: string[]; msg: string }) => `${String(d.loc.at(-1)).replaceAll("_", " ")}: ${d.msg}`)
        .join(". ");
    }
  } catch {
    // Not JSON, for example a page from a proxy.
  }
  return `The server answered with an error (${response.status}).`;
}

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  const response = await send(method, path, body);
  const text = await response.text();
  return (text ? JSON.parse(text) : undefined) as T;
}
const get = <T>(path: string) => request<T>("GET", path);
const post = <T>(path: string, body?: unknown) => request<T>("POST", path, body);
const put = <T>(path: string, body: unknown) => request<T>("PUT", path, body);
const del = (path: string) => request<void>("DELETE", path);

export const api = {
  login: (body: UserLoginRequest) => post<TokenResponse>("auth/login", body),
  logout: () => post<void>("auth/logout", { refresh_token: localStorage.getItem(REFRESH) ?? "" }),
  me: () => get<UserResponse>("auth/me"),
  settings: () => get<UserSettingsResponse>("auth/settings"),
  saveSettings: (body: UserSettingsUpdate) => put<UserSettingsResponse>("auth/settings", body),
  changePassword: (body: PasswordChangeRequest) => post<void>("users/me/password", body),
  users: () => get<UserResponse[]>("users/"),
  createUser: (body: UserCreateRequest) => post<UserResponse>("users/", body),
  updateUser: (id: string, body: UserUpdateRequest) => put<UserResponse>(`users/${id}`, body),

  jobs: () => get<JobResponse[]>("jobs/"),
  job: (id: string) => get<JobResponse>(`jobs/${id}`),
  createJob: (body: JobCreateRequest) => post<JobResponse>("jobs/", body),
  updateJob: (id: string, body: JobUpdateRequest) => put<JobResponse>(`jobs/${id}`, body),
  deleteJob: (id: string) => del(`jobs/${id}`),
  screenJob: (id: string) => post<JobResponse>(`jobs/${id}/screen`),
  readRequirements: (raw_text: string) =>
    post<JobExtractRequirementsResponse>("jobs/extract-requirements", { raw_text }),
  task: (id: string) => get<BackgroundTaskResponse>(`tasks/${id}`),
  cancelTask: (id: string) => post<BackgroundTaskResponse>(`tasks/${id}/cancel`),

  resumes: (jobId: string) => get<ResumeResponse[]>(`resumes/job/${jobId}`),
  uploadResumes: (jobId: string, files: File[]) => {
    const form = new FormData();
    files.forEach((f) => form.append("files", f));
    return post<UploadResponse>(`resumes/upload/${jobId}`, form);
  },
  deleteResume: (id: string) => del(`resumes/${id}`),

  candidates: (jobId: string) => get<EvaluationSummaryResponse[]>(`evaluations/job/${jobId}`),
  candidate: (id: string) => get<EvaluationDetailResponse>(`evaluations/${id}`),
  deleteCandidate: (id: string) => del(`evaluations/${id}`),
  moveStage: (id: string, to_stage: string, notes: string) =>
    post<StageTransitionResponse>(`evaluations/${id}/stage`, { to_stage, notes }),
  addNote: (id: string, text: string) => post<void>(`evaluations/${id}/notes`, { text }),
  write: (id: string) => post<WriteResponse>(`evaluations/${id}/write`),
  whatIf: (id: string, body: WhatIfRequest) => post<WhatIfResponse>(`evaluations/${id}/what-if`, body),
  ask: (evaluation_id: string, question: string) =>
    post<CopilotQueryResponse>("copilot/query", { evaluation_id, question }),
  feedback: (id: string) => get<InterviewFeedbackResponse[]>(`evaluations/${id}/interview-feedback`),
  saveFeedback: (id: string, body: InterviewFeedbackCreate) =>
    post<InterviewFeedbackResponse>(`evaluations/${id}/interview-feedback`, body),

  emails: () => get<EmailResponse[]>("emails/"),
  emailSettings: () => get<EmailSettingsResponse>("emails/settings"),
  createEmail: (body: EmailCreateRequest) => post<EmailResponse>("emails/", body),
  updateEmail: (id: string, body: EmailUpdateRequest) => put<EmailResponse>(`emails/${id}`, body),
  approveEmail: (id: string) => post<EmailResponse>(`emails/${id}/approve`),
  sendEmail: (id: string) => post<EmailResponse>(`emails/${id}/send`),
  deleteEmail: (id: string) => del(`emails/${id}`),

  auditLogs: (jobId?: string) =>
    get<AuditLogResponse[]>(`audit-logs/${jobId ? `?job_id=${encodeURIComponent(jobId)}` : ""}`),
};

/** Save a file that needs the session, such as an export. */
export async function download(path: string) {
  const response = await send("GET", path);
  const name = /filename="([^"]+)"/.exec(response.headers.get("content-disposition") ?? "")?.[1];
  const link = document.createElement("a");
  link.href = URL.createObjectURL(await response.blob());
  link.download = name ?? "download";
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 10_000);
}
