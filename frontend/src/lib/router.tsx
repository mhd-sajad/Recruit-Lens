import React, { useSyncExternalStore } from "react";

/** Every page address in the app. */
const PATHS = {
  home: "/",
  howItWorks: "/how-it-works",
  login: "/login",
  sessionExpired: "/session-expired",
  jobs: "/jobs",
  jobNew: "/jobs/new",
  job: "/jobs/:jobId",
  jobEdit: "/jobs/:jobId/edit",
  candidates: "/jobs/:jobId/candidates",
  candidatesAdd: "/jobs/:jobId/candidates/add",
  compare: "/jobs/:jobId/compare",
  candidate: "/jobs/:jobId/candidates/:candidateId",
  interview: "/jobs/:jobId/candidates/:candidateId/interview",
  pipeline: "/jobs/:jobId/pipeline",
  emails: "/emails",
  audit: "/audit",
  settings: "/settings",
} as const;

export type PageName = keyof typeof PATHS | "notFound";
export interface Route {
  page: PageName;
  jobId: string;
  candidateId: string;
  query: URLSearchParams;
}

export function parsePath(pathname: string, search = ""): Route {
  // Links and bookmarks made before jobs were called jobs.
  const path = (pathname.replace(/\/+$/, "") || "/").replace(/^\/requisitions(?=\/|$)/, "/jobs");
  const parts = path.split("/");
  // Fixed addresses come before ones with ids, so /jobs/new is not a job called "new".
  for (const [page, pattern] of Object.entries(PATHS)) {
    const wanted = pattern.split("/");
    if (wanted.length !== parts.length) continue;
    const ids: Record<string, string> = {};
    const matches = wanted.every((w, i) => {
      if (!w.startsWith(":")) return w === parts[i];
      try {
        ids[w.slice(1)] = decodeURIComponent(parts[i]!);
      } catch {
        return false;
      }
      return true;
    });
    if (matches) {
      return {
        page: page as PageName,
        jobId: ids.jobId ?? "",
        candidateId: ids.candidateId ?? "",
        query: new URLSearchParams(search),
      };
    }
  }
  return { page: "notFound", jobId: "", candidateId: "", query: new URLSearchParams() };
}

export const isPublic = (page: PageName) =>
  ["home", "howItWorks", "login", "sessionExpired"].includes(page);

/** Only addresses inside this app, so a crafted link cannot send someone to another site. */
export const safeReturnTo = (target: string | null) =>
  target && /^\/(?![/\\])/.test(target) ? target : "/jobs";

export function navigate(to: string, { replace = false } = {}) {
  window.history[replace ? "replaceState" : "pushState"]({}, "", to);
  window.dispatchEvent(new PopStateEvent("popstate"));
  window.scrollTo?.(0, 0);
}

export const currentPath = () => window.location.pathname + window.location.search;

const subscribe = (listener: () => void) => {
  window.addEventListener("popstate", listener);
  return () => window.removeEventListener("popstate", listener);
};

export function useRoute(): Route {
  const [path, search] = useSyncExternalStore(subscribe, currentPath).split(/(?=\?)/);
  return parsePath(path!, search);
}

/** A real link, so it can be opened in a new tab and read by a screen reader. */
export const Link: React.FC<React.AnchorHTMLAttributes<HTMLAnchorElement> & { href: string }> = ({
  href,
  onClick,
  ...props
}) => (
  <a
    href={href}
    onClick={(e) => {
      onClick?.(e);
      if (e.defaultPrevented || e.button || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
      e.preventDefault();
      navigate(href);
    }}
    {...props}
  />
);
