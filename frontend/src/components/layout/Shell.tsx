import React, { useState } from "react";
import {
  Briefcase,
  Columns3,
  HelpCircle,
  LayoutDashboard,
  LogOut,
  Mail,
  Menu,
  Moon,
  Settings,
  ShieldCheck,
  Sun,
  UserPlus,
  Users,
  X,
  type LucideIcon,
} from "lucide-react";
import { useAuth } from "../../context/AuthContext";
import { useJob } from "../../lib/queries";
import { Link, type PageName, type Route } from "../../lib/router";
import { BrandLogo } from "../common/BrandLogo";
import { Pill } from "../common/Marks";
import { JobProgress } from "../JobProgress";

/** Pages that light up a menu item that is not their own. */
const PARENT: Partial<Record<PageName, PageName>> = {
  jobNew: "jobs",
  jobEdit: "job",
  candidate: "candidates",
  interview: "candidates",
  compare: "candidates",
};

const Item: React.FC<{ href: string; icon: LucideIcon; active: boolean; children: React.ReactNode }> = ({
  href,
  icon: Icon,
  active,
  children,
}) => (
  <Link
    href={href}
    aria-current={active ? "page" : undefined}
    className={`flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm font-medium ${
      active ? "bg-accent-soft text-accent" : "text-muted hover:bg-subtle hover:text-ink"
    }`}
  >
    <Icon size={17} aria-hidden />
    {children}
  </Link>
);

const Navigation: React.FC<{ route: Route }> = ({ route }) => {
  const { user, canEdit, isDark, setDark, logout } = useAuth();
  const job = useJob(route.jobId).data;
  const current = PARENT[route.page] ?? route.page;
  const base = `/jobs/${encodeURIComponent(route.jobId)}`;

  return (
    <>
      <nav aria-label="Main" className="flex-1 space-y-1 overflow-y-auto p-3">
        <Item href="/jobs" icon={Briefcase} active={current === "jobs"}>
          Jobs
        </Item>
        {route.jobId && (
          <div className="my-2 space-y-1 border-l-2 pl-2">
            <p className="line-clamp-2 px-3 py-1 text-sm font-semibold">{job?.title ?? "Job"}</p>
            <Item href={base} icon={LayoutDashboard} active={current === "job"}>
              Overview
            </Item>
            <Item href={`${base}/candidates`} icon={Users} active={current === "candidates"}>
              Candidates
              {job && <span className="ml-auto text-xs tabular-nums">{job.applicants_count}</span>}
            </Item>
            {canEdit && (
              <Item href={`${base}/candidates/add`} icon={UserPlus} active={current === "candidatesAdd"}>
                Add candidates
              </Item>
            )}
            <Item href={`${base}/pipeline`} icon={Columns3} active={current === "pipeline"}>
              Pipeline
            </Item>
          </div>
        )}
        <Item href="/emails" icon={Mail} active={current === "emails"}>
          Email Center
        </Item>
        <Item href="/audit" icon={ShieldCheck} active={current === "audit"}>
          Activity log
        </Item>
        <Item href="/settings" icon={Settings} active={current === "settings"}>
          Settings
        </Item>
      </nav>
      <div className="space-y-1 border-t p-3">
        <Item href="/how-it-works" icon={HelpCircle} active={false}>
          How it works
        </Item>
        <div className="flex items-center gap-1 pl-3">
          <span className="min-w-0 flex-1 truncate text-sm text-muted" title={user?.email}>
            {user?.full_name || user?.email}
          </span>
          <button
            type="button"
            onClick={() => setDark(!isDark)}
            aria-label={isDark ? "Use light colours" : "Use dark colours"}
            className="rounded-lg p-2 text-muted hover:bg-subtle hover:text-ink"
          >
            {isDark ? <Sun size={17} /> : <Moon size={17} />}
          </button>
          <button
            type="button"
            onClick={logout}
            aria-label="Sign out"
            className="rounded-lg p-2 text-muted hover:bg-subtle hover:text-ink"
          >
            <LogOut size={17} />
          </button>
        </div>
      </div>
    </>
  );
};

/** Menu and page frame for everyone who is signed in. */
export const Shell: React.FC<{ route: Route; children: React.ReactNode }> = ({ route, children }) => {
  const { isBlind } = useAuth();
  const [isOpen, setIsOpen] = useState(false);

  return (
    <div className="min-h-screen lg:grid lg:grid-cols-[15rem_minmax(0,1fr)]">
      <a
        href="#content"
        className="sr-only focus:not-sr-only focus:fixed focus:z-50 focus:m-2 focus:rounded-lg focus:bg-surface focus:p-3"
      >
        Skip to content
      </a>
      <aside className="no-print border-b bg-surface lg:sticky lg:top-0 lg:flex lg:h-screen lg:flex-col lg:border-r lg:border-b-0">
        <div className="flex h-14 items-center justify-between px-4 lg:h-16 lg:px-6">
          <Link href="/" aria-label="Recruit Lens home">
            <BrandLogo />
          </Link>
          <button
            type="button"
            className="rounded-lg p-2 text-muted hover:bg-subtle lg:hidden"
            aria-expanded={isOpen}
            aria-label="Menu"
            onClick={() => setIsOpen(!isOpen)}
          >
            {isOpen ? <X size={20} /> : <Menu size={20} />}
          </button>
        </div>
        <div
          className={`${isOpen ? "flex" : "hidden"} min-h-0 flex-1 flex-col lg:flex`}
          onClick={(e) => (e.target as Element).closest("a") && setIsOpen(false)}
        >
          <Navigation route={route} />
        </div>
      </aside>
      <main id="content" tabIndex={-1} className="mx-auto w-full max-w-7xl min-w-0 space-y-6 px-4 py-6 outline-none sm:px-6 lg:px-8">
        {isBlind && (
          <div className="flex flex-wrap items-center gap-2 text-sm text-muted">
            <Pill tone="info">Blind review is on</Pill>
            Names and contact details are hidden.
            <Link href="/settings" className="link">
              Change
            </Link>
          </div>
        )}
        {route.jobId && <JobProgress jobId={route.jobId} />}
        {children}
      </main>
    </div>
  );
};
