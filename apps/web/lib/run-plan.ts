// The Run page's campaign start, as pure logic (T64, the owner 2026-12-10). `campaign:prepare` stages the MAP for the
// uploaded studies; the person reads what it holds before anyone signs it; only a MIDD lead (the reviewer role, as
// `plan:sign` and the API's `/signatures` require for a MAP's approval) signs it; the start then carries everything
// prepare staged, the model system of a multi-compound project included. That door stays on the old
// `/projects/{id}/campaigns` page until the T92 switch; the Run screen's start (below) runs the MAP signed on the MAP.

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

// --- the Run screen (T92, Screen 3): the start moved from the MAP, the campaign's address, what its numbers rest on ----

/** What the Run screen reads of the plan (`GET /plan:view`, the reader's route: `GET /plan` would make a default plan). */
export type PlanRead = {
  signed: boolean;
  artifact: { status: string; stale_reasons: string[] };
  map: {
    map_version?: number | null; version: number;
    approvals: { printed_name?: string; by?: string; at?: string }[];
    campaign?: Record<string, unknown> | null;
  } | null;
  deviations_pending: number;
};

/** Whether "Start the campaign" may run now and, when not, why and where that is settled (`map`: on the MAP; `campaign`:
 *  one under way; `loading`: the plan not read yet). `map` names the signed MAP the start runs and who signed it. */
export type StartState = {
  ready: boolean;
  waits: "map" | "campaign" | "loading" | null;
  why: string | null;
  map: { version: number; signer: string | null; at: string | null } | null;
  body: Schema<"CampaignStartRequest"> | null;
};

const IN_PROGRESS = ["QUEUED", "RUNNING", "ESCALATED", "AWAITING_SIGNATURE"];

/** A campaign that has not ended: queued, running, or stopped for a person's decision or signature (the API's
 *  `run_guard.UNDER_WAY`). */
export const inProgress = (status: string | null | undefined) => IN_PROGRESS.includes(status ?? "");

/** A campaign that has stopped for a person: nothing moves until they decide or sign. */
export const waitsOnPerson = (status: string | null | undefined) => status === "ESCALATED" || status === "AWAITING_SIGNATURE";

/** Why no other campaign of the project starts while this one has not ended: the one wording every start shows. The API
 *  refuses such a start too (409, `run_guard.one_campaign_at_a_time`). */
export function underWayWhy(c: { id: string; status: string }): string {
  const what = c.status === "ESCALATED" ? "waits on a decision: decide it first (a signed abort ends it)"
    : c.status === "AWAITING_SIGNATURE" ? "waits on a signature: sign or abort it first" : `is ${c.status.toLowerCase()}`;
  return `Campaign ${c.id} ${what}${waitsOnPerson(c.status) ? ";" : ":"} one campaign runs at a time.`;
}

/** The start of a campaign from the signed MAP (the call Review & sign made: `POST /campaigns` with the MAP's staged
 *  inputs), held back while the MAP is missing, unsigned, waits on deviations or is out of date, or a campaign is under
 *  way. The API checks the signature and the CPF again (`run_guard`); this only says why before the click. */
export function startState(plan: PlanRead | null, problem: string | null,
                           running: { id: string; status: string } | "unknown" | null): StartState {
  const wait = (waits: StartState["waits"], why: string, map: StartState["map"] = null): StartState =>
    ({ ready: false, waits, why, map, body: null });
  if (problem) {
    if (/no model plan yet/i.test(problem)) return wait("map", "No MAP yet: it is built from the sent inputs and signed on the MAP.");
    if (/^the (model )?inputs /i.test(problem)) return wait("map", `The MAP waits on the inputs: ${problem}.`);
    return wait("map", `The MAP could not be read: ${problem}.`);
  }
  if (!plan) return wait("loading", "Reading the MAP…");
  if (!plan.signed || !plan.map) return wait("map", "The MAP is not signed yet: the MIDD lead signs it on the MAP.");
  const approval = plan.map.approvals.at(-1);
  const version = plan.map.map_version ?? plan.map.version;
  const map = { version, signer: approval?.printed_name || approval?.by || null, at: approval?.at ?? null };
  const pending = plan.deviations_pending;
  if (pending > 0) {
    return wait("map", `MAP v${version} is signed, and ${pending} deviation${pending === 1 ? " waits" : "s wait"} for the MIDD lead's `
      + "signature on the MAP: until then the start would run what they change.", map);
  }
  if (plan.artifact.status === "STALE") {
    const reasons = plan.artifact.stale_reasons.join("; ");
    return wait("map", `MAP v${version} is out of date${reasons ? ` (${reasons})` : ""}: bring it up to date and sign it again on the MAP.`, map);
  }
  if (!plan.map.campaign) return wait("map", `MAP v${version} holds no staged campaign inputs: sign it again on the MAP.`, map);
  if (running === "unknown") {
    // the API refuses a second campaign beside one under way; the screen says so before the press, so it waits for the list
    return wait("campaign", "This project's campaigns could not be read, so whether one is under way is not known: the start "
      + "waits until they can be read.", map);
  }
  if (running) return wait("campaign", underWayWhy(running), map);
  return { ready: true, waits: null, why: null, map, body: plan.map.campaign as Schema<"CampaignStartRequest"> };
}

