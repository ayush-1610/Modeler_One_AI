"use client";

// Model inputs by building block (task T10, plan 2026-12-05 slot-first Data room, decisions 3 and 7): one row per
// PK-Sim input slot, grouped by building block, each with its state, value, source and the reason for the state. A slot
// required on some route and still empty is red, so the gaps are seen before Send and the MAP. Read-only (editing is T17).

import type { Schema } from "@/lib/api";
import { useResource } from "@/lib/hooks";

import { Card, Nothing, Row, Table } from "./kit";

export const SLOTS = "/api/v1/projects/{project_id}/slots" as const;

type SlotRow = Schema<"SlotRow">;
type SlotsPage = Schema<"SlotsPage">;

const BLOCKS: Record<string, string> = {
  compound: "Compound", adme: "ADME", expression: "Expression", formulation: "Formulation", administration: "Administration",
  events: "Events", individual: "Individual", simulation: "Simulation", observed_data: "Observed data",
};
const STATE: Record<SlotRow["state"], string> = {
  empty: "empty", matched: "matched", assumed: "assumed", differs: "differs", literature: "literature", calculated: "calculated",
  to_be_fitted: "to be fitted", default: "PK-Sim default",
};
const STATE_CLASS: Record<SlotRow["state"], string> = {
  empty: "empty", matched: "verified", assumed: "assumed", differs: "conflict", literature: "literature", calculated: "calculated",
  to_be_fitted: "sponsor", default: "entered",
};

/** An empty slot the model needs on some route: the red gap. */
export const isGap = (s: SlotRow) => s.state === "empty" && s.required;

/** The section's dot: missing while a required slot is empty, to confirm while values differ, else done. */
export function slotsStatus(page: SlotsPage | null | undefined): "ok" | "attention" | "missing" | "empty" {
  if (!page) return "empty";
  if (page.slots.some(isGap)) return "missing";
  return page.slots.some((s) => s.state === "differs") ? "attention" : "ok";
}

function shown(s: SlotRow): string {
  if (s.value === null || s.value === undefined) return "–";
  const v = Array.isArray(s.value) ? s.value.map((x) => x ?? "–").join(" · ") : String(s.value);
  return s.unit ? `${v} ${s.unit}` : v;
}

function Chip({ slot }: { slot: SlotRow }) {
  const red = isGap(slot);
  return (
    <span className={`dr-status ${red ? "missing" : STATE_CLASS[slot.state]}`} data-status={red ? "missing" : slot.state}
          data-testid={`slot-state-${slot.slot_id}`}>
      <span className="dr-status-dot" aria-hidden />{STATE[slot.state]}{red ? `, required${slot.required_routes.includes("any") ? "" : ` for ${slot.required_routes.join(" / ").replace(/_/g, " ")}`}` : ""}
    </span>
  );
}

export function SlotMap({ projectId }: { projectId: string }) {
  const page = useResource(SLOTS, { project_id: projectId });
  if (page.problem) return <div className="banner err" role="alert">{page.problem}</div>;
  if (!page.data) return <p className="muted">Reading the model inputs…</p>;
  const { slots } = page.data;
  const gaps = slots.filter(isGap);
  const blocks = [...new Set(slots.map((s) => s.building_block))];
  return (
    <>
      <Card title="Gaps" testId="slot-gaps"
            aside={<span className="muted dr-small">catalog {page.data.catalog_version}, {page.data.catalog_status.toLowerCase()}</span>}>
        {gaps.length === 0 ? <Nothing>Every required input has a value or a PK-Sim default.</Nothing> : (
          <ul className="dr-gaps">
            {gaps.map((s) => (
              <li key={s.slot_id} className="dr-gap" data-testid={`slot-gap-${s.slot_id}`}>
                <span className="dr-status missing"><span className="dr-status-dot" aria-hidden />{s.label} · empty</span>
              </li>
            ))}
          </ul>
        )}
      </Card>
      {blocks.map((b) => (
        <Card key={b} title={BLOCKS[b] ?? b} testId={`slots-${b}`}>
          <Table label={`${BLOCKS[b] ?? b} inputs`} head={["Input", "State", "Value", "Source", "Why"]}>
            {slots.filter((s) => s.building_block === b).map((s) => (
              <Row key={s.slot_id} testId={`slot-${s.slot_id}`} highlight={isGap(s)} cells={[
                s.label, <Chip key="c" slot={s} />, shown(s), s.source_ref ?? "–", s.reason]} />
            ))}
          </Table>
        </Card>
      ))}
    </>
  );
}
