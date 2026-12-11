"use client";

import { usePathname, useSearchParams } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";

import { InlineIssue, PageShell } from "@/components/kit";
import { Button } from "@/components/kit/Button";
import { Dialog } from "@/components/kit/Dialog";
import { TabPanel, Tabs } from "@/components/kit/Tabs";
import { ChangesSinceSigning } from "@/components/plan/Changes";
import { D3Dag, STUDY_MIME, StudyChip } from "@/components/plan/D3Dag";
import { D1Disposition, D2Absorption } from "@/components/plan/Diagrams";
import { PlanReadOnly } from "@/components/plan/ReadOnly";
import { SignPanel } from "@/components/plan/SignPanel";
import { Credibility, StudiesTable } from "@/components/review/Credibility";
import { EstimationPlan } from "@/components/review/EstimationPlan";
import { ReviewTable } from "@/components/review/ReviewTable";
import { Applications } from "@/components/review/Applications";
import { ValidationPlan } from "@/components/review/ValidationPlan";
import { offered, useAbilities } from "@/lib/abilities";
import type { Envelope, Schema } from "@/lib/api";
import { useMutation, useResource } from "@/lib/hooks";
import { PLAN_CHANGED, ROLE_LABEL, pendingDeviations, planApi, type PlanView, type Role, type Violation } from "@/lib/plan";
import { screenEyebrow } from "@/lib/screens";
import { readinessText } from "@/lib/words";
import { StepBlocked } from "@/components/kit/StepBlocked";

type Pending = { studyId: string; from: Role; to: Role; where: string; preview: Violation[] | null; problem: string | null;
                 deviation?: boolean };
type Unlocking = { studyId: string; preview: Schema<"PlacementPreview"> | null; problem: string | null };
const TABS = ["D3 · development and validation", "D1 · disposition", "D2 · absorption and formulation"] as const;

// The MAP's tabs (T92 screen 2; the console redesign's slice 5, P-14): one part at a time, the signature above them.
// The tab is in the address (?tab=), and an old link to a section (#review-studies) opens its tab. The ids are kept from
// Review & sign (links, test ids); "Changes since signing" keeps the validator's id, which it now holds, and also opens
// as `?tab=changes`.
const REVIEW_TABS = [
  ["studies", "Plan"], ["inputs", "Inputs used"], ["estimation", "Estimation plan"],
  ["validation", "Validation plan"], ["applications", "Applications"], ["credibility", "Credibility and model risk"],
  ["validator", "Changes since signing"],
] as const;
type ReviewTab = (typeof REVIEW_TABS)[number][0];
const ALIASES: Record<string, ReviewTab> = { changes: "validator", plan: "studies" };
const asTab = (text: string | null | undefined): ReviewTab | null =>
  REVIEW_TABS.find(([id]) => id === text)?.[0] ?? (text ? ALIASES[text] ?? null : null);

/** What a dry run of a change says it changes: the study's role from what it is to what it would be. */
function RoleChange({ studyId, from, to, deviation }: { studyId: string; from: Role | null; to: Role; deviation: boolean }) {
  return (
    <p className="m-0" data-testid="change-what">
      <strong>What this changes:</strong> {studyId} {from ? <>from {ROLE_LABEL[from]} </> : null}to {ROLE_LABEL[to]}
      {deviation ? "; the signed MAP stands until the MIDD lead signs this deviation into a new MAP version." : "."}
    </p>
  );
}

/** "Back to the MS-01 default" (`:unlock`): a study a person placed is given back to the role MS-01 gives it. Its dry run
 *  says first what it changes and the validator's answer; nothing is saved until it is confirmed. */
