"use client";

// The kit's button (H1 task 13, UX-16, R19): a plain <button> that, while it is disabled, says what it waits for ("Type a
// reason first", "Pick why now first"). The reason is joined to the button by aria-describedby: visually hidden, or shown
// as a short hint beside it (`hint`) where there is room; with no hint the pointer reads it as the button's title. It
// never decides whether the button is enabled: `disabled` is the caller's, passed through unchanged, and nothing is said
// while the button can be pressed.

import { useId, type ButtonHTMLAttributes } from "react";

export function Button({ why, hint = false, disabled, title, "aria-describedby": describedBy, children, ...rest }:
  ButtonHTMLAttributes<HTMLButtonElement> & {
    /** what the button waits for, in a few words; said only while it is disabled */
    why?: string | null | false;
    /** show the reason beside the button as well, where the row has room for it */
    hint?: boolean;
  }) {
  const id = useId();
  const said = disabled && why ? why : null;
  return (
    <>
      <button {...rest} disabled={disabled} title={title ?? (said && !hint ? said : undefined)}
              aria-describedby={[describedBy, said ? id : null].filter(Boolean).join(" ") || undefined}>{children}</button>
      {said && <span id={id} className={hint ? "muted fs-12" : "sr-only"} data-why="">{said}</span>}
    </>
  );
}
