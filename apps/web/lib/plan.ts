// P5 · model plan (plan §11, review layer L3): the plan page's types and the calls the canvas makes.
// The ModelPlan JSON is the record; the canvas only renders it and sends changes, each with a reason.

import { send, type Schema } from "@/lib/api";
import type { After } from "@/lib/hooks";

// The plan page as the API sends it (generated from the contract; the plan is the owner's ModelPlan model).
export type PlanView = Schema<"PlanPage">;
export type ModelPlan = Schema<"ModelPlan">;
export type Role = Schema<"Placement">["role"];
export type FitChoice = Schema<"FitChoice">;
export type Violation = Schema<"Violation">;
export type DiffRow = Schema<"DiffRow">;
export type OverallStudy = Schema<"OverallStudy">;
export type ParamNode = Schema<"ParamNode">;
// D-14: a change after the MAP was signed, pending until the MIDD lead signs it into a new MAP version.
export type Deviation = Schema<"Deviation">;

export const ROLE_LABEL: Record<Role, string> = {
  S1: "S1 · IV disposition", S2: "S2 · oral absorption", S3: "S3 · formulation / fed",
  S5: "S5 · external validation", S6: "S6 · application",
  SELECTION: "selection · chooses between model alternatives (not final validation)", SUPPORTIVE: "supportive",
};

const project = (projectId: string) => ({ project_id: projectId });

/** What a change on the MAP makes stale (`useMutation`'s `After`): the plan, its review table, the blinding and the plan's
 *  versions the page reads; the inputs and the evidence, which leaving a value or a study out changes (read when next
 *  shown); and the step bar, drawn on the server, which the plan's state and the signature move. */
export const PLAN_CHANGED: After = {
  reads: ["/api/v1/projects/{project_id}/plan", "/api/v1/projects/{project_id}/plan:view", "/api/v1/projects/{project_id}/plan/review",
          "/api/v1/projects/{project_id}/blinding", "/api/v1/projects/{project_id}/artifacts/{kind}/{artifact_id}/history",
          "/api/v1/projects/{project_id}/steps", "/api/v1/projects/{project_id}/inputs", "/api/v1/projects/{project_id}/evidence"],
  server: true,
};

// The canvas's changes, each a typed route; the page reads the plan with useResource and runs these with useMutation.
export const planApi = {
  place: (projectId: string, studyId: string, role: Role, reason: string, dryRun = false) =>
    send("put", "/api/v1/projects/{project_id}/plan/placements/{study_id}", { project_id: projectId, study_id: studyId },
         { role, reason }, dryRun ? { dry_run: "true" } : undefined),
  // a study a person placed, given back to the MS-01 default (the console redesign's slice 5); a dry run first says what
  // it would change, saving nothing
  unlock: (projectId: string, studyId: string, dryRun = false) =>
    send("post", "/api/v1/projects/{project_id}/plan/placements/{study_id}:unlock", { project_id: projectId, study_id: studyId },
         undefined, dryRun ? { dry_run: "true" } : undefined),
  fit: (projectId: string, parameter: string, fit: Schema<"FitRequest">) =>
    send("put", "/api/v1/projects/{project_id}/plan/fits/{parameter}", { project_id: projectId, parameter }, fit),
  unfit: (projectId: string, parameter: string, reason: string) =>
    send("post", "/api/v1/projects/{project_id}/plan/fits/{parameter}:remove", { project_id: projectId, parameter }, { reason }),
  hold: (projectId: string, parameter: string, reason: string) =>
    send("post", "/api/v1/projects/{project_id}/plan/fits/{parameter}:hold", { project_id: projectId, parameter }, { reason }),
  release: (projectId: string, parameter: string, reason: string) =>
    send("post", "/api/v1/projects/{project_id}/plan/fits/{parameter}:release", { project_id: projectId, parameter }, { reason }),
  // estimated parameters fitted as one, through one factor (PI-4 B2)
  group: (projectId: string, name: string, group: Schema<"GroupRequest">) =>
    send("put", "/api/v1/projects/{project_id}/plan/groups/{name}", { project_id: projectId, name }, group),
  ungroup: (projectId: string, name: string, reason: string) =>
    send("post", "/api/v1/projects/{project_id}/plan/groups/{name}:remove", { project_id: projectId, name }, { reason }),
  structure: (projectId: string, key: Schema<"StructureRequest">["key"], value: unknown, reason: string) =>
    send("put", "/api/v1/projects/{project_id}/plan/structure", project(projectId), { key, value, reason }),
  acknowledge: (projectId: string, violationId: string, reason: string) =>
    send("post", "/api/v1/projects/{project_id}/plan/violations/{violation_id}:acknowledge",
         { project_id: projectId, violation_id: violationId }, { reason }),
  decide: (projectId: string, proposalId: string, accept: boolean, reason: string) =>
    send("post", "/api/v1/projects/{project_id}/plan/proposals/{proposal_id}:decide",
         { project_id: projectId, proposal_id: proposalId }, { accept, reason }),
  layout: (projectId: string, layout: Schema<"LayoutRequest">["layout"]) =>
    send("put", "/api/v1/projects/{project_id}/plan/layout", project(projectId), { layout }),
  rebase: (projectId: string) => send("post", "/api/v1/projects/{project_id}/plan:rebase", project(projectId)),
  draft: (projectId: string) => send("post", "/api/v1/projects/{project_id}/plan:draft", project(projectId)),
  // T37: the simulated individuals' GFR and kidney blood flow, read from PK-Sim, set the GFR fraction's ceiling
  readKidneys: (projectId: string) => send("post", "/api/v1/projects/{project_id}/plan:read-kidneys", project(projectId)),
  sign: (projectId: string, note: string) => send("post", "/api/v1/projects/{project_id}/plan:sign", project(projectId), { note }),
  setBlinding: (projectId: string, on: boolean, reason: string) =>
    send("put", "/api/v1/projects/{project_id}/blinding", project(projectId), { on, reason }),
};

