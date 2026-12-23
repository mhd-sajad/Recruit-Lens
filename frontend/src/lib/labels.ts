/** The words people see for values the server uses. */

export const STAGES = [
  "screened",
  "shortlisted",
  "interview_scheduled",
  "interviewed",
  "offer_extended",
  "hired",
  "held",
  "rejected",
  "declined",
] as const;

const STAGE_NAMES: Record<string, string> = {
  screened: "New",
  shortlisted: "Shortlisted",
  interview_scheduled: "Interview planned",
  interviewed: "Interviewed",
  offer_extended: "Offer made",
  hired: "Hired",
  held: "On hold",
  rejected: "Rejected",
  declined: "Declined offer",
};
const STAGE_ACTIONS: Record<string, string> = {
  screened: "Reopen",
  shortlisted: "Shortlist",
  interview_scheduled: "Plan interview",
  interviewed: "Mark interviewed",
  offer_extended: "Make offer",
  hired: "Mark hired",
  held: "Put on hold",
  rejected: "Reject",
  declined: "Offer declined",
};
const plain = (s: string) => s.replaceAll("_", " ");
export const stageName = (s: string) => STAGE_NAMES[s] ?? plain(s);
export const stageAction = (s: string) => STAGE_ACTIONS[s] ?? plain(s);

export const RESULTS = ["Strong", "Partial", "Limited evidence", "Needs review"] as const;

export const KIND_NAMES = {
  must_have: "Must have",
  nice_to_have: "Nice to have",
  experience: "Experience",
  education: "Education",
} as const;
export type Kind = keyof typeof KIND_NAMES;

export const STATUS_NAMES = {
  met: "Met",
  partly: "Partly",
  not_found: "Not found",
  unclear: "Unclear",
} as const;
export type Status = keyof typeof STATUS_NAMES;

export const EMAIL_TYPES = {
  interview_invitation: "Interview invitation",
  hold_update: "Still under review",
  rejection: "Rejection",
} as const;
export type EmailType = keyof typeof EMAIL_TYPES;
export const emailTypeName = (t: string) => EMAIL_TYPES[t as EmailType] ?? plain(t);

export const RECOMMENDATIONS = {
  strong_hire: "Strong yes",
  hire: "Yes",
  mixed: "Not sure",
  no_hire: "No",
} as const;
export type Recommendation = keyof typeof RECOMMENDATIONS;

const ACTIONS: Record<string, string> = {
  user_login: "Signed in",
  create_job: "Created a job",
  update_job: "Changed a job",
  delete_job: "Deleted a job",
  upload_resumes_batch: "Added resumes",
  stage_transition: "Moved a candidate",
  add_note: "Added a note",
  submit_interview_feedback: "Saved interview feedback",
  hard_delete_candidate: "Erased a candidate",
  retention_delete: "Erased a candidate (time limit)",
  approve_email: "Approved an email",
  send_email: "Sent an email",
  send_email_failed: "Email could not be sent",
  cancel_task: "Stopped checking resumes",
  create_user: "Created an account",
  update_user: "Changed an account",
  change_password: "Changed password",
  token_reuse_detected: "Ended a suspicious session",
};
export const actionName = (a: string) => {
  const words = ACTIONS[a] ?? plain(a);
  return words[0]!.toUpperCase() + words.slice(1);
};

export const EDUCATION = ["None", "Associate", "Bachelor's", "Master's", "Doctorate"];

export const score100 = (score: number) => Math.round(score * 100);
export const years = (y: number | null) => (y ? `${Number(y.toFixed(1))} years` : "Not found");
export const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;
export const day = (iso: string) => new Date(iso).toLocaleDateString(undefined, { dateStyle: "medium" });
export const moment = (iso: string) =>
  new Date(iso).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