function UnlockDialog({ view, unlocking, onConfirm, onCancel }: {
  view: PlanView; unlocking: Unlocking; onConfirm: () => Promise<string | null>; onCancel: () => void;
}) {
  const [error, setError] = useState<string | null>(null);
  const { studyId, preview } = unlocking;
  const now = view.overall_data.studies.find((s) => s.study_id === studyId)?.role ?? null;
  const back = (preview?.diff ?? []).some((d) => d.kind === "role" && d.target === studyId) ? null
    : view.diff.find((d) => d.kind === "role" && d.target === studyId)?.from as Role | undefined;
  // the validator's errors about this study (as a move's dialog says them): the plan's other open items stay on Validator
  const errors = (preview?.violations ?? []).filter((v) => v.severity === "error" && v.target === studyId);
  return (
    <Dialog title={`${studyId}: back to the MS-01 default`} size="narrow" onClose={onCancel} testId="unlock-dialog">
      <p className="muted mt-0">A person placed it; it goes back to the role MS-01 gives it, and its reason leaves the changes.</p>
      {unlocking.problem && <div className="banner err">{unlocking.problem}</div>}
      {!preview && !unlocking.problem && <p className="muted">checking…</p>}
      {preview && back && <RoleChange studyId={studyId} from={now} to={back} deviation={preview.deviation} />}
      {preview?.deviation && (
        <div className="banner warn mt-8" data-testid="unlock-deviation">The MAP is signed: this is a MAP deviation. It is recorded
          and applies only once the MIDD lead signs it into a new MAP version.</div>
      )}
      {preview && (errors.length === 0
        ? <div className="banner ok mt-8" data-testid="unlock-ok">No MS-01 rule is broken for {studyId} by it.</div>
        : <ul className="flags" data-testid="unlock-errors">{errors.map((v) => <li key={v.id}>{v.message}</li>)}</ul>)}
      {error && <div className="banner err mt-8">{error}</div>}
      <div className="dialog-actions">
        <button type="button" className="btn" onClick={onCancel}>Cancel</button>
        <Button type="button" className="btn primary" disabled={!preview} why={unlocking.problem ? "The check did not answer" : "Checking what it changes first"}
                data-testid="unlock-confirm" onClick={async () => setError(await onConfirm())}>Put it back</Button>
      </div>
    </Dialog>
  );
}

function DropDialog({ pending, onConfirm, onCancel }: { pending: Pending; onConfirm: (reason: string) => Promise<string | null>; onCancel: () => void }) {
  const [reason, setReason] = useState("");
  const [error, setError] = useState<string | null>(null);
  const mine = (pending.preview ?? []).filter((v) => v.target === pending.studyId || !["error"].includes(v.severity));
  const errors = mine.filter((v) => v.severity === "error");
  return (
    <Dialog title={`${pending.studyId}: ${ROLE_LABEL[pending.from]} → ${ROLE_LABEL[pending.to]}`} size="narrow" onClose={onCancel}
            testId="drop-dialog">
        <p className="muted mt-0">Dropped on {pending.where}. The validator&apos;s answer for this move:</p>
        {pending.preview !== null && <RoleChange studyId={pending.studyId} from={pending.from} to={pending.to}
                                                 deviation={pending.deviation ?? false} />}
        {pending.problem && <div className="banner err">{pending.problem}</div>}
        {pending.deviation && (
          <div className="banner warn" data-testid="move-deviation">The MAP is signed: this move is a MAP deviation. It is
            recorded and applies only once the MIDD lead signs it into a new MAP version.</div>
        )}
        {pending.preview === null && !pending.problem && <p className="muted">checking…</p>}
        {pending.preview !== null && (errors.length === 0
          ? <div className="banner ok" data-testid="move-ok">No MS-01 rule is broken by this move.</div>
          : <ul className="flags" data-testid="move-errors">{errors.map((v) => <li key={v.id}>{v.message}</li>)}</ul>)}
        {pending.preview && mine.filter((v) => v.severity === "warning" && !v.acknowledged).length > 0 && (
          <ul className="flags warn">{mine.filter((v) => v.severity === "warning" && !v.acknowledged).map((v) => <li key={v.id}>{v.message}</li>)}</ul>
        )}
        <label className="muted fs-13 mt-8" htmlFor="move-reason">Why (at least one sentence; it goes into the MAP)</label>
        <textarea id="move-reason" value={reason} onChange={(e) => setReason(e.target.value)} rows={3} className="w-full" data-testid="move-reason" />
        {error && <div className="banner err">{error}</div>}
        <div className="dialog-actions">
          <button type="button" className="btn" onClick={onCancel}>Cancel</button>
          <Button type="button" className="btn primary" disabled={reason.trim().length < 8} data-testid="move-confirm"
                  why={reason.trim() ? "Say why in a sentence (8 characters or more)" : "Type why first"}
                  onClick={async () => setError(await onConfirm(reason))}>
            {errors.length ? "Place it anyway (blocks signing)" : "Place it"}
          </Button>
        </div>
    </Dialog>
  );
}

/** D-15: whether external values are blinded, and the switch, offered to the MIDD lead who owns the project (the API's
 *  `PUT /blinding`: MiddLead and owner), with its reason on the audit chain; everyone else reads the state. */
