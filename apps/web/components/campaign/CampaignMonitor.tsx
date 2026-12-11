import Link from "next/link";
import type { ReactNode } from "react";

import { AutoRefresh } from "@/components/AutoRefresh";
import { FoldError } from "@/components/FoldError";
import { PackageDownloads } from "@/components/PackageDownloads";
import { StatusIndicator } from "@/components/kit/StatusIndicator";
import { FeedbackDiagnosisView, FeedbackTimeline } from "@/components/campaign/Feedback";
import { EvidenceChips, FixtureChip } from "@/components/campaign/FixtureChip";
import { InfluenceHeatMap, LedgerTable } from "@/components/campaign/History";
import { VbeCard } from "@/components/campaign/Vbe";
import { OpenDecisionButton } from "@/components/campaign/OpenDecisionButton";
import { Chart } from "@/components/kit/Chart";
import { ApiProblem } from "@/components/kit";
import { SortableTable } from "@/components/kit/SortableTable";
import { getCampaignPackage } from "@/lib/reads";
import { evidenceOf, failureCause } from "@/lib/run-plan";
import { screenHref } from "@/lib/screens";
import type { CampaignDetail } from "@/lib/types";

// A campaign's monitor (P-16, the console redesign's slice 6; a component since T92, so the campaign's own page and its
// project's Run screen show the same thing): what it is and whether its numbers are PBPK evidence, said above
// everything (the fixture, engine and test-data banners stay, mandatory), how a failed or aborted campaign ended, then
// one part at a time in tabs whose choice is in the address (?tab=): the stages, the fit, the rounds, the
// external-validation feedback, the S6 prediction when there is one, and the S7 report and delivery
// (`GET /campaigns/{id}/package`). A waiting decision is asked from the flash bar above the page (EscalationPopup), the
// feedback tab's banner opening the same dialog. Raw run results (the "Runs" tab of the page inventory) wait for the
// multi-server deployment (R-N08), so no tab promises them. The page draws the campaign's head; this draws the rest.

// the stages in pipeline order, for sorting the round history by stage
const STAGE_ORDER = ["S0", "S1", "S2", "S3", "S4", "S5", "S6", "S7"];
export const CAMPAIGN_TABS = ["stages", "fit", "rounds", "feedback", "prediction", "package"] as const;
export type CampaignTab = (typeof CAMPAIGN_TABS)[number];
const TAB_LABEL: Record<CampaignTab, string> = {
  stages: "Stages", fit: "Fit", rounds: "Rounds", feedback: "Feedback", prediction: "Prediction", package: "Package",
};
// the Run screen names the S7 tab for what it holds (T92 spec, Screen 3); the campaign's own page keeps its words while
// the owner decides what the old pages give up (the owner's hold, 2026-12-11)
const RUN_LABEL: Partial<Record<CampaignTab, string>> = { package: "Report and delivery" };

function minutes(s: number) {
  return `${Math.floor(s / 60)} min`;
}

function Panel({ title, aside, children, testId }: { title: string; aside?: ReactNode; children: ReactNode; testId?: string }) {
  return (
    <section className="panel" data-testid={testId}>
      <div className="panel-head"><h2>{title}</h2><span className="grow" />{aside && <span className="muted fs-13">{aside}</span>}</div>
      <div className="panel-body">{children}</div>
    </section>
  );
}

/** The monitor below a campaign's head. `tabHref` gives each tab's address (the campaign page's `?tab=`, or the Run
 *  screen's `?campaign=…&tab=`), so a tab keeps the place it was opened from. `on` says which of the two it is drawn on:
 *  the Run screen's words and links (the MAP at `/map`), or the campaign page's as they were. */
