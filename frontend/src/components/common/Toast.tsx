import React, { createContext, useCallback, useContext, useRef, useState } from "react";
import { AlertCircle, CheckCircle2, Info, X } from "lucide-react";

type Tone = "success" | "error" | "info";
interface Toast {
  id: number;
  message: string;
  tone: Tone;
}

const ToastContext = createContext<{ showToast: (message: string, tone?: Tone) => void } | null>(null);
const ICONS = { success: CheckCircle2, error: AlertCircle, info: Info };
const COLORS = { success: "text-good", error: "text-bad", info: "text-accent" };

export const ToastProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [toasts, setToasts] = useState<Toast[]>([]);
  const nextId = useRef(0);
  const close = useCallback((id: number) => setToasts((all) => all.filter((t) => t.id !== id)), []);
  const showToast = useCallback(
    (message: string, tone: Tone = "info") => {
      const id = nextId.current++;
      setToasts((all) => [...all, { id, message, tone }]);
      setTimeout(() => close(id), tone === "error" ? 9000 : 4500);
    },
    [close]
  );

  return (
    <ToastContext.Provider value={{ showToast }}>
      {children}
      <div
        aria-live="polite"
        className="pointer-events-none fixed right-4 bottom-4 z-50 flex w-[min(24rem,calc(100vw-2rem))] flex-col gap-2"
      >
        {toasts.map(({ id, message, tone }) => {
          const Icon = ICONS[tone];
          return (
            <div
              key={id}
              className="pointer-events-auto flex items-start gap-2.5 rounded-lg border bg-surface p-3 text-sm shadow-lg"
            >
              <Icon size={18} className={`mt-px shrink-0 ${COLORS[tone]}`} aria-hidden />
              <span className="flex-1">{message}</span>
              <button type="button" onClick={() => close(id)} aria-label="Dismiss" className="text-muted hover:text-ink">
                <X size={16} />
              </button>
            </div>
          );
        })}
      </div>
    </ToastContext.Provider>
  );
};

export function useToast() {
  const context = useContext(ToastContext);
  if (!context) throw new Error("useToast must be used within a ToastProvider");
  return context;
}
