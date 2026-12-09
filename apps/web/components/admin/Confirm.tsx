"use client";

// A console action that changes who can sign in or what a key opens, confirmed first (docs/admin-transformation/
// DESIGN.md): its button opens the kit's dialog, which says what will happen; Cancel (or Escape) sends nothing and keeps
// the reason typed beside the button. The request, its reason and the API's step-up are the caller's, unchanged. The
// button keeps the test id it had; the dialog is `<testId>-dialog`, its confirming button `<testId>-confirm`.

import { useState, type ReactNode } from "react";

import { Dialog } from "@/components/kit/Dialog";

export function ConfirmAction({ label, title, consequence, confirmLabel, disabled, onConfirm, testId, className = "btn" }: {
  label: ReactNode; title: string; consequence: ReactNode; confirmLabel: string; disabled?: boolean;
  onConfirm: () => void | Promise<void>; testId: string; className?: string;
}) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button type="button" className={className} disabled={disabled} onClick={() => setOpen(true)} data-testid={testId}>{label}</button>
      {open && (
        <Dialog title={title} size="narrow" onClose={() => setOpen(false)} testId={`${testId}-dialog`}>
          <p className="mt-0">{consequence}</p>
          <div className="dialog-actions">
            <button type="button" className="btn" onClick={() => setOpen(false)} data-testid={`${testId}-cancel`}>Cancel</button>
            <button type="button" className="btn primary" data-testid={`${testId}-confirm`}
                    onClick={() => { setOpen(false); void onConfirm(); }}>{confirmLabel}</button>
          </div>
        </Dialog>
      )}
    </>
  );
}
