// The Run page's campaign start, as pure logic (T64, the owner 2026-12-10). `campaign:prepare` stages the MAP for the
// uploaded studies; the person reads what it holds before anyone signs it; only a MIDD lead (the reviewer role, as
// `plan:sign` and the API's `/signatures` require for a MAP's approval) signs it; the start then carries everything
// prepare staged, the model system of a multi-compound project included.

import type { Schema } from "@/lib/api";

export type Prepared = Schema<"CampaignInputs">;

/** The campaign start's body from what prepare staged: nothing dropped, the tier the MAP was prepared with. */
export function startBody(p: Prepared): Schema<"CampaignStartRequest"> {
  return {
    compound: p.compound, map_id: p.map_id, cpf_uri: p.cpf_uri, cpf_sha256: p.cpf_sha256, map_uri: p.map_uri,
    observed_uri: p.observed_uri, stages: p.stages,
    // the tier prepare resolved: the one the question was asked with, never an assumed medium
    model_risk: p.tier as "low" | "medium" | "high",
    system_uri: p.system_uri ?? "", system_sha256: p.system_sha256 ?? "",
  };
}

/** The record a MAP's approval signs: one of this project's MAPs, "{project}/{map_id}". The API refuses an approval that
 *  names another project or signs bytes this project did not stage, and a start counts only its own project's (T65). */
export function mapRecord(projectId: string, p: Prepared): { record_id: string; record_sha256: string } {
  return { record_id: `${projectId}/${p.map_id}`, record_sha256: p.map_sha256 };
}

/** What the signer reads before signing, in words; `blockers` are what the applications still need (no signature). */
export function planFacts(p: Prepared) {
  return {
    studies: p.studies.map((s) => `${s.study_id} (${s.assignment})`),
    notEvaluable: p.not_evaluable,
    notEvaluated: p.not_evaluated ?? [],
    system: p.system_sha256 ? p.system_sha256.slice(0, 12) : null,
    blockers: p.application_problems ?? [],
  };
}

/** Whether to offer this person the MAP's approval: a MIDD lead holds the reviewer role. When the roles could not be
 *  read (`unreadable`) it is offered and the API decides, as it refuses a MAP approval without the role (T64). */
export function maySignMap(roles: readonly string[] | null | undefined, unreadable = false): boolean {
  return roles ? roles.includes("modeler-reviewer") : unreadable;
}
