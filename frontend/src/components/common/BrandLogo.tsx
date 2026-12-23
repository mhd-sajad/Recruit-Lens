import React from "react";
import { cn } from "../../lib/utils";

export const BrandLogo: React.FC<{ className?: string }> = ({ className }) => (
  <span className={cn("font-display text-2xl leading-none tracking-tight whitespace-nowrap", className)}>
    <span className="font-medium">Recruit </span>
    <span className="font-bold text-accent">Lens.</span>
  </span>
);
