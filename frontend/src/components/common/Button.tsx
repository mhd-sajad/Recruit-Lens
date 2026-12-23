import React from "react";
import { Loader2 } from "lucide-react";
import { Link } from "../../lib/router";
import { cn } from "../../lib/utils";

const VARIANTS = {
  primary: "bg-blue-600 text-white hover:bg-blue-700",
  secondary: "border border-field bg-surface text-ink hover:bg-subtle",
  ghost: "text-muted hover:bg-subtle hover:text-ink",
  danger: "bg-red-700 text-white hover:bg-red-800",
};

interface Look {
  variant?: keyof typeof VARIANTS;
  icon?: React.ReactNode;
}

const look = (variant: keyof typeof VARIANTS, className?: string) =>
  cn(
    "inline-flex min-h-9 items-center justify-center gap-2 rounded-lg px-3.5 py-1.5 text-sm font-medium transition-colors",
    "disabled:cursor-not-allowed disabled:opacity-60",
    VARIANTS[variant],
    className
  );

export const Button: React.FC<
  React.ButtonHTMLAttributes<HTMLButtonElement> & Look & { busy?: boolean }
> = ({ variant = "primary", icon, busy, className, disabled, children, ...props }) => (
  <button type="button" className={look(variant, className)} disabled={disabled || busy} {...props}>
    {busy ? <Loader2 size={16} className="animate-spin" aria-hidden /> : icon}
    {children}
  </button>
);

export const ButtonLink: React.FC<React.ComponentProps<typeof Link> & Look> = ({
  variant = "primary",
  icon,
  className,
  children,
  ...props
}) => (
  <Link className={look(variant, className)} {...props}>
    {icon}
    {children}
  </Link>
);