type EngineRead = { kind: string; command: string } | null | undefined;
type RealDataRead = Record<string, { judged: number; passable: boolean; [more: string]: unknown }>;
export type Evidence = { engine: "pksim" | "fixture" | "unidentified" | "unrecorded"; testOnly: string[]; label: string | null };

/** What produced a campaign's numbers (UX-05, R22): only a campaign recorded as run on PK-Sim, judged on real data, is
 *  evidence. A software fixture, an engine not identified as PK-Sim, and a record with no engine at all are labelled, as
 *  is a stage that judged data that is not real (TEST ONLY). `label` is the one line every result surface shows. */
export function evidenceOf(c: { engine?: EngineRead; realData?: RealDataRead }): Evidence {
  const engine: Evidence["engine"] = !c.engine ? "unrecorded" : c.engine.kind === "pksim" ? "pksim"
    : c.engine.kind === "software-fixture" ? "fixture" : "unidentified";
  const testOnly = Object.entries(c.realData ?? {}).filter(([, d]) => d.judged > 0 && !d.passable).map(([stage]) => stage);
  const label = engine === "fixture" ? "software fixture, not a PK-Sim result"
    : engine === "unidentified" ? "engine not identified as PK-Sim"
    : engine === "unrecorded" ? "engine not recorded, not shown to be a PK-Sim result"
    : testOnly.length ? "TEST ONLY: no real observed data" : null;
  return { engine, testOnly, label };
}

/** Why a failed or aborted campaign ended, from its stages' notes (the only place the runner says it): the stages that
 *  failed, aborted or stopped with a note, else the current stage's notes. Empty for a campaign that did not end so. */
export function failureCause(c: { status: string; currentStage: string; stages: { stage: string; status: string; notes?: string[] }[] }) {
  if (c.status !== "FAILED" && c.status !== "ABORTED") return [];
  const noted = c.stages.filter((s) => (s.notes ?? []).length > 0);
  const ended = noted.filter((s) => ["FAILED", "ABORTED", "ESCALATED"].includes(s.status));
  const at = ended.length ? ended : noted.filter((s) => s.stage === c.currentStage);
  return at.map((s) => ({ stage: s.stage, notes: s.notes ?? [] }));
}

/** A campaign on its project's Run screen (`?campaign=`, `&tab=`), or the Run screen itself. */
export function runHref(projectId: string, campaignId?: string, tab?: string): string {
  const base = `/projects/${encodeURIComponent(projectId)}/run`;
  if (!campaignId) return base;
  return `${base}?campaign=${encodeURIComponent(campaignId)}${tab ? `&tab=${encodeURIComponent(tab)}` : ""}`;
}

/** Where a campaign is shown: its project's Run screen, or its own page when it has no project (a reference run). */
export function campaignHref(c: { id: string; project?: string | null }): string {
  return c.project ? runHref(c.project, c.id) : `/campaigns/${encodeURIComponent(c.id)}`;
}

/** The API lists a project's campaigns in the order they started (the store appends): the latest first. */
export function latestFirst<T>(campaigns: readonly T[]): T[] {
  return [...campaigns].reverse();
}
