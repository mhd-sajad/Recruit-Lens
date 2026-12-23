import React, { useEffect } from "react";
import { EyeOff, FileText, ListChecks, Mail, MessageCircleQuestion, Search, type LucideIcon } from "lucide-react";
import { useAuth } from "../../context/AuthContext";
import { Link } from "../../lib/router";
import { BrandLogo } from "../common/BrandLogo";
import { ButtonLink } from "../common/Button";
import { ResultPill, StatusMark } from "../common/Marks";

const PublicFrame: React.FC<{ title: string; children: React.ReactNode }> = ({ title, children }) => {
  const { user } = useAuth();
  useEffect(() => {
    document.title = title;
  }, [title]);
  return (
    <div className="flex min-h-screen flex-col">
      <header className="border-b bg-surface">
        <div className="mx-auto flex h-16 max-w-6xl items-center justify-between gap-4 px-4 sm:px-6">
          <Link href="/" aria-label="Recruit Lens home">
            <BrandLogo />
          </Link>
          <nav aria-label="Main" className="flex items-center gap-2">
            <ButtonLink variant="ghost" href="/how-it-works" className="hidden sm:inline-flex">
              How it works
            </ButtonLink>
            <ButtonLink href={user ? "/jobs" : "/login"}>{user ? "Open jobs" : "Sign in"}</ButtonLink>
          </nav>
        </div>
      </header>
      <main className="flex-1">{children}</main>
      <footer className="border-t py-6 text-center text-sm text-muted">Recruit Lens. Runs on your own computer.</footer>
    </div>
  );
};

const POINTS: [LucideIcon, string, string][] = [
  [ListChecks, "A checklist, not a mystery number", "Every requirement of the job is marked met, partly met or not found. The score is the sum of those marks."],
  [FileText, "The exact words", "Each mark opens the sentence in the resume it came from. A summary line without proof is left out."],
  [Search, "Finds other wording", "Search looks for the words and for the meaning, inside one candidate's resume at a time."],
  [EyeOff, "Blind review", "Names and contact details can be hidden by the server until you are ready to see them."],
  [MessageCircleQuestion, "Questions worth asking", "Interview questions come from the gaps and claims in that one resume."],
  [Mail, "You press send", "Emails start as drafts. Nothing leaves before a person approves that exact text."],
];

export const HomeScreen: React.FC = () => {
  const { user } = useAuth();
  return (
    <PublicFrame title="Recruit Lens">
      <section className="mx-auto grid max-w-6xl items-center gap-10 px-4 py-14 sm:px-6 lg:grid-cols-2 lg:py-20">
        <div>
          <h1 className="text-4xl leading-tight font-bold sm:text-5xl">Screen resumes with evidence</h1>
          <p className="mt-5 max-w-xl text-lg text-muted">
            Recruit Lens checks each resume against your job and shows the exact text behind every result, so you can
            explain your decision and correct ours.
          </p>
          <div className="mt-8 flex flex-wrap gap-3">
            <ButtonLink href={user ? "/jobs" : "/login"}>{user ? "Open jobs" : "Sign in"}</ButtonLink>
            <ButtonLink variant="secondary" href="/how-it-works">
              See how it works
            </ButtonLink>
          </div>
        </div>
        <figure className="card p-5">
          <figcaption className="mb-4 flex items-center justify-between gap-3">
            <span className="text-sm text-muted">Example, an invented candidate</span>
            <ResultPill result="Partial" />
          </figcaption>
          <ul className="space-y-4">
            {(
              [
                ["met", "Python", "Built payment services in Python for 40,000 users"],
                ["partly", "AWS", "Deployed with Lambda, which normally involves AWS"],
                ["not_found", "Kubernetes", null],
              ] as const
            ).map(([status, name, quote]) => (
              <li key={name} className="flex gap-4">
                <span className="w-24 shrink-0">
                  <StatusMark status={status} />
                </span>
                <span className="text-sm">
                  <span className="font-medium">{name}</span>
                  {quote && <span className="mt-0.5 block text-muted">“{quote}”</span>}
                </span>
              </li>
            ))}
          </ul>
        </figure>
      </section>
      <section className="border-t bg-surface">
        <div className="mx-auto max-w-6xl px-4 py-14 sm:px-6">
          <h2 className="text-2xl font-semibold">What you can rely on</h2>
          <div className="mt-8 grid gap-x-10 gap-y-8 sm:grid-cols-2 lg:grid-cols-3">
            {POINTS.map(([Icon, title, text]) => (
              <div key={title}>
                <Icon size={22} className="text-accent" aria-hidden />
                <h3 className="mt-3 font-semibold">{title}</h3>
                <p className="mt-1 text-sm text-muted">{text}</p>
              </div>
            ))}
          </div>
        </div>
      </section>
    </PublicFrame>
  );
};