/** The validator's verdict for one target (study or parameter), the most severe first. */
export function violationsFor(view: PlanView, target: string): Violation[] {
  return view.violations.filter((v) => v.target === target).sort((a, b) => (a.severity === b.severity ? 0 : a.severity === "error" ? -1 : 1));
}

// --- the MAP's state, as the screen says it (T92) -------------------------------------------------------------------
// Everything here is read from the API's plan page (`GET /plan`, `plan:view`): the latest MAP (`map`, a version of
// `MAP/main` with its approvals), whether it carries a signature (`signed`), the deviations (D-14) with who, when,
// against which MAP and into which they were signed. Nothing the API says is counted or numbered again in the browser.

export type MapState = "draft" | "signed" | "changed";

/** The deviations not yet signed into a MAP version (the API's `deviations_pending` counts the same ones). */
export const pendingDeviations = (view: PlanView): Deviation[] => (view.deviations ?? []).filter((d) => !d.signature_id);

/** Draft: no MAP signed yet. Signed: the latest MAP is signed and current. Changed: signed, then the plan changed (a
 *  deviation waits for its signature, or the signed MAP is out of date). */
export function mapState(view: PlanView): MapState {
  if (!view.signed) return "draft";
  return view.deviations_pending > 0 || view.map?.status === "STALE" ? "changed" : "signed";
}

/** Who signed the latest MAP and when: its signed approval (one carrying a signature id), kept with the MAP version, so
 *  it shows after a reload too. */
export function mapSigner(view: PlanView): Schema<"ApprovalView"> | null {
  const signedOnes = (view.map?.approvals ?? []).filter((a) => a.signature_id);
  return signedOnes.length ? signedOnes[signedOnes.length - 1] : null;
}

/** The plan version the latest MAP was generated from (its `derived_from`): later versions changed the plan. */
export function signedPlanVersion(view: PlanView): number | null {
  return view.map?.derived_from.find((r) => r.kind === "model_plan")?.version ?? null;
}

/** The signed MAP is out of date and nothing waits for a signature: the plan changed by an edit that is no deviation
 *  (the canvas layout, inventory MAP-32). The API refuses a signature then ("signed and the plan has not changed since")
 *  while the step asks to sign again: there is nothing to sign, and the signed MAP stands for Run. */
export const nothingToSign = (view: PlanView) =>
  Boolean(view.signed) && view.deviations_pending === 0 && view.map?.status === "STALE" && view.artifact.status !== "STALE";

/** Why the MAP cannot be signed now, in words (the first that applies); null when it can be. */
export function signBlock(view: PlanView): string | null {
  if (view.artifact.status === "STALE") return "The inputs or the brief changed since this plan: bring it up to date first";
  if (view.blocking > 0) return `Resolve or acknowledge the validator's ${view.blocking} open violation${view.blocking === 1 ? "" : "s"} first`;
  if (view.signed && view.deviations_pending === 0) return "The MAP is signed and no change waits for a signature";
  return null;
}
