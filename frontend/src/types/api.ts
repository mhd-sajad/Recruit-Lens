/**
 * Auto-generated Recruit Lens API TypeScript Definitions
 * Generated from FastAPI OpenAPI schema.
 */

/** Audit log event entry. */
export interface AuditLogResponse {
  id: string;
  user_id: string | null;
  action: string;
  target_type: string;
  target_id: string;
  details: Record<string, unknown>;
  created_at: string;
}

/** Asynchronous background task progress summary. */
export interface BackgroundTaskResponse {
  id: string;
  task_type: string;
  status: string;
  progress: number;
  total: number;
  error_message: string | null;
  result: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface Body_upload_resumes_api_v1_resumes_upload__job_id__post {
  files: string[];
}

export interface CopilotCitation {
  id: string;
  section: string;
  text: string;
}

/** A question about one candidate. */
export interface CopilotQueryRequest {
  evaluation_id: string;
  question: string;
}

/** Checked statements, and the passages they came from. No passages means not found. */
export interface CopilotQueryResponse {
  found: boolean;
  statements: Statement[];
  citations: CopilotCitation[];
  source: "llm" | "template";
}

/** Echo payload for input validation testing. */
export interface EchoPayload {
  message: string;
}

export interface EmailCreateRequest {
  evaluation_id: string;
  email_type: "interview_invitation" | "hold_update" | "rejection";
}

/** An email to a candidate. */
export interface EmailResponse {
  id: string;
  evaluation_id: string;
  job_id: string;
  job_title: string;
  candidate_name: string;
  email_type: string;
  recipient_email: string;
  subject: string;
  body: string;
  status: string;
  sent_at: string | null;
  error_message: string | null;
  created_at: string;
}

/** Whether this server can send, and from which address. */
export interface EmailSettingsResponse {
  can_send: boolean;
  from_address: string;
  daily_limit: number;
  sent_today: number;
}

/** A changed email has to be approved again. */
export interface EmailUpdateRequest {
  recipient_email: string;
  subject: string;
  body: string;
}

/** Everything the candidate page shows. `screening` is empty for results from old versions. */
export interface EvaluationDetailResponse {
  id: string;
  job_id: string;
  job_title: string;
  resume_id: string;
  candidate_name: string;
  candidate_title: string | null;
  candidate_email: string | null;
  candidate_phone: string | null;
  total_score: number;
  tier: string;
  stage: string;
  next_stages: string[];
  screening: Screening | null;
  summary: Statement[];
  summary_source: string;
  questions: Question[];
  questions_source: string;
  passages: PassageResponse[];
  history: HistoryEntry[];
  warnings: string[];
  raw_text: string;
  download_url: string | null;
  created_at: string;
  updated_at: string;
}

/** Compact candidate evaluation row for ranking table and drag-and-drop board. */
export interface EvaluationSummaryResponse {
  id: string;
  resume_id: string;
  job_id: string;
  candidate_filename: string;
  total_score: number;
  tier: string;
  confidence: number;
  stage: string;
  explanation_type: string;
  llm_generated: boolean;
  created_at: string;
  candidate_name: string | null;
  candidate_title: string | null;
  years_experience: number | null;
  must_have_coverage: string | null;
  matched_skills: string[];
  missing_must_haves: string[];
  reason: string | null;
  warnings: string[];
  next_stages: string[];
}

/** An exact place in the saved resume text. */
export interface Evidence {
  passage_id: string;
  section: string;
  quote: string;
  start: number;
  end: number;
}

export interface HTTPValidationError {
  detail: ValidationError[];
}

/** A stage move, or a note when both stages are the same. */
export interface HistoryEntry {
  from_stage: string;
  to_stage: string;
  notes: string;
  created_at: string;
}

/** Post-interview structured scorecard submission. */
export interface InterviewFeedbackCreate {
  interviewer_name: string;
  overall_score: number;
  technical_rating?: number;
  communication_rating?: number;
  recommendation: "hire" | "no_hire" | "strong_hire" | "mixed";
  strengths?: string;
  concerns?: string;
  notes?: string;
}

/** Structured interview scorecard response. */
export interface InterviewFeedbackResponse {
  id: string;
  evaluation_id: string;
  interviewer_name: string;
  overall_score: number;
  technical_rating: number;
  communication_rating: number;
  recommendation: string;
  strengths: string;
  concerns: string;
  notes: string;
  created_at: string;
}

/** Job requisition creation payload. */
export interface JobCreateRequest {
  title: string;
  department?: string;
  raw_text: string;
  weights?: Record<string, number> | null;
  requirements?: RequirementsEdit | null;
}

/** Payload to extract requirements from raw job description text. */
export interface JobExtractRequirementsRequest {
  raw_text: string;
}

/** Extracted structured skills, experience, and education from a job description. */
export interface JobExtractRequirementsResponse {
  must_have_skills: string[];
  nice_to_have_skills: string[];
  min_years_experience: number | null;
  min_education_rank: number;
  min_education_name: string | null;
  suggested_weights: Record<string, number>;
}

/** What a job asks for. */
export interface JobRequirements {
  job_id: string | null;
  title: string | null;
  min_years_experience: number;
  max_years_experience: number | null;
  min_education_rank: number;
  min_education_name: string | null;
  must_have_skills: string[];
  nice_to_have_skills: string[];
  skill_weights: Record<string, number>;
  edited_by_recruiter: boolean;
}

/** Job requisition response representation. */
export interface JobResponse {
  id: string;
  user_id: string;
  title: string;
  department: string;
  raw_text: string;
  requirements_json: JobRequirements;
  weights_json: Record<string, number>;
  status: string;
  applicants_count: number;
  unreadable_count: number;
  result_counts: Record<string, number>;
  stage_counts: Record<string, number>;
  active_task_id: string | null;
  created_at: string;
  updated_at: string;
}

/** Job requisition update payload. */
export interface JobUpdateRequest {
  title?: string | null;
  department?: string | null;
  raw_text?: string | null;
  weights?: Record<string, number> | null;
  requirements?: RequirementsEdit | null;
  status?: "active" | "closed" | null;
}

export interface NoteRequest {
  text: string;
}

/** A passage and its place in the saved resume text. */
export interface PassageResponse {
  id: string;
  section: string;
  text: string;
  start: number;
  end: number;
}

export interface PasswordChangeRequest {
  current_password: string;
  new_password: string;
}

export interface Question {
  question: string;
  about: string;
  why: string;
  citation: string | null;
}

/** Refresh token request payload. */
export interface RefreshTokenRequest {
  refresh_token: string;
}

export interface RequirementResult {
  kind: "must_have" | "nice_to_have" | "experience" | "education";
  name: string;
  status: "met" | "partly" | "not_found" | "unclear";
  detail: string;
  credit: number;
  weight: number;
  points: number;
  max_points: number;
  evidence: Evidence[];
}

/** What the recruiter confirmed. When sent, this is scored instead of the reader's guess. */
export interface RequirementsEdit {
  must_have_skills?: string[];
  nice_to_have_skills?: string[];
  min_years_experience?: number;
  /** 0 none, 1 associate, 2 bachelor, 3 master, 4 doctorate */
  min_education_rank?: number;
}

/** Uploaded candidate resume representation. */
export interface ResumeResponse {
  id: string;
  job_id: string;
  filename: string;
  file_hash: string;
  status: string;
  storage_backend: string;
  signed_url: string | null;
  warnings: string[];
  created_at: string;
}

export interface Screening {
  score: number;
  label: "Strong" | "Partial" | "Limited evidence" | "Needs review";
  reason: string;
  requirements: RequirementResult[];
  years: number | null;
}

export interface SkippedFile {
  filename: string;
  reason: string;
}

/** Candidate stage workflow transition according to state machine. */
export interface StageTransitionRequest {
  to_stage: string;
  notes?: string;
}

/** Stage transition confirmation response. */
export interface StageTransitionResponse {
  id: string;
  evaluation_id: string;
  from_stage: string;
  to_stage: string;
  notes: string;
  audit_log_id: string;
  updated_at: string;
}

export interface Statement {
  text: string;
  citations: string[];
}

/** JWT access and refresh token pair. */
export interface TokenResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in_seconds: number;
}

