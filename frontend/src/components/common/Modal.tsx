import React, { useEffect, useId, useRef } from "react";
import { X } from "lucide-react";

interface ModalProps {
  title: string;
  onClose: () => void;
  children: React.ReactNode;
}

/** The browser's own dialog: it keeps the keyboard inside and closes with Escape. */
export const Modal: React.FC<ModalProps> = ({ title, onClose, children }) => {
  const dialog = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  useEffect(() => {
    const element = dialog.current!;
    element.showModal();
    return () => element.close();
  }, []);

  return (
    <dialog
      ref={dialog}
      aria-labelledby={titleId}
      onCancel={(e) => {
        e.preventDefault();
        onClose();
      }}
      className="m-auto w-[min(32rem,calc(100vw-2rem))] rounded-xl border bg-surface p-0 text-ink shadow-2xl"
    >
      <div className="flex items-center justify-between gap-4 border-b px-5 py-4">
        <h2 id={titleId} className="text-lg font-semibold">
          {title}
        </h2>
        <button type="button" onClick={onClose} aria-label="Close" className="rounded-lg p-1.5 text-muted hover:bg-subtle">
          <X size={18} />
        </button>
      </div>
      <div className="space-y-4 p-5">{children}</div>
    </dialog>
  );
};
