"use client";

// The three steps above each of the three screens (T92, OJ6(a)): Data room, MAP, Run, each with where it stands (the
// API's four steps, `GET /steps`, read as three: `lib/screens.ts`) and the current one marked. One bar for every
// screen, so no screen draws its own step chips. Until Start is done, a screen after the room that has not begun is not
// a link and says why, as the side navigation does (page review 1). Drawn only on a screen's address; nothing elsewhere.

import Link from "next/link";
import { usePathname } from "next/navigation";

import { Icon, type IconName } from "@/components/kit/icons";
import { useResource } from "@/lib/hooks";
import { STEP_ROUTES, type StepRow } from "@/lib/pipeline";
import { plain } from "@/lib/plain";
import { SCREEN_LABEL, SCREENS, screenAt, screenRows, type ScreenId } from "@/lib/screens";
import { stepReason } from "@/lib/words";

const STATE_ICON: Record<StepRow["state"], IconName> = { done: "checkc", needs_you: "alert", running: "half", not_started: "dotc" };
const STATE_WORD: Record<StepRow["state"], string> = { done: "Done", needs_you: "Needs you", running: "Running", not_started: "Not started" };
const said = (s: StepRow) => s.reasons.map((r) => plain(stepReason(r, s.formulation)));

/** Where a screen is worked on today: the MAP and Run keep their old addresses until their redirects switch. */
export function screenLink(projectId: string, s: ScreenId): string {
  const p = encodeURIComponent(projectId);
  return s === "dataroom" ? `/projects/${p}/dataroom` : STEP_ROUTES[s === "map" ? "review" : "run"](p);
}

export function ScreenSteps() {
  const path = usePathname();
  const match = /^\/projects\/([^/]+)(\/.*)?$/.exec(path);
  const projectId = match && match[1] !== "start" ? decodeURIComponent(match[1]!) : null;
  const current = projectId === null ? null : screenAt(match?.[2] ?? "");
  const steps = useResource("/api/v1/projects/{project_id}/steps", { project_id: projectId ?? "" },
                            { enabled: current !== null, select: (d) => d.steps });
  if (projectId === null || current === null) return null;
  const known = steps.data !== null;
  const rows = known ? screenRows(steps.data!) : SCREENS.map((screen) => ({ screen, state: "not_started" as const, reasons: [], steps: [] }));
  const start = steps.data?.find((s) => s.step === "start");
  const locked = known && start !== undefined && start.state !== "done";
  return (
    <nav className="screen-steps" aria-label="The project's three steps" data-testid="screen-steps">
      <ol>
        {rows.map((r, i) => {
          const shut = locked && r.screen !== "dataroom" && r.state === "not_started" && current !== r.screen;
          const why = r.steps.flatMap(said);
          const body = (
            <>
              <span className="ss-n" aria-hidden>{i + 1}</span>
              <span className="ss-text"><strong>{SCREEN_LABEL[r.screen]}</strong>
                <span className="ss-state">
                  {known && <span className={`ss-icon state-${r.state}`} aria-hidden><Icon name={shut ? "lock" : STATE_ICON[r.state]} /></span>}
                  {!known ? "…" : shut ? "After the question is confirmed" : STATE_WORD[r.state]}
                </span>
              </span>
            </>
          );
          return (
            <li key={r.screen} className={`ss-step${current === r.screen ? " current" : ""}`} data-testid={`screen-step-${r.screen}`}
                data-state={known ? r.state : undefined}>
              {shut ? (
                <span className="ss-item locked" aria-disabled="true" title={`Finish the question first: ${said(start!).join("; ")}`}>{body}</span>
              ) : (
                <Link href={screenLink(projectId, r.screen)} prefetch={false} className="ss-item" title={why.length ? why.join("\n") : undefined}
                      aria-current={current === r.screen ? "step" : undefined}>{body}</Link>
              )}
            </li>
          );
        })}
      </ol>
    </nav>
  );
}