export interface UploadResponse {
  task_id: string;
  resume_count: number;
  skipped: SkippedFile[];
}

/** Admin CLI / script user creation payload. */
export interface UserCreateRequest {
  email: string;
  password: string;
  full_name?: string;
  role?: string;
}

/** User login request payload. */
export interface UserLoginRequest {
  email: string;
  password: string;
}

/** Authenticated user profile representation. */
export interface UserResponse {
  id: string;
  email: string;
  full_name: string;
  role: string;
  is_active: boolean;
  daily_token_usage: number;
  created_at: string;
}

/** User UI and privacy preferences. */
export interface UserSettingsResponse {
  user_id: string;
  email: string;
  role: string;
  blind_mode_enabled: boolean;
  dark_mode: boolean;
  export_anonymized: boolean;
}

/** User settings update payload. */
export interface UserSettingsUpdate {
  blind_mode_enabled?: boolean | null;
  dark_mode?: boolean | null;
  export_anonymized?: boolean | null;
}

/** Changes an admin makes to an account. */
export interface UserUpdateRequest {
  role?: string | null;
  is_active?: boolean | null;
  password?: string | null;
}

export interface ValidationError {
  loc: (string | number)[];
  msg: string;
  type: string;
  input: unknown;
  ctx: Record<string, unknown>;
}

/** Other weights per kind of requirement, or other answers per requirement name. */
export interface WhatIfRequest {
  group_weights?: Partial<Record<"must_have" | "nice_to_have" | "experience" | "education", number>>;
  statuses?: Record<string, "met" | "partly" | "not_found" | "unclear">;
}

/** The score worked out again. Nothing is saved. */
export interface WhatIfResponse {
  original_score: number;
  new_score: number;
  original_tier: string;
  new_tier: string;
  requirements: RequirementResult[];
}

/** Who wrote the text that is now saved. */
export interface WriteResponse {
  source: "llm" | "template";
}
