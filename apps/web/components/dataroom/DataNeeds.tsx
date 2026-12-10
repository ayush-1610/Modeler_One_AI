"use client";

// The Data plan inside the room (T18a, parity rows D1 to D4): the requirements the brief derives, who provides each, and
// whether it is covered, read-mostly as the old page was. Each row names where it is settled. Nothing is edited here.

import Link from "next/link";

import { DataPlan } from "@/components/dataplan/DataPlan";
import { useResource } from "@/lib/hooks";
import { STEP_ROUTES } from "@/lib/pipeline";

import { Nothing } from "./kit";

export const REQUIREMENTS = "/api/v1/projects/{project_id}/requirements" as const;

/** The section's dot: open while an applicable item is not marked covered, else done; empty with no plan yet. */
export function needsStatus(items: { applies?: string; status?: string }[] | undefined): "ok" | "attention" | "empty" {
  if (!items) return "empty";
  const applying = items.filter((i) => i.applies !== "no");
  if (applying.length === 0) return "empty";
  return applying.some((i) => i.status === "OPEN") ? "attention" : "ok";
}

export function DataNeeds({ projectId }: { projectId: string }) {
  const plan = useResource(REQUIREMENTS, { project_id: projectId });
  // the API answers "no data plan yet: derive it from the brief" while none is derived (the old page showed its empty state then)
  const none = /^no data plan yet/i.test(plan.problem ?? "");
  if (plan.problem && !none) return <div className="banner err" role="alert">{plan.problem}</div>;
  if (!plan.data && !none) return <p className="muted">Reading the data plan…</p>;
  const items = plan.data ? (plan.data.matrix as { items?: unknown[] }).items ?? [] : [];
  if (!plan.data || items.length === 0) {
    return (
      <div data-testid="data-plan-none">
        <Nothing>
          No data plan yet: it is derived from the brief once the question is confirmed.{" "}
          <Link href={STEP_ROUTES.start(projectId)} prefetch={false}>Go to the question</Link>.
        </Nothing>
      </div>
    );
  }
  return <DataPlan projectId={projectId} page={plan.data} />;
}
