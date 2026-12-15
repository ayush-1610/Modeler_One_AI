import Link from "next/link";

import { AutoRefresh } from "@/components/AutoRefresh";
import { CampaignMonitor } from "@/components/campaign/CampaignMonitor";
import { EscalationBanner } from "@/components/campaign/EscalationBanner";
import { EvidenceChips } from "@/components/campaign/FixtureChip";
import { RunStart } from "@/components/campaign/RunStart";
import { WhenStartWaits } from "@/components/campaign/WhenStartWaits";
import { RunCampaignButton } from "@/components/RunCampaignButton";
import { ApiProblem, Hero } from "@/components/kit";
import { RiskBadge } from "@/components/kit/Badge";
import { Panel } from "@/components/kit/Panel";
import { ProjectReadOnlyNotice } from "@/components/kit/ReadOnlyNotice";
import { StatusIndicator } from "@/components/kit/StatusIndicator";
import { StepBlocked } from "@/components/kit/StepBlocked";
import { preloadSteps, StepWaiting } from "@/components/kit/StepWaiting";
import { serverGet } from "@/lib/api";
import { headerRisk } from "@/lib/rated-risk";
import { getCampaign, getCampaignList, getEscalations, getProject, getStudies } from "@/lib/reads";
import { campaignHref, inProgress, latestFirst, runHref, underWayWhy, waitsOnPerson } from "@/lib/run-plan";
import { screenHref } from "@/lib/screens";
import { valueWord } from "@/lib/words";

// The Run screen (T92, Screen 3 of three: Data room → MAP → Run; before, `/projects/{id}/campaigns` and the campaign's
// own page). In order: the readiness line and "Start the campaign" (moved from the MAP, owner only, no signature here:
// the MAP is signed on the MAP); this project's campaigns, latest first; the campaign chosen in the address
// (`?campaign=`, the latest by default) through the monitor its own page shows (status, engine, the fixture and TEST
// ONLY labels, the waiting decision, the tabs Stages · Fit · Rounds · Feedback · Prediction · Report and delivery); and
// the questions of interest with where each stands (from the retired Overview). The campaign's own page stays for a
// campaign with no project (a reference run).
// Every element of the old Run page is kept here too while the owner decides what it gives up (the owner's hold,
// 2026-12-11; D3 undecided): the "Waiting on you" line, the read-only notice, the uploaded studies' one-click prepare,
// sign and start (RunCampaignButton) or what it waits on, and the observed studies.

const minutes = (s: number) => `${Math.floor(s / 60)} min`;
const count = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;

function points(study: { profile?: { times: number[] } | null }) {
  return study.profile?.times?.length ?? 0;
}