function BlindingPanel({ projectId, mayToggle }: { projectId: string; mayToggle: boolean }) {
  const { data: state } = useResource("/api/v1/projects/{project_id}/blinding", { project_id: projectId });
  const { run } = useMutation();
  const [reason, setReason] = useState("");
  const [error, setError] = useState<string | null>(null);
  if (!state) return null;
  return (
    <div data-testid="blinding" className="fs-12">
      <h3>Blinding</h3>
      <p className="muted m-0-0-4">
        {state.map_signed ? "Lifted: the MAP is signed." : state.on
          ? `On — ${state.blinded.length} external stud${state.blinded.length === 1 ? "y's" : "ies'"} values withheld until the MAP is signed.`
          : "Off — external values are visible."} <span className="muted">({state.source}{state.reason ? `: ${state.reason}` : ""})</span>
      </p>
      {!state.map_signed && mayToggle && (
        <div className="row gap-4">
          <input placeholder="reason (MIDD lead)" aria-label="why turn blinding on or off" value={reason} onChange={(e) => setReason(e.target.value)} className="flex-1 minw-100" />
          <Button className="btn tiny" disabled={!reason.trim()} why={!reason.trim() && "Type a reason first"} data-testid="blinding-toggle" onClick={async () => {
            const { problem } = await run(() => planApi.setBlinding(projectId, !state.on, reason), PLAN_CHANGED);
            if (!problem) setReason("");
            setError(problem);
          }}>{state.on ? "Turn off" : "Turn on"}</Button>
        </div>
      )}
      {!state.map_signed && !mayToggle && <p className="muted m-0">The MIDD lead who owns the project turns it on or off.</p>}
      {error && <div className="banner err mt-4">{error}</div>}
    </div>
  );
}

/** The roles that change and sign a plan (the API's `deps.WRITE_ROLES`); any other role reads it. */
const WRITE_ROLES = ["modeler-curator", "modeler-reviewer"];

/** Step 2 of 3 · the MAP (T92; formerly Review & sign, redesign §3.3; plan §11; the console redesign's slice 5, P-14):
 *  the model analysis plan the MIDD lead signs before anything runs. The signature on top, as a panel (`SignPanel`: where
 *  the MAP stands, what blocks signing, what is signed and what the signature means); below it one tab at a time: the
 *  plan (the studies and their roles on the MS-01 canvas, the three diagrams, "Overall Data"), the inputs used with their
 *  sources, the estimation and validation plans (R4b), the applications, credibility and model risk (ICH M15: the risk
 *  beside the room's rating, the tier's acceptance criteria, the budget split, the limitations), and the changes since
 *  signing with the live validator and the changes from the MS-01 default. Role-true: a viewer or QA reads it through
 *  `plan:view`; a member who does not own the project reads it too (`useAbilities().change`); either way no edit is
 *  offered (`PlanReadOnly`). Signing is the MIDD lead's (`useAbilities().sign`), the blinding switch the MIDD lead's who
 *  owns it. The fitting strategist's signed fitting plan (FS-18) is to come as a tab of its own. */
