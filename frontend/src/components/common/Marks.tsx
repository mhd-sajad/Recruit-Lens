import React from "react";
import { Check, CircleHelp, Minus, X } from "lucide-react";
import { score100, STATUS_NAMES, type Status } from "../../lib/labels";

const RESULT_COLORS: Record<string, string> = {
  Strong: "bg-good-soft text-good",
  Partial: "bg-accent-soft text-accent",
  "Limited evidence": "bg-warn-soft text-warn",
  "Needs review": "bg-subtle text-ink",
};

const PILL = "inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium whitespace-nowrap";

export const ResultPill: React.FC<{ result: string }> = ({ result }) => (
  <span className={`${PILL} ${RESULT_COLORS[result] ?? "bg-subtle text-ink"}`}>{result}</span>
);

export const Pill: React.FC<{ tone?: "good" | "warn" | "bad" | "info" | "plain"; children: React.ReactNode }> = ({
  tone = "plain",
  children,
}) => (
  <span
    className={`${PILL} ${
      {
        good: "bg-good-soft text-good",
        warn: "bg-warn-soft text-warn",
        bad: "bg-bad-soft text-bad",
        info: "bg-accent-soft text-accent",
        plain: "bg-subtle text-ink",
      }[tone]
    }`}
  >
    {children}
  </span>
);

const STATUS = {
  met: [Check, "text-good"],
  partly: [Minus, "text-accent"],
  not_found: [X, "text-warn"],
  unclear: [CircleHelp, "text-muted"],
} as const;

export const StatusMark: React.FC<{ status: Status }> = ({ status }) => {
  const [Icon, color] = STATUS[status];
  return (
    <span className={`inline-flex items-center gap-1.5 text-sm font-medium whitespace-nowrap ${color}`}>
      <Icon size={16} aria-hidden />
      {STATUS_NAMES[status]}
    </span>
  );
};

export const Score: React.FC<{ score: number; className?: string }> = ({ score, className = "" }) => (
  <span className={`font-display font-semibold tabular-nums ${className}`}>{score100(score)}</span>
);

/** A labelled bar. The number is written next to it, so the colour is never the only sign. */
export const Bar: React.FC<{ label: React.ReactNode; value: number; max: number; text?: string }> = ({
  label,
  value,
  max,
  text = String(value),
}) => (
  <div className="grid grid-cols-[minmax(0,9rem)_1fr_auto] items-center gap-3 text-sm">
    <span className="truncate">{label}</span>
    <span className="h-2 overflow-hidden rounded-full bg-subtle" aria-hidden>
      <span
        className="block h-full rounded-full bg-blue-500"
        style={{ width: `${max ? Math.min(100, (100 * value) / max) : 0}%` }}
      />
    </span>
    <span className="min-w-8 text-right text-muted tabular-nums">{text}</span>
  </div>
);