export default async function RunPage({ params, searchParams }: {
  params: Promise<{ projectId: string }>; searchParams: Promise<{ campaign?: string; tab?: string }>;
}) {
  const { projectId } = await params;
  const { campaign: asked, tab } = await searchParams;
  preloadSteps(projectId); // the "Waiting on you" line's read runs beside the page's own
  const [live, liveList, liveBrief, liveStudies, liveEscalations] = await Promise.all([
    getProject(projectId),
    getCampaignList(projectId),
    serverGet("/api/v1/projects/{project_id}/brief", { project_id: projectId }),
    getStudies(projectId),
    // only for what cannot be read (UX-08, the Overview's notices, here before the Overview retires); the decisions
    // themselves are the flash bar's and the campaign's banner
    getEscalations(),
  ]);
  const project = live.data;
  if (!project) {
    return (
      <main>
        <Hero tone="run" title="Run" />
        <ApiProblem problem={live.problem ?? `Project ${projectId} does not exist.`} />
      </main>
    );
  }
  // the model risk a person rated (UX-04, R01); never `project.risk`, the API's assumed "medium"
  const risk = headerRisk(liveBrief, project);
  const campaigns = latestFirst(liveList.data?.campaigns ?? []);
  const unreadable = liveList.data?.unreadable ?? [];
  const underWay = campaigns.find((c) => inProgress(c.status)) ?? null;
  const shownId = asked || campaigns[0]?.id || null;
  const shown = shownId ? await getCampaign(shownId) : null;
  const c = shown?.data ?? null;
  const ours = c !== null && c.project === project.id;
  const questions = project.questions ?? [];
  // the old Run page's door (kept while D3 is undecided): "Prepare the plan" stages the uploaded studies
  // (campaign:prepare); a Data-room project's studies come from its inputs and run from the MAP signed on the MAP
  const studies = liveStudies.data;
  const uploaded = (studies ?? []).filter((s) => (s.source ?? "upload") === "upload");
  const compound = project.compounds[0] ?? "";
  const question = questions[0];
  const runnable = Boolean(question && compound && uploaded.length > 0);
  // the list refreshes with the campaign shown while that one runs (its monitor's own refresh); while another of this
  // project's campaigns runs, the screen refreshes for it
  const refreshForOther = Boolean(underWay && !waitsOnPerson(underWay.status) && !(ours && inProgress(c!.status) && !waitsOnPerson(c!.status)));

  return (
    <main className="run-screen" data-testid="run-screen">
      <Hero tone="run" title="Run"
            lede="Start the campaign on the signed MAP, follow it stage by stage, decide where it stops, and take its report and package."
            actions={<span data-testid="run-risk">{risk.problem ? <span className="chip neutral" title={risk.problem}>risk not read</span> : <RiskBadge rating={risk.tier} />}</span>} />
      <StepWaiting projectId={project.id} current="run" />
      {/* shared with the person to read: said once, and "Prepare the plan" is shown disabled (UX-09) */}
      <ProjectReadOnlyNotice projectId={project.id} />
      {liveStudies.problem && <ApiProblem problem={liveStudies.problem} />}

      {/* the list unread: whether a campaign is under way is not known, so the start waits (the API refuses a second one) */}
      <RunStart projectId={project.id}
                running={liveList.problem ? "unknown" : underWay ? { id: underWay.id, status: underWay.status } : null} />

      {/* the owner, 2026-12-12: the old card only while the new start still waits on the MAP (WhenStartWaits) */}
      {!runnable && !liveStudies.problem && (
        <WhenStartWaits projectId={project.id}
                        running={liveList.problem ? "unknown" : underWay ? { id: underWay.id, status: underWay.status } : null}>
        {/* the old Run page's card: what the uploaded studies' start lacks, in words, and the way there */}
        <StepBlocked projectId={project.id} step="run" title="A campaign can run once these are in place" testId="run-blocked"
                     fallback={(
                       <>
                         <ul>
                           {!question && <li>a question of interest (set on Start)</li>}
                           {!compound && <li>a compound with its parameter framework</li>}
                           {!(studies && studies.length) && <li>at least one observed study to fit and validate against (added on Inputs)</li>}
                         </ul>
                         <Link className="btn primary" href={`/projects/${project.id}/inputs?tab=studies`}>Go to Inputs</Link>
                       </>
                     )} />
        </WhenStartWaits>
      )}

      {runnable && (
        <Panel title="Run a modeling campaign" action={<span className="muted">MS-01 · S0 → S7</span>}>
          <p className="muted mt-0">
            Prepares the Model Analysis Plan from this project&apos;s CPF and {uploaded.length} observed
            study(ies) for you to read; a MIDD lead signs it (Part 11), then the stage loop runs on the OSP engine —
            building the model, simulating, scoring it against the acceptance tier, and either passing or stopping to
            ask you for a signed decision, on whatever page you are on.
          </p>
          <RunCampaignButton projectId={project.id} questionId={question!.id} compound={compound}
                             held={underWay ? underWayWhy(underWay) : null} openAt={`${runHref(project.id)}?campaign=`} />
        </Panel>
      )}

      <Panel title="Observed studies" action={<Link className="btn" href={`/projects/${project.id}/inputs?tab=studies`}>Add data</Link>}>
        {studies && studies.length > 0 ? (
          <table data-testid="overview-studies">
            <thead><tr><th>Study</th><th>Route</th><th className="num">Dose</th><th className="num">Points</th><th>From</th></tr></thead>
            <tbody>
              {/* a summary: the first ten; the whole list, sortable and filtered, is on Inputs (audit item 11) */}
              {studies.slice(0, 10).map((s) => (
                <tr key={s.study_id} data-testid={`overview-study-${s.study_id}`}>
                  <td>{s.study_id}</td>
                  <td>{s.route ? valueWord(s.route) : "—"}</td>
                  <td className="num">{s.dose_mg} mg</td>
                  <td className="num">{s.blinded ? <span className="muted">blinded</span> : points(s)}</td>
                  <td>{s.source === "inputs" ? <Link href={`/projects/${project.id}/inputs?tab=studies`}>Inputs</Link>
                    : <span className="muted">uploaded</span>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : null}
        {studies && studies.length > 10 && (
          <p className="muted m-8-0-0 fs-13" data-testid="overview-studies-more">
            10 of {studies.length} studies shown.{" "}
            <Link href={`/projects/${project.id}/inputs?tab=studies`}>All {studies.length} studies on Inputs →</Link>
          </p>
        )}
        {studies && studies.length > 0 ? null : (
          <p className="muted m-0">
            No observed data yet. Use <strong>Add data</strong> to upload a clinical profile — a campaign
            needs at least one study to fit and validate against.
          </p>
        )}
      </Panel>

      <section className="panel" aria-labelledby="run-campaigns-title" data-testid="run-campaigns">
        <div className="panel-head"><h2 id="run-campaigns-title">This project&apos;s campaigns</h2><span className="grow" />
          {campaigns.length > 0 && <span className="muted fs-13">latest first</span>}</div>
        <div className="panel-body">
          {liveList.problem && <ApiProblem problem={liveList.problem} />}
          {/* what cannot be read, named rather than dropped (UX-08, R07; the Overview's notices, in its words): a decision
              may wait in an escalation that does not read, and the latest campaign may be one that does not */}
          {liveEscalations.problem && <p className="banner warn m-0-0-8" role="status" data-testid="run-escalations-problem">
            The escalations could not be read ({liveEscalations.problem}): a decision waiting on you may not be listed.</p>}
          {liveEscalations.unreadable > 0 && <p className="banner warn m-0-0-8" role="status" data-testid="run-escalations-unreadable">
            {count(liveEscalations.unreadable, "escalation cannot be read", "escalations cannot be read")}: one may wait on a
            decision here.</p>}
          {unreadable.length > 0 && (
            <p className="banner warn m-0-0-8" role="status" data-testid="run-campaigns-unreadable">
              {count(unreadable.length, "campaign cannot be read", "campaigns cannot be read")}: the latest may not be the one
              shown. Stored in a shape this version cannot read: {unreadable.map((u, i) => <span key={u.id}>{i > 0 && "; "}
                <code>{u.id}</code>{u.problems.length > 0 && <> ({u.problems.join(", ")})</>}</span>)}.
            </p>
          )}
          {campaigns.length > 0 ? (
            <div className="tbl-scroll">
              <table>
                <thead><tr><th scope="col">Campaign</th><th scope="col">Status</th><th scope="col">Current stage</th>
                  <th scope="col">Compound</th><th scope="col" className="num">Time used</th><th scope="col">Its own page</th></tr></thead>
                <tbody>
                  {campaigns.map((row, i) => (
                    <tr key={row.id} data-testid={`run-row-${row.id}`} className={row.id === shownId ? "current" : undefined}>
                      <td><Link href={runHref(project.id, row.id)} prefetch={false} scroll={false}
                                aria-current={row.id === shownId ? "true" : undefined}><code>{row.id}</code></Link>
                        {/* the Overview's "Latest campaign" (OV-14), here: the first row */}
                        {i === 0 && <span className="chip neutral ml-8" data-testid="run-latest">latest</span>}
                        {row.id === shownId && <span className="muted fs-13" data-testid="run-row-shown"> · shown below</span>}</td>
                      <td>{row.status ? <StatusIndicator status={row.status} /> : "—"} <EvidenceChips campaign={row} /></td>
                      <td>{row.currentStage}</td>
                      <td>{row.compound}</td>
                      <td className="num tnum">{minutes(row.elapsedSeconds)} of {minutes(row.budgetSeconds)}</td>
                      {/* the campaign's own page, as the old Run page linked it (kept while the owner decides) */}
                      <td><Link href={`/campaigns/${encodeURIComponent(row.id)}`} prefetch={false} aria-label={`Campaign ${row.id} on its own page`}>
                        Open</Link></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : !liveList.problem && (
            <p className="muted m-0" data-testid="run-campaigns-none">
              {unreadable.length > 0 ? "No campaign that can be read." : <>No campaign has run in this project yet. Once the MIDD
                lead has signed the MAP, the project&apos;s owner starts it above with <strong>Start the campaign</strong>; it then
                shows here, stage by stage.</>}
            </p>
          )}
        </div>
      </section>

      {shownId && !c && (
        shown?.notFound ? (
          <section data-testid="run-campaign">
            <div className="banner warn" data-testid="campaign-pending">
              Campaign <code>{shownId}</code> is not recorded yet. A campaign you have just started appears within a few
              seconds; this screen checks again on its own. If it never appears, the API log says why it did not start.
            </div>
            <AutoRefresh active />
          </section>
        ) : (
          <div className="banner err" role="alert" data-testid="run-campaign-problem">
            Campaign <code>{shownId}</code>: {shown?.problem ?? "it could not be read."}
          </div>
        )
      )}

      {c && !ours && (
        <div className="banner warn" data-testid="run-campaign-elsewhere">
          Campaign <code>{c.id}</code> is not one of this project&apos;s campaigns.{" "}
          <Link href={campaignHref(c)} prefetch={false}>Open it on its own page</Link>.
        </div>
      )}

      {c && ours && (
        <section aria-labelledby="run-campaign-title" data-testid="run-campaign">
          <div className="spread mb-8 flex-wrap gap-8">
            <div>
              <h2 id="run-campaign-title" className="m-0">The campaign: {c.compound} <code className="fs-13">{c.id}</code></h2>
              {c.question && <p className="muted m-0">{c.question}</p>}
            </div>
            <div className="row gap-6 flex-wrap">
              {c.status && <span data-testid="campaign-status"><StatusIndicator status={c.status} /></span>}
              <EvidenceChips campaign={c} /><RiskBadge rating={c.modelRisk} />
            </div>
          </div>
          {c.status === "ESCALATED" && <EscalationBanner campaignId={c.id} status={c.status} stage={c.currentStage} />}
          <CampaignMonitor campaign={c} tab={tab} tabHref={(t) => runHref(project.id, c.id, t)} on="run" />
        </section>
      )}

      <AutoRefresh active={refreshForOther} />

      <section className="panel" aria-labelledby="run-questions-title" data-testid="run-questions">
        <div className="panel-head"><h2 id="run-questions-title">Questions of interest</h2><span className="grow" />
          <span className="muted fs-13">where each stands</span></div>
        <div className="panel-body">
          {questions.length === 0 ? (
            <p className="muted m-0">No question of interest yet: it is set in the{" "}
              <Link href={`${screenHref(encodeURIComponent(project.id), "dataroom")}?section=question`} prefetch={false}>Data room</Link>.</p>
          ) : (
            <div className="tbl-scroll">
              <table>
                <thead><tr><th scope="col">Question</th><th scope="col">Application</th><th scope="col">Model risk</th>
                  <th scope="col">Stage</th><th scope="col" className="num">Failing criteria</th></tr></thead>
                <tbody>
                  {questions.map((q) => (
                    <tr key={q.id}>
                      <td>{q.question}</td>
                      <td>{q.application}</td>
                      <td><RiskBadge rating={q.modelRisk} /></td>
                      <td>{q.stage}</td>
                      <td className="num">{q.failingCriteria > 0 ? <span className="chip high">{q.failingCriteria}</span> : "0"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </section>
    </main>
  );
}
