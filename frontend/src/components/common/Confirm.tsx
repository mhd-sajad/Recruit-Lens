import React, { useState } from "react";
import { Button } from "./Button";
import { Modal } from "./Modal";

interface ConfirmProps {
  title: string;
  text: React.ReactNode;
  action: string;
  danger?: boolean;
  /** Ask for a written reason. */
  reason?: { label: string; required: boolean };
  onConfirm: (reason: string) => Promise<unknown>;
  onClose: () => void;
}

export const Confirm: React.FC<ConfirmProps> = ({ title, text, action, danger, reason, onConfirm, onClose }) => {
  const [value, setValue] = useState("");
  const [busy, setBusy] = useState(false);
  return (
    <Modal title={title} onClose={onClose}>
      <form
        className="space-y-4"
        onSubmit={(e) => {
          e.preventDefault();
          setBusy(true);
          // The caller shows what went wrong; the dialog stays open so nothing typed is lost.
          onConfirm(value.trim()).then(onClose, () => setBusy(false));
        }}
      >
        <div className="text-sm text-muted">{text}</div>
        {reason && (
          <label className="label">
            {reason.label}
            <textarea
              className="field mt-1 font-normal"
              rows={3}
              maxLength={2000}
              value={value}
              onChange={(e) => setValue(e.target.value)}
              required={reason.required}
              autoFocus
            />
          </label>
        )}
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button
            type="submit"
            variant={danger ? "danger" : "primary"}
            busy={busy}
            disabled={reason?.required && !value.trim()}
          >
            {action}
          </Button>
        </div>
      </form>
    </Modal>
  );
};
