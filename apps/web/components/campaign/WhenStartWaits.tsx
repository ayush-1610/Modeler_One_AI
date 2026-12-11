"use client";

// The old Run page's card, "A campaign can run once these are in place", shown only while the new "Start the campaign"
// waits on the MAP (the owner, 2026-12-12: "Hide the old Run card once the new one is ready"). Ready, for this: the MAP
// the start runs is signed, up to date, with no deviation waiting and its inputs staged; a campaign already under way
// holds the start itself, which says so, and the old card's list (a question of interest, a compound, an uploaded study)
// does not apply then either. Read as the start reads it (`plan:view`, `startState`), so the two never disagree.

import type { ReactNode } from "react";

import { useResource } from "@/lib/hooks";
import { startState } from "@/lib/run-plan";

export function WhenStartWaits({ projectId, running, children }: {
  projectId: string; running: { id: string; status: string } | "unknown" | null; children: ReactNode;
}) {
  const plan = useResource("/api/v1/projects/{project_id}/plan:view", { project_id: projectId });
  const state = startState(plan.data, plan.problem, running);
  // only once the start is known to wait on the MAP: never while the MAP is read (the card would come and go)
  if (state.waits !== "map") return null;
  return <>{children}</>;
}