export function PlanCanvas({ projectId, steps }: { projectId: string; steps?: ReactNode }) {
  // A viewer reads the plan through `plan:view`: `GET /plan` is a writer's (it makes the MS-01 default plan when there is
  // none), and a viewer got its 403 instead of the plan (redesign review R-S03). The roles are the API's own answer.
  // (unknown until /me answers; if /me fails, the writer's read runs and its own answer says what is wrong)
  const me = useResource("/api/v1/me", {}, { select: (d) => d.roles });
  const writer = me.data ? me.data.some((r) => WRITE_ROLES.includes(r)) : me.problem ? true : null;
  const abilities = useAbilities(projectId);
  const edit = useResource("/api/v1/projects/{project_id}/plan", { project_id: projectId },
                           { poll: (d) => d.running || d.kidney_running, enabled: writer === true });
  const read = useResource("/api/v1/projects/{project_id}/plan:view", { project_id: projectId },
                           { poll: (d) => d.running || d.kidney_running, enabled: writer === false });
  const page = writer === false ? read : edit;
  const review = useResource("/api/v1/projects/{project_id}/plan/review", { project_id: projectId },
                             { enabled: page.data !== null, poll: (d) => d.kidney.running });
  const mutation = useMutation();
  const pathname = usePathname();
  const search = useSearchParams();
  const [reviewTab, setReviewTab] = useState<ReviewTab>(() => asTab(search.get("tab")) ?? "studies");
  const [tab, setTab] = useState<(typeof TABS)[number]>(TABS[0]);
  const [pending, setPending] = useState<Pending | null>(null);
  const [unlocking, setUnlocking] = useState<Unlocking | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  // a link to a section of the one-page review (#review-studies, Inputs' blinded study) opens its tab
  useEffect(() => {
    const at = asTab(window.location.hash.replace(/^#review-/, ""));
    if (at) setReviewTab(at);
  }, []);
  // the tab in the address, the history entry replaced (as Inputs' areas): the page is the same, nothing is drawn again
  const showTab = (t: ReviewTab) => {
    setReviewTab(t);
    window.history.replaceState(null, "", `${pathname}?tab=${t}`);
  };
  const view = page.data;
  // the plan's edits: a writing role (curator, reviewer) who owns the project; while the owner read answers, as it was
  const readOnly = writer === false || abilities.change === false;
  const head = { tone: "review" as const, steps, slim: true, eyebrow: screenEyebrow("map"), title: "MAP" };

  if (page.problem || !view) {
    return (
      <PageShell {...head}>
        {page.problem && /^the (model )?inputs /i.test(page.problem)
          // the plan is made from ready inputs (`inputs_ready`'s 409: not ready, not put together, changed, no CPF or no
          // study): say what the Data room still waits on and go there, in words, not an error on an empty page (OWN-8)
          ? <StepBlocked projectId={projectId} step="review" title="The MAP opens when the inputs are ready"
                         detail={page.problem} testId="plan-blocked" />
          : page.problem && writer === false && /no model plan yet/i.test(page.problem)
          ? <p className="muted" data-testid="plan-none-yet">No model plan yet. It is made once the inputs are ready, when a
              curator or a reviewer who owns the project opens the MAP.</p>
          : page.problem ? <div className="banner err" data-testid="plan-problem">{page.problem}</div>
          : <p className="muted">{writer === false ? "Reading the model plan…" : "Computing the MS-01 default plan…"}</p>}
      </PageShell>
    );
  }

  // a change to the plan, then the plan and the phase rail read again; answers the API's reason when it refused
  // a refusal because the inputs changed or are not ready (`inputs_ready`) is said in words, never as the API wrote it
  // ("S0 completeness (MS-01 §2.2); …": round 3, OWN-8); any other refusal reads as it came
  const apply = async <T,>(call: () => Promise<Envelope<T>>, ok?: string) => {
    const { problem } = await mutation.run(call, PLAN_CHANGED);
    if (!problem && ok) setMessage(ok);
    return problem ? readinessText(problem) : problem;
  };
  const onDrop = async (studyId: string, role: Role, where: string) => {
    if (readOnly) return;
    const from = view.overall_data.studies.find((s) => s.study_id === studyId)?.role ?? "SUPPORTIVE";
    setPending({ studyId, from, to: role, where, preview: null, problem: null });
    // the dry run saves nothing, so it is a plain call, not a change
    const env = await planApi.place(projectId, studyId, role, "preview of the move", true);
    const preview = env.data && "deviation" in env.data ? env.data : null;
    setPending((p) => p && p.studyId === studyId ? { ...p, preview: preview?.violations ?? null, problem: env.errors?.[0]?.message ?? null,
                                                      deviation: preview?.deviation ?? false } : p);
  };
  const onUnlock = async (studyId: string) => {
    setUnlocking({ studyId, preview: null, problem: null });
    // its dry run says what it changes first; nothing is saved
    const env = await planApi.unlock(projectId, studyId, true);
    const preview = env.data && "deviation" in env.data ? env.data : null;
    setUnlocking((u) => u && u.studyId === studyId ? { ...u, preview, problem: env.errors?.[0]?.message ?? null } : u);
  };
  const studies = view.overall_data.studies;
  const placed = new Set(studies.filter((s) => s.userLocked).map((s) => s.study_id));
  const openViolations = view.violations.filter((v) => v.severity === "error" || !v.acknowledged).length;
  const waiting = openViolations + pendingDeviations(view).length;
  const tabs = REVIEW_TABS.map(([id, label]) => ({
    id, label, testId: `review-tab-${id}`,
    ...(id === "studies" ? { count: studies.length, countLabel: "studies" } : {}),
    ...(id === "validator" && waiting ? { count: waiting, countLabel: "open" } : {}),
  }));
  const loading = <p className="muted">Loading the review…</p>;
  const problem = review.problem ? <InlineIssue severity="error">{readinessText(review.problem)}</InlineIssue> : null;

  return (
    <PlanReadOnly.Provider value={readOnly}>
    <PageShell
      {...head}
      lede={<>{view.plan.compound} · the model analysis plan the MIDD lead signs before anything runs. The plan starts as the
        MS-01 default; each change has a reason, and the MAP is generated from it and signed only when the validator has nothing open.</>}
      actions={<span className={`chip ${view.blocking ? "high" : "low"}`} data-testid="blocking-chip">
        {view.blocking ? `Validator: ${view.blocking} open violation${view.blocking === 1 ? "" : "s"}` : "Validator: no open violation"}</span>}
    >
      <SignPanel projectId={projectId} view={view} review={review.data} readOnly={readOnly} abilities={abilities} apply={apply}
                 run={mutation.run} showValidator={() => showTab("validator")} notice={message} />
      <div className="area-bar review-bar" data-testid="review-tabs">
        <Tabs label="Review sections" prefix="review" value={reviewTab} onChange={showTab} tabs={tabs} className="area-tabs" />
      </div>

      {reviewTab === "studies" && (
        <TabPanel prefix="review" id="studies">
          <section className="review-block" id="review-studies" aria-labelledby="review-studies-title">
            <h2 id="review-studies-title" className="sr-only">Studies and roles</h2>
            <div className="plan-layout">
              <aside className="overall-data panel" data-testid="overall-data" aria-label="Overall Data"
                     onDragOver={(e) => { if (!readOnly && e.dataTransfer.types.includes(STUDY_MIME)) e.preventDefault(); }}>
                <h2>Overall Data</h2>
                <p className="muted fs-12 mt-0">CPF v1 and the study catalog.{readOnly ? "" : " Drag a dataset onto a D3 node, an arrow or the training layer."}</p>
                <h3>Datasets ({studies.length})</h3>
                {studies.map((s) => (
                  <div key={s.study_id} className="overall-study">
                    <StudyChip s={s} view={view} />
                    <div className="muted fs-11">{s.route.replace("_", " ")} · {s.dose_mg} mg · {s.food_state} · {s.design} · n {s.n} → {s.role}</div>
                  </div>
                ))}
                <BlindingPanel projectId={projectId} mayToggle={!readOnly && offered(abilities.blinding)} />
                <h3>Dissolution</h3>
                {view.d2.dissolution.length ? view.d2.dissolution.map((d) => <div key={d.id} className="muted fs-12">◆ {d.label}</div>)
                  : <p className="muted fs-12">none</p>}
                <h3>CPF v1 ({view.overall_data.parameters.length})</h3>
                <ul className="param-list">
                  {view.overall_data.parameters.map((p) => (
                    <li key={p.id}><code>{p.id}</code> {typeof p.value === "number" ? +p.value.toPrecision(4) : String(p.value)} {p.unit ?? ""}</li>
                  ))}
                </ul>
              </aside>
              <section className="plan-main panel" aria-label="The MS-01 canvas">
                <div className="panel-head">
                  <div className="view-switch" role="group" aria-label="Diagram">
                    {TABS.map((t) => <button key={t} type="button" aria-pressed={tab === t} onClick={() => setTab(t)}>{t}</button>)}
                  </div>
                </div>
                <div className="panel-body">
                  {tab === TABS[0] && <D3Dag view={view} onDrop={onDrop}
                                             fixedLayout={Boolean(view.signed)}
                                             onLayout={(layout) => { if (!readOnly && !view.signed) void apply(() => planApi.layout(projectId, layout)); }} />}
                  {tab === TABS[1] && <D1Disposition view={view} onFit={(pid, fit) => apply(() => planApi.fit(projectId, pid, fit))}
                                                     onUnfit={(pid, reason) => apply(() => planApi.unfit(projectId, pid, reason))} />}
                  {tab === TABS[2] && <D2Absorption view={view} onFit={(pid, fit) => apply(() => planApi.fit(projectId, pid, fit))}
                                                    onUnfit={(pid, reason) => apply(() => planApi.unfit(projectId, pid, reason))}
                                                    onStructure={(key, value, reason) => apply(() => planApi.structure(projectId, key, value, reason))} />}
                </div>
              </section>
            </div>
            <section className="panel" aria-labelledby="review-studies-table-title">
              <div className="panel-head"><h2 id="review-studies-table-title">Studies</h2></div>
              <div className="panel-body">
                {review.data ? <StudiesTable projectId={projectId} review={review.data} run={mutation.run} busy={mutation.busy}
                                             placed={placed} onUnlock={(id) => void onUnlock(id)} /> : problem ?? loading}
              </div>
            </section>
          </section>
        </TabPanel>
      )}
      {reviewTab === "inputs" && (
        <TabPanel prefix="review" id="inputs">
          <section className="review-block" id="review-inputs" aria-labelledby="review-inputs-title">
            <h2 id="review-inputs-title">Inputs used</h2>
            <p className="muted review-lede">Every value the model takes, with the source the CPF keeps.{readOnly ? "" : <> Exclude a value with a
              reason: the next source takes its place, and the plan asks to be brought up to date.</>}</p>
            {problem ?? (review.data ? <ReviewTable projectId={projectId} review={review.data} run={mutation.run} busy={mutation.busy} /> : loading)}
          </section>
        </TabPanel>
      )}
      {reviewTab === "estimation" && (
        <TabPanel prefix="review" id="estimation">
          <section className="review-block" id="review-estimation" aria-labelledby="review-estimation-title">
            <h2 id="review-estimation-title">Estimation plan</h2>
            <p className="muted review-lede">Each parameter fixed or estimated, its start value and source, and its bounds. Estimating one
              is a person&apos;s choice, with a reason; MS-01&apos;s default bounds are proposed and the validator checks them.</p>
            {review.data ? <EstimationPlan projectId={projectId} review={review.data} apply={apply} /> : problem ?? loading}
          </section>
        </TabPanel>
      )}
      {reviewTab === "validation" && (
        <TabPanel prefix="review" id="validation">
          <section className="review-block" id="review-validation" aria-labelledby="review-validation-title">
            <h2 id="review-validation-title">Validation plan</h2>
            <p className="muted review-lede">What validates the model under this MAP, and what happens if it fails.</p>
            {review.data ? <ValidationPlan review={review.data} /> : problem ?? loading}
          </section>
        </TabPanel>
      )}
      {reviewTab === "applications" && (
        <TabPanel prefix="review" id="applications">
          <section className="review-block" id="review-applications" aria-labelledby="review-applications-title">
            <h2 id="review-applications-title">Applications</h2>
            <p className="muted review-lede">What S6 runs after validation, with its inputs, and what the campaign does with each application
              the brief names. One it cannot run yet is said here; acknowledged, it becomes a limitation of the MAP.</p>
            {review.data ? <Applications projectId={projectId} view={view} review={review.data} apply={apply} /> : problem ?? loading}
          </section>
        </TabPanel>
      )}
      {reviewTab === "credibility" && (
        <TabPanel prefix="review" id="credibility">
          <section className="review-block" id="review-credibility" aria-labelledby="review-credibility-title">
            <h2 id="review-credibility-title">Credibility and model risk (ICH M15)</h2>
            {review.data ? <Credibility projectId={projectId} view={view} review={review.data} apply={apply} /> : problem ?? loading}
          </section>
        </TabPanel>
      )}
      {reviewTab === "validator" && (
        <TabPanel prefix="review" id="validator">
          <ChangesSinceSigning projectId={projectId} view={view}
                               onAcknowledge={(id, reason) => apply(() => planApi.acknowledge(projectId, id, reason))}
                               onDecide={(id, accept, reason) => apply(() => planApi.decide(projectId, id, accept, reason))} />
        </TabPanel>
      )}
      {pending && (
        <DropDialog pending={pending} onCancel={() => setPending(null)}
                    onConfirm={async (reason) => {
                      const error = await apply(() => planApi.place(projectId, pending.studyId, pending.to, reason));
                      if (!error) setPending(null);
                      return error;
                    }} />
      )}
      {unlocking && (
        <UnlockDialog view={view} unlocking={unlocking} onCancel={() => setUnlocking(null)}
                      onConfirm={async () => {
                        const error = await apply(() => planApi.unlock(projectId, unlocking.studyId),
                                                  `${unlocking.studyId} is back on its MS-01 default role.`);
                        if (!error) setUnlocking(null);
                        return error;
                      }} />
      )}
    </PageShell>
    </PlanReadOnly.Provider>
  );
}