const STEPS = [
  ["Describe the job", "Paste the job description. Recruit Lens reads the skills, years and education it asks for. You correct the list, and your list is what counts."],
  ["Add resumes", "Add PDF or Word files. Exact copies are skipped. Scans without readable text and files that do not look like a resume are marked, so you can check them."],
  ["Let it check", "Each requirement is looked up in each resume. Work continues if the app restarts."],
  ["Read the checklist", "Open a candidate to see what was met, with quotes. Change an answer in What-if to see how the score reacts. That never changes the saved result."],
  ["Compare and decide", "Put two or three candidates side by side. Move them through the pipeline. A rejection needs a written reason, which only your team sees."],
  ["Interview", "Take questions about that candidate's own resume into the interview and save your feedback on the same page."],
  ["Write to people", "Start from a draft, edit it, approve it, then send it. A change after approval needs a new approval."],
];

const WORDS = [
  ["Strong", "75 points or more, and no required item is missing."],
  ["Partial", "40 points or more, or a higher score with a required item missing."],
  ["Limited evidence", "Little of what the job asks for was found in the resume. It does not say the person cannot do the job."],
  ["Needs review", "The file could not be read well, or it does not look like a resume. A person has to look."],
  ["Partly", "Something related was found, for example a tool that normally involves the skill. It counts for half."],
  ["Unclear", "The resume says something about it, but it could not be read with certainty."],
  ["Blind review", "The server leaves out names, contact details and the original file."],
  ["What-if", "A calculator for the score. Nothing in it is saved."],
];

export const HowItWorksScreen: React.FC = () => (
  <PublicFrame title="How it works · Recruit Lens">
    <div className="mx-auto max-w-3xl space-y-14 px-4 py-14 sm:px-6">
      <div>
        <h1 className="text-3xl font-bold">How it works</h1>
        <p className="mt-3 text-muted">
          The app collects evidence and does the arithmetic. People make the decisions.
        </p>
      </div>
      <ol className="space-y-7">
        {STEPS.map(([title, text], i) => (
          <li key={title} className="grid grid-cols-[2.25rem_1fr] gap-4">
            <span className="flex h-9 w-9 items-center justify-center rounded-full bg-accent-soft font-display font-semibold text-accent">
              {i + 1}
            </span>
            <div>
              <h2 className="text-lg font-semibold">{title}</h2>
              <p className="mt-1 text-muted">{text}</p>
            </div>
          </li>
        ))}
      </ol>
      <section>
        <h2 className="text-2xl font-semibold">Words used in the app</h2>
        <dl className="mt-5 divide-y border-y">
          {WORDS.map(([word, meaning]) => (
            <div key={word} className="grid gap-1 py-3 sm:grid-cols-[10rem_1fr]">
              <dt className="font-medium">{word}</dt>
              <dd className="text-muted">{meaning}</dd>
            </div>
          ))}
        </dl>
      </section>
      <section>
        <h2 className="text-2xl font-semibold">What it does not do</h2>
        <ul className="mt-4 list-disc space-y-2 pl-5 text-muted">
          <li>It does not reject or advance anyone on its own.</li>
          <li>It does not look people up on the internet. Only the resume you added is read.</li>
          <li>It cannot see skills that a resume leaves out, so a low score is a reason to ask, not a verdict.</li>
        </ul>
      </section>
    </div>
  </PublicFrame>
);
