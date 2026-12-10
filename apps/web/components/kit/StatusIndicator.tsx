// A record's status as an icon and a word in a colour (design-review/DESIGN_SYSTEM.md §5.3: never colour alone): green
// for done, blue while it runs, amber when it waits on a person, red when it stopped. The word is the status in plain
// words (`lib/words.ts` `recordStatusText`, UX-14), never the API's enum. It replaced `components/ui.tsx` `StatusChip` in
// the console redesign's slice 9.

import { recordStatusText } from "@/lib/words";

const TONE: Record<string, string> = {
  PASSED: "low", ACCEPTED: "low", COMPLETED: "low", RUNNING: "brand",
  ESCALATED: "high", REJECTED: "high", FAILED: "high", ABORTED: "high", PROPOSED: "medium",
  SKIPPED: "neutral", AWAITING_SIGNATURE: "medium",
  APPROVED: "low", DRAFT: "medium", STALE: "high", SUPERSEDED: "neutral", IN_REVIEW: "medium",
};
/** The icon beside each tone's word (§5.3): ✓ done, ↻ running, … waiting on a person, ✕ stopped, – set aside; ⚠ where a
 *  person must look (an escalation, a record out of date). */
const ICON: Record<string, string> = { low: "✓", brand: "↻", medium: "…", high: "✕", neutral: "–" };
const OWN_ICON: Record<string, string> = { ESCALATED: "⚠", STALE: "⚠" };

export function StatusIndicator({ status }: { status: string }) {
  const tone = TONE[status] ?? "neutral";
  return (
    <span className={`chip ${tone}`} data-status={status}>
      <span aria-hidden>{OWN_ICON[status] ?? ICON[tone]}</span>{recordStatusText(status)}
    </span>
  );
}
