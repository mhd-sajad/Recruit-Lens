import React, { useEffect } from "react";

interface PageProps {
  title: string;
  text?: React.ReactNode;
  actions?: React.ReactNode;
  children: React.ReactNode;
}

/** The heading every working page starts with. */
export const Page: React.FC<PageProps> = ({ title, text, actions, children }) => {
  useEffect(() => {
    document.title = `${title} · Recruit Lens`;
  }, [title]);
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-x-6 gap-y-3">
        <div className="min-w-0">
          <h1 className="text-2xl font-semibold">{title}</h1>
          {text && <div className="mt-1 text-sm text-muted">{text}</div>}
        </div>
        {actions && <div className="no-print flex flex-wrap gap-2">{actions}</div>}
      </div>
      {children}
    </div>
  );
};

export const Section: React.FC<{
  title: string;
  aside?: React.ReactNode;
  className?: string;
  children: React.ReactNode;
}> = ({ title, aside, className = "", children }) => (
  <section className={`card p-5 ${className}`}>
    <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
      <h2 className="text-lg font-semibold">{title}</h2>
      {aside}
    </div>
    {children}
  </section>
);