export async function CampaignMonitor({ campaign: c, tab: asked, tabHref, on }: {
  campaign: CampaignDetail; tab?: string; tabHref: (tab: CampaignTab) => string; on: "run" | "campaign";
}) {
  const tabLabel = (t: CampaignTab) => (on === "run" ? RUN_LABEL[t] : undefined) ?? TAB_LABEL[t];
  const reportTitle = on === "run" ? "Report and delivery" : "Report and package";
  const planLink = on === "run"
    ? (c.project ? screenHref(encodeURIComponent(c.project), "map") : null)
    : `/projects/${encodeURIComponent(c.project)}/plan`;
  const gof = c.gof ?? [];
  const budgetPct = c.budgetSeconds > 0 ? Math.min(100, Math.round((c.elapsedSeconds / c.budgetSeconds) * 100)) : 0;
  // ICH M15 acceptance tiers: the stricter the model risk, the tighter the fold limit the model must meet.
  const foldLimit = c.modelRisk === "high" ? 1.25 : c.modelRisk === "low" ? 2 : 1.5;
  // Where that limit comes from (UX-06, R04/C40), said beside it and beside the AUC and Cmax verdicts it judges. The values
  // are copies of the acceptance ruleset's AUC/Cmax max_fold per tier (UNVERIFIED, SME-governed): this page does not read
  // the ruleset, so the label names it and no more. Drug-interaction ratios are judged otherwise (Guest at medium risk).
  const limitSource = ["low", "medium", "high"].includes(c.modelRisk) ? (
    <>the acceptance ruleset&apos;s AUC and Cmax limit for a {c.modelRisk} model risk, UNVERIFIED until the SME signs it
      {planLink && <>{" "}(<Link href={planLink} prefetch={false}>the plan</Link>)</>}</>
  ) : null;
  const rows = c.stages.flatMap((s) => s.rounds.map((r) => ({ stage: s.stage, ...r })));
  const prediction = c.prediction ?? null;
  const testOnly = Object.entries(c.realData ?? {}).filter(([, d]) => d.judged > 0 && !d.passable);
  const fmt = (v: number) => (Math.abs(v) >= 1000 ? v.toFixed(0) : v.toPrecision(3));
  const cycles = (c.cycle ?? 1) > 1; // a feedback cycle ran: rounds and changes say which cycle they belong to
  const feedbackCount = c.feedback?.length ?? 0;
  const evidence = evidenceOf(c);
  const cause = failureCause(c);
  const label = <EvidenceChips campaign={c} />;

  // the tabs this campaign has: Prediction only once S6 has given one
  const tabs = CAMPAIGN_TABS.filter((t) => t !== "prediction" || prediction);
  const tab: CampaignTab = tabs.find((t) => t === asked) ?? "stages";
  const count: Partial<Record<CampaignTab, ReactNode>> = {
    rounds: rows.length, feedback: c.feedbackPending ? "decision waiting" : feedbackCount || null,
  };
  // the package as the API answers it (its issues, its PK-Sim projects), read only on its tab
  const pkgLive = tab === "package" && c.package ? await getCampaignPackage(c.id) : null;
  const pkg = pkgLive?.data ?? null;

  return (
    <>
      <dl className="kv-list kv-inline" data-testid="campaign-facts">
        <dt>Campaign</dt><dd><code>{c.id}</code></dd>
        <dt>Acceptance</dt><dd>within {foldLimit}-fold at {c.modelRisk} model risk
          {limitSource && <span className="muted" data-testid="fold-limit-source">: {limitSource}</span>}
          {c.internalTargetPe != null && (
            <span data-testid="internal-target"> and, for the internal studies, |prediction error| ≤ {c.internalTargetPe} % (the signed MAP)</span>
          )}</dd>
        <dt>Current stage</dt><dd>{c.currentStage}</dd>
        {c.engine?.kind === "pksim" && <><dt>Engine</dt><dd>PK-Sim (<code>{c.engine.command}</code>)</dd></>}
        {!c.engine && <><dt>Engine</dt><dd>not recorded</dd></>}
      </dl>
      {c.engine && c.engine.kind !== "pksim" && (
        <div className="banner err mb-14" data-testid="engine-warning">
          {c.engine.kind === "software-fixture"
            ? <>Not a PBPK result: this campaign ran on a software test fixture (<code>{c.engine.command}</code>). Its
                curves are synthetic; it checks the software path only. Run on PK-Sim for model evidence.</>
            : <>The engine this campaign ran on is not identified as PK-Sim (<code>{c.engine.command}</code>). Treat
                its numbers as unverified.</>}
        </div>
      )}
      {evidence.engine === "unrecorded" && (
        // a record with no engine read as real before (T92): only a campaign recorded as run on PK-Sim is evidence
        <div className="banner err mb-14" data-testid="engine-warning">
          This campaign&apos;s record does not record the engine it ran on, so its numbers are not shown to be PK-Sim
          results. Treat them as unverified.
        </div>
      )}
      {testOnly.length > 0 && (
        <div className="banner err mb-14" data-testid="real-data-warning">
          <strong>TEST ONLY: no real observed data.</strong> {testOnly.map(([stage, d]) => `${stage}: ${d.label}`).join(" · ")}.
          {" "}A verdict judged on synthetic, illustrative or unrecorded data is not evidence; the S4/S5 evaluation cannot be
          signed in a project that is not exploratory.
          {/* the studies each stage judged on data that is not real, or could not judge (UX-05, R16), by the ids this page
              shows elsewhere (the influence map, the prediction): ids only, never a study's values (D-15) */}
          <ul className="list-plain mt-8" data-testid="real-data-studies">
            {testOnly.map(([stage, d]) => (
              <li key={stage} data-testid={`real-data-studies-${stage}`}>
                <strong>{stage}</strong>
                <span>
                  {d.notReal.length > 0 && <>not real data: {d.notReal.map((id, i) => <span key={id}>{i > 0 && ", "}<code>{id}</code></span>)}</>}
                  {d.notReal.length > 0 && d.notEvaluable.length > 0 && " · "}
                  {d.notEvaluable.length > 0 && <>not evaluable: {d.notEvaluable.map((id, i) => <span key={id}>{i > 0 && ", "}<code>{id}</code></span>)}</>}
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}
      {(c.status === "FAILED" || c.status === "ABORTED") && (
        // how it ended, from the stages' notes (the only place the runner says it; T92: before, a red chip and nothing)
        <div className="banner err mb-14" role="alert" data-testid="campaign-cause">
          <strong>The campaign {c.status === "FAILED" ? "failed" : "was aborted"} at {c.currentStage}.</strong>{" "}
          {cause.length > 0
            ? <ul className="list-plain mt-8">{cause.flatMap((s) => s.notes.map((n, i) => <li key={`${s.stage}-${i}`}>{s.stage}: {n}</li>))}</ul>
            : "Its stages recorded no cause; the API log says why."}
        </div>
      )}
      <AutoRefresh active={c.status === "RUNNING" || c.status === "QUEUED"} />

      <nav className="tabs page-tabs" aria-label="Campaign" data-testid="campaign-tabs">
        {tabs.map((t) => (
          <Link key={t} href={tabHref(t)} prefetch={false} scroll={false} aria-current={t === tab ? "page" : undefined}
                data-testid={`campaign-tab-${t}`}>
            {tabLabel(t)}{count[t] != null && count[t] !== 0 && <span className="tab-count">{count[t]}</span>}
          </Link>
        ))}
      </nav>

      {tab === "stages" && (
        <>
          <Panel title="Stages" aside={<>current: {c.currentStage} {label}</>} testId="panel-stages">
            <div className="tbl-scroll">
              <table data-testid="campaign-stages">
                <thead><tr><th scope="col">Stage</th><th scope="col">What it does</th><th scope="col">Status</th>
                  <th scope="col" className="num">Rounds</th></tr></thead>
                <tbody>
                  {c.stages.map((s) => (
                    <tr key={s.stage} className={s.stage === c.currentStage ? "current" : undefined} data-testid={`campaign-stage-${s.stage}`}>
                      <td><strong>{s.stage}</strong></td><td>{s.label}</td>
                      <td><StatusIndicator status={s.status === "PENDING" ? "PROPOSED" : s.status} /></td>
                      <td className="num">{s.rounds.length || "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {c.stages.some((s) => s.notes?.length) && (
              <ul className="stage-notes" aria-label="Stage notes">
                {c.stages.flatMap((s) =>
                  (s.notes ?? []).map((note, i) => (
                    <li key={`${s.stage}-${i}`}><span className="sn-stage">{s.stage}</span><span>{note}</span></li>
                  )),
                )}
              </ul>
            )}
          </Panel>
          <Panel title="Time budget" aside="the signed MAP's">
            <div className="spread mb-4">
              <span className="muted">Used</span>
              <span className="muted tnum">{minutes(c.elapsedSeconds)} / {minutes(c.budgetSeconds)} ({budgetPct}%)</span>
            </div>
            <div className="meter" role="meter" aria-label="Time budget used" aria-valuemin={0} aria-valuemax={100} aria-valuenow={budgetPct}>
              <span style={{ width: `${budgetPct}%` }} />
            </div>
          </Panel>
        </>
      )}

      {tab === "fit" && (
        <Panel title="Goodness of fit" aside={<>predicted against observed {label}</>} testId="panel-fit">
          <Chart series={gof} label="Goodness of fit: predicted and observed plasma concentrations" testId="gof-chart"
                 empty="No fit yet: the predicted and observed concentrations appear once a stage has run." />
        </Panel>
      )}

      {tab === "rounds" && (
        <>
          <Panel title="Round history" aside={<>each round&apos;s agreement with the observed data <FixtureChip engine={c.engine} /></>}>
            {/* sortable by its heads; the default is the order the rounds ran, the newest 20 shown first (audit item 11) */}
            {rows.length === 0 ? <p className="muted m-0">No round has run yet.</p> : (<>
              {limitSource && (
                <p className="muted fs-13 mt-0" data-testid="round-limit-source">AUC and Cmax are judged within {foldLimit}-fold: {limitSource}.</p>
              )}
              <SortableTable testId="round-history" label="Round history" noun="rounds" pageSize={20} tail
                             columns={[
                               { key: "stage", label: "Stage" },
                               ...(cycles ? [{ key: "cycle", label: "Cycle", numeric: true }] : []),
                               { key: "round", label: "Round", numeric: true }, { key: "action", label: "Action" },
                               { key: "auc", label: "AUC vs observed" }, { key: "cmax", label: "Cmax vs observed" },
                               { key: "judged", label: "Judged studies", className: "muted" }, { key: "verdict", label: "Verdict" },
                             ]}
                             rows={rows.map((r, i) => ({
                               key: String(i),
                               cells: [
                                 r.stage,
                                 ...(cycles ? [r.cycle ?? 1] : []),
                                 r.round,
                                 <code key="a">{r.action}</code>,
                                 <FoldError key="auc" ratio={r.aucGmfe ?? null} limit={foldLimit} label={`${r.stage} round ${r.round} AUC`} />,
                                 <FoldError key="cmax" ratio={r.cmaxGmfe ?? null} limit={foldLimit} label={`${r.stage} round ${r.round} Cmax`} />,
                                 <span key="j" title={Object.entries(r.realData?.byOrigin ?? {}).map(([o, n]) => `${o.toLowerCase().replace("_", " ")} ${n}`).join(", ")}>
                                   {r.realData ? `${r.realData.real} of ${r.realData.judged} real` : "—"}</span>,
                                 r.verdict === "passed" ? <span key="v" className="chip low">passed</span>
                                   : r.realData && r.realData.judged > 0 && !r.realData.passable ? <span key="v" className="chip high">{r.verdict}</span> : r.verdict,
                               ],
                               sort: [
                                 STAGE_ORDER.indexOf(r.stage) < 0 ? STAGE_ORDER.length : STAGE_ORDER.indexOf(r.stage),
                                 ...(cycles ? [r.cycle ?? 1] : []),
                                 r.round, r.action, r.aucGmfe ?? null, r.cmaxGmfe ?? null,
                                 r.realData ? r.realData.real : null, r.verdict ?? null,
                               ],
                             }))} />
            </>)}
          </Panel>
          {(c.ledger?.entries.length ?? 0) > 0 && (
            <Panel title="Model development history" aside="each parameter change and the verdicts it moved">
              <LedgerTable entries={c.ledger!.entries} />
            </Panel>
          )}
          {c.influence && c.influence.parameters.length > 0 && (
            <Panel title="Influence map" aside="parameters × studies">
              <InfluenceHeatMap map={c.influence} />
            </Panel>
          )}
        </>
      )}

      {tab === "feedback" && (
        <Panel title="External-validation feedback" aside={`cycle ${c.cycle ?? 1}`}>
          {!c.feedbackPending && feedbackCount === 0 && (
            <p className="muted m-0" data-testid="feedback-none">No external-validation feedback: S5 has not failed in this campaign.</p>
          )}
          {feedbackCount > 0 && <FeedbackTimeline decisions={c.feedback!} />}
          {c.feedbackPending && (
            <>
              <div className="banner warn m-8-0" data-testid="feedback-pending">
                External validation failed: a signed decision is needed — record a limitation, learn from the failing
                study, bring new evidence, or stop. <OpenDecisionButton campaignId={c.id} />
              </div>
              <FeedbackDiagnosisView diagnosis={c.feedbackPending} />
            </>
          )}
        </Panel>
      )}

      {tab === "prediction" && prediction && (
        <>
          <Panel title="Prediction" aside={<>what the validated model&apos;s predictions rest on {label}</>} testId="panel-prediction">
            {Object.entries(prediction.sensitivity ?? {}).length > 0 && (
              <div className="tbl-scroll">
                <table>
                  <caption className="sr-only">The most influential parameters of each study</caption>
                  <thead><tr><th scope="col">Study</th><th scope="col">Most influential parameter</th><th scope="col">PK parameter</th>
                    <th scope="col" className="num">Sensitivity</th></tr></thead>
                  <tbody>
                    {Object.entries(prediction.sensitivity ?? {}).flatMap(([study, ranked]) =>
                      ranked.slice(0, 3).map((r, i) => (
                        <tr key={`${study}-${i}`}>
                          <td>{i === 0 ? study : ""}</td><td><code>{r.parameter}</code></td><td>{r.pk_parameter}</td>
                          <td className="num">{r.value.toFixed(3)}</td>
                        </tr>
                      )),
                    )}
                  </tbody>
                </table>
              </div>
            )}
            {Object.entries(prediction.intervals ?? {}).length > 0 && (
              <div className="tbl-scroll mt-14">
                <table>
                  <caption className="sr-only">Prediction intervals</caption>
                  <thead><tr><th scope="col">Study</th><th scope="col">Quantity</th><th scope="col" className="num">5th percentile</th>
                    <th scope="col" className="num">Median</th><th scope="col" className="num">95th percentile</th><th scope="col" className="num">Runs</th></tr></thead>
                  <tbody>
                    {Object.entries(prediction.intervals ?? {}).flatMap(([study, pk]) =>
                      (["AUC", "Cmax"] as const).filter((q) => pk[q]?.n).map((q) => (
                        <tr key={`${study}-${q}`}>
                          <td>{q === "AUC" ? study : ""}</td><td>{q}</td>
                          <td className="num">{fmt(pk[q]!.p5)}</td><td className="num">{fmt(pk[q]!.p50)}</td>
                          <td className="num">{fmt(pk[q]!.p95)}</td><td className="num">{pk[q]!.n}</td>
                        </tr>
                      )),
                    )}
                  </tbody>
                </table>
              </div>
            )}
          </Panel>
          {prediction.vbe && <VbeCard vbe={prediction.vbe} />}
        </>
      )}

      {tab === "package" && (
        !c.package ? (
          <Panel title={reportTitle}>
            <p className="muted m-0" data-testid="package-none">No package yet: S7 writes the report and the package once the
              campaign reaches it.</p>
          </Panel>
        ) : !pkg ? (
          <Panel title={reportTitle}>
            <ApiProblem problem={pkgLive?.problem ?? "The package could not be read."} />
          </Panel>
        ) : (
          <Panel title={reportTitle} testId="campaign-package"
                 aside={<>{pkg.reproduction?.passes ? "reproduced" : "not reproduced"} {label}</>}>
            <p className="muted mt-0">
              {pkg.exportable
                ? "Every bundled simulation was re-run on a fresh engine and matched its recorded results, so the package is released."
                : "The re-run did not reproduce every recorded result, so the package is withheld; the report explains which table differed."}
            </p>
            <dl className="kv-list" data-testid="package-facts">
              <dt>Reproduction</dt>
              <dd>{pkg.reproduction?.passes
                ? <span className="chip low">reproduced · {String(pkg.reproduction.compared ?? "")} tables</span>
                : <span className="chip high">not reproduced</span>}</dd>
              <dt>Released</dt><dd>{pkg.exportable ? "yes" : "no: offered only when every bundled simulation re-runs identically"}</dd>
              {pkg.package_sha256 && <><dt>Package</dt><dd><code>sha256 {pkg.package_sha256.slice(0, 16)}…</code></dd></>}
              {pkg.data_bundle_sha256 && <><dt>Data bundle</dt><dd><code>sha256 {pkg.data_bundle_sha256.slice(0, 16)}…</code>
                {pkg.files ? ` · ${pkg.files} files` : ""}</dd></>}
              <dt>PK-Sim projects</dt>
              <dd data-testid="package-pksim">{pkg.pksim_projects.length
                ? <ul className="list-plain">{pkg.pksim_projects.map((p) => <li key={p}><code>{p}</code></li>)}</ul>
                : <span className="muted">none in the package</span>}
                {pkg.project_notes.length > 0 && <ul className="flags">{pkg.project_notes.map((n) => <li key={n}>{n}</li>)}</ul>}</dd>
            </dl>
            {pkg.report_issues.length > 0 && (
              <div className="tbl-scroll mt-14" data-testid="package-issues">
                <table>
                  <caption className="sr-only">What the report check found</caption>
                  <thead><tr><th scope="col">Issue</th><th scope="col">Where</th><th scope="col">Detail</th></tr></thead>
                  <tbody>
                    {pkg.report_issues.map((i, n) => (
                      <tr key={n}><td>{i.kind.replace(/_/g, " ")}</td><td><code>{i.location}</code></td><td>{i.detail}</td></tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            {pkg.report_notes.length > 0 && <ul className="flags mt-8">{pkg.report_notes.map((n) => <li key={n}>{n}</li>)}</ul>}
            <div className="mt-14"><PackageDownloads campaignId={c.id} artifacts={pkg.artifacts} label={evidence.label} /></div>
          </Panel>
        )
      )}
    </>
  );
}
