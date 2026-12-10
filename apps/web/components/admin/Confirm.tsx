"use client";

// A console action that changes who can sign in or what a key opens, confirmed first (docs/admin-transformation/
// DESIGN.md): its button opens the kit's dialog, which says what will happen; Cancel (or Escape) sends nothing and keeps
// the reason typed. The request, its reason and the API's step-up are the caller's, unchanged. The button keeps the test
// id it had; the dialog is `<testId>-dialog`, its confirming button `<testId>-confirm`, its Cancel `<testId>-cancel`.
//
// Two optional props (H1 plan Task 15, UX-18), the base of UX-19 and UX-20; a caller that gives neither gets the dialog
// it had:
// - `tone: "danger"` draws the confirming button as `btn danger` (`--c-fail` tokens), for an action that ends or takes
//   away access (disable, retire, reset);
// - `reason` puts the kit's reason field inside the dialog (`<testId>-why`, with its chips), so the reason is typed
//   where the consequence is read; the confirming button stays disabled while it is empty. The value stays the caller's
//   (it sends it), so Cancel or Escape keeps it for the next try. A caller that moves its reason into the dialog drops
//   the "no reason yet" condition from `disabled`, so the button that opens the dialog can be pressed.
// Two more (UX-20), passed to the button that opens the dialog, for a choice among several drawn as buttons (a model, a
// preset): `pressed` is its `aria-pressed`, `tip` its tooltip (`title`; the prop `title` is the dialog's).

import { useState, type ReactNode } from "react";

import { Dialog } from "@/components/kit/Dialog";
import { ReasonField } from "@/components/kit/Reason";

/** The reason asked for inside the dialog; `label` (read aloud with the field) and `suggestions` (chips that fill the
 *  field, never send it) are optional. */
export type ConfirmReason = { value: string; onChange(v: string): void; label?: string; suggestions?: string[] };

export const REASON_LABEL = "Why, kept on the audit trail";

/** How the dialog's confirming button is drawn, and whether it can be pressed: the danger tone or the page's primary;
 *  disabled while a reason is asked for and none is typed (spaces are none). */
export function confirmButton(tone?: "danger", reason?: Pick<ConfirmReason, "value">): { className: string; disabled: boolean } {
  return { className: tone === "danger" ? "btn danger" : "btn primary", disabled: reason !== undefined && !reason.value.trim() };
}

/** What the opening button carries besides its label: `aria-pressed` and a tooltip, each only when given (a caller that
 *  gives neither gets the button it had). */
export function openerAttrs(pressed?: boolean, tip?: string): { "aria-pressed"?: boolean; title?: string } {
  return { ...(pressed !== undefined ? { "aria-pressed": pressed } : {}), ...(tip ? { title: tip } : {}) };
}

export function ConfirmAction({ label, title, consequence, confirmLabel, disabled, onConfirm, testId, className = "btn", tone, reason,
  pressed, tip }: {
  label: ReactNode; title: string; consequence: ReactNode; confirmLabel: string; disabled?: boolean;
  onConfirm: () => void | Promise<void>; testId: string; className?: string;
  /** "danger": the confirming button is drawn in the failure colours (an action that ends or takes away access) */
  tone?: "danger";
  /** the reason, typed inside the dialog; Confirm is disabled while it is empty */
  reason?: ConfirmReason;
  /** the opening button's `aria-pressed` (one of several choices drawn as buttons); left out, it has none */
  pressed?: boolean;
  /** the opening button's tooltip (`title`) */
  tip?: string;
}) {
  const [open, setOpen] = useState(false);
  const confirm = confirmButton(tone, reason);
  return (
    <>
      <button type="button" className={className} disabled={disabled} onClick={() => setOpen(true)} data-testid={testId}
              {...openerAttrs(pressed, tip)}>{label}</button>
      {open && (
        <Dialog title={title} size="narrow" onClose={() => setOpen(false)} testId={`${testId}-dialog`}>
          <p className="mt-0">{consequence}</p>
          {reason && (
            <div className="confirm-reason">
              {/* the field's accessible name holds these words (WCAG 2.5.3); the label is not focusable */}
              <span className="fs-13 fw-500" aria-hidden="true">Why <span className="muted fw-400">kept on the audit trail</span></span>
              <ReasonField value={reason.value} onChange={reason.onChange} label={reason.label ?? REASON_LABEL}
                           suggestions={reason.suggestions} placeholder="the reason for this change" testId={`${testId}-why`} />
            </div>
          )}
          <div className="dialog-actions">
            <button type="button" className="btn" onClick={() => setOpen(false)} data-testid={`${testId}-cancel`}>Cancel</button>
            <button type="button" className={confirm.className} disabled={confirm.disabled} data-testid={`${testId}-confirm`}
                    onClick={() => { setOpen(false); void onConfirm(); }}>{confirmLabel}</button>
          </div>
        </Dialog>
      )}
    </>
  );
}
