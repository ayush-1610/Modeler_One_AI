"use client";

// A step that cannot open yet says why and where to go (the 2026-11-11 audit, item 2). It reads the project's steps and
// lists what the earlier step still waits on, each in words, with one way forward, instead of an error on an empty page.
// What Inputs waits on are the model's checks: each is said in the step bar's words (lib/words.ts), with what to do and a
// link to the area of Inputs where it is done, and how they stand to the count of Inputs' To do (final review OWN-13).
// What the API said is never printed as it came ("S0 completeness (MS-01 §2.2); …": round 3, OWN-8): the list above says
// each check; only with no such list is it said, in the same words (lib/words.ts `readinessText`).
// One readiness strip (UX-12; H1 plan task 9, C02, R09): the count, the first three items and "Show all n" for the rest, the
// same on every page that mounts it (Inputs, Review & sign, Run), so a long list (Start's often has 13 or more) no longer fills the
// page; each item keeps its link. Start is the Data room's question section (T18c), so its way there says "Go to the
// question" (UX-03 ST-37).

import Link from "next/link";
import type { ReactNode } from "react";

import { useResource } from "@/lib/hooks";
import { STEP_ROUTES, type StepId } from "@/lib/pipeline";
import { plain } from "@/lib/plain";
import { inputsHref, readinessText, stepReason, stepWhere } from "@/lib/words";

const ORDER: StepId[] = ["start", "inputs", "review", "run"];
/** How many items the strip shows before "Show all n". */
const FIRST = 3;
const capital = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

export function StepBlocked({ projectId, step, title, note, detail, fallback, testId }: {
  projectId: string;
  /** The step this page belongs to; the first earlier step that is not done is the one to finish. */
  step: StepId;
  /** The page's heading for a blocked step; none where the page itself opens (Inputs, while Start waits: D4). */
  title?: string;
  /** What the page says after the count, in the same sentence run (Inputs: "Nothing is sent to the model until it is.",
   *  UX-03 IN-05). */
  note?: string;
  /** What the API said: shown small, in words, only when no list of what the earlier step waits on says it already. */
  detail?: string | null;
  /** What is said when every earlier step is done but this one still cannot start (what it lacks, in words). */
  fallback?: ReactNode;
  testId?: string;
}) {
  const steps = useResource("/api/v1/projects/{project_id}/steps", { project_id: projectId }, { select: (d) => d.steps.map((s) => ({ ...s, reasons: s.reasons.map(plain) })) });
  const before = (steps.data ?? []).filter((s) => ORDER.indexOf(s.step) < ORDER.indexOf(step));
  const waiting = before.find((s) => s.state !== "done") ?? null;
  const reasons = waiting?.reasons ?? [];
  const n = reasons.length;
  const item = (r: string) => {
    const at = waiting?.step === "inputs" ? stepWhere(r, waiting.formulation) : null;
    return (
      <li key={r} data-testid={at ? `step-blocked-check-${at.area}` : undefined}>
        {/* a check with other ways says the situation, then each way as a link where it is done ("no product is
            here; add a product on Products and dissolution, or ask the client on To do"), the lever that fits
            what the project holds (round 4: lib/words.ts `formulationWays`); else what to do, in a sentence */}
        {at ? <><Link href={inputsHref(projectId, at)}>{capital(at.waiting)}</Link>: {at.ways.length ? <>{at.situation}; {at.ways.map((w, j) => (
          <span key={w.id}>{j > 0 && ", or "}<Link href={inputsHref(projectId, w)} data-testid={`step-blocked-${w.id === "ask" ? "or" : w.id}`}>{w.say}</Link> on {w.name}</span>
        ))}.</> : at.fix}</>
          : capital(stepReason(r))}
      </li>
    );
  };
  return (
    <section className="card step-blocked" data-testid={testId ?? "step-blocked"}
             {...(waiting ? { "data-readiness-strip": waiting.step, "data-count": n } : {})}>
      {title && <h2>{title}</h2>}
      {waiting ? (
        <>
          <p className="muted" data-testid="step-blocked-count">{waiting.label} is not finished
            {n ? <>: <strong>{n}</strong> {n === 1 ? "thing still needs" : "things still need"} you there.</> : ". It has not been worked on yet."}
            {note && <> {note}</>}</p>
          {n > 0 && (
            <div data-testid="step-blocked-reasons">
              <ul data-testid="step-blocked-first" className={n > FIRST ? "mb-6" : undefined}>{reasons.slice(0, FIRST).map(item)}</ul>
              {n > FIRST && (
                <details className="dr-fold mb-16" data-testid="step-blocked-more">
                  <summary>Show all {n}</summary>
                  <ul className="m-0">{reasons.slice(FIRST).map(item)}</ul>
                </details>
              )}
            </div>
          )}
          {waiting.step === "inputs" && reasons.some((r) => stepWhere(r)) && (
            <p className="muted fs-13" data-testid="step-blocked-todo">These are the model&apos;s checks. Inputs&apos; To do lists the items
              behind them one by one (one check can stand for several items), and the client&apos;s data still to confirm, so its count is
              of items, not of checks.</p>
          )}
          <Link className="btn primary" href={STEP_ROUTES[waiting.step](projectId)} data-testid="step-blocked-go">
            {waiting.step === "start" ? "Go to the question" : `Go to ${waiting.label}`}
          </Link>
        </>
      ) : steps.data ? (
        fallback ?? <p className="muted">The earlier steps are done; this step is being prepared.</p>
      ) : (
        <p className="muted">Reading where the project stands…</p>
      )}
      {detail && (steps.data || steps.problem) && !n && <p className="step-blocked-detail" data-testid="step-blocked-detail">{readinessText(plain(detail))}</p>}
    </section>
  );
}
