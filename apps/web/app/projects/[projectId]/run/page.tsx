import Link from "next/link";

import { AutoRefresh } from "@/components/AutoRefresh";
import { CampaignMonitor } from "@/components/campaign/CampaignMonitor";
import { EscalationBanner } from "@/components/campaign/EscalationBanner";
import { EvidenceChips } from "@/components/campaign/FixtureChip";
import { RunStart } from "@/components/campaign/RunStart";
import { ApiProblem, Hero } from "@/components/kit";
import { RiskBadge } from "@/components/kit/Badge";
import { StatusIndicator } from "@/components/kit/StatusIndicator";
import { serverGet } from "@/lib/api";
import { headerRisk } from "@/lib/rated-risk";
import { getCampaign, getCampaignList, getProject } from "@/lib/reads";
import { campaignHref, inProgress, latestFirst, runHref } from "@/lib/run-plan";
import { screenHref } from "@/lib/screens";

// The Run screen (T92, Screen 3 of three: Data room → MAP → Run; before, `/projects/{id}/campaigns` and the campaign's
// own page). In order: the readiness line and "Start the campaign" (moved from the MAP, owner only, no signature here:
// the MAP is signed on the MAP, D3); this project's campaigns, latest first; the campaign chosen in the address
// (`?campaign=`, the latest by default) through the monitor its own page shows (status, engine, the fixture and TEST
// ONLY labels, the waiting decision, the tabs Stages · Fit · Rounds · Feedback · Prediction · Report and delivery); and
// the questions of interest with where each stands (from the retired Overview). The campaign's own page stays for a
// campaign with no project (a reference run).

const minutes = (s: number) => `${Math.floor(s / 60)} min`;

export default async function RunPage({ params, searchParams }: {
  params: Promise<{ projectId: string }>; searchParams: Promise<{ campaign?: string; tab?: string }>;
}) {
  const { projectId } = await params;
  const { campaign: asked, tab } = await searchParams;
  const [live, liveList, liveBrief] = await Promise.all([
    getProject(projectId),
    getCampaignList(projectId),
    serverGet("/api/v1/projects/{project_id}/brief", { project_id: projectId }),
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
  // the list refreshes with the campaign shown while that one runs (its monitor's own refresh); while another of this
  // project's campaigns runs, the screen refreshes for it
  const live2 = Boolean(underWay && underWay.status !== "ESCALATED" && !(ours && inProgress(c!.status) && c!.status !== "ESCALATED"));

  return (
    <main className="run-screen" data-testid="run-screen">
      <Hero tone="run" title="Run"
            lede="Start the campaign on the signed MAP, follow it stage by stage, decide where it stops, and take its report and package."
            actions={<span data-testid="run-risk">{risk.problem ? <span className="chip neutral" title={risk.problem}>risk not read</span> : <RiskBadge rating={risk.tier} />}</span>} />

      <RunStart projectId={project.id} running={underWay ? { id: underWay.id, status: underWay.status } : null} />

      <section className="panel" aria-labelledby="run-campaigns-title" data-testid="run-campaigns">
        <div className="panel-head"><h2 id="run-campaigns-title">This project&apos;s campaigns</h2><span className="grow" />
          {campaigns.length > 0 && <span className="muted fs-13">latest first</span>}</div>
        <div className="panel-body">
          {liveList.problem && <ApiProblem problem={liveList.problem} />}
          {unreadable.length > 0 && (
            // named rather than dropped (R07): one of them may be the campaign someone is looking for
            <div className="banner warn mb-8" data-testid="run-campaigns-unreadable">
              {unreadable.length === 1 ? "One campaign of this project was" : `${unreadable.length} campaigns of this project were`} stored
              in a shape this version cannot read: {unreadable.map((u, i) => <span key={u.id}>{i > 0 && "; "}<code>{u.id}</code>
                {u.problems.length > 0 && <> ({u.problems.join(", ")})</>}</span>)}.
            </div>
          )}
          {campaigns.length > 0 ? (
            <div className="tbl-scroll">
              <table>
                <thead><tr><th scope="col">Campaign</th><th scope="col">Status</th><th scope="col">Current stage</th>
                  <th scope="col" className="num">Time used</th></tr></thead>
                <tbody>
                  {campaigns.map((row) => (
                    <tr key={row.id} data-testid={`run-row-${row.id}`} className={row.id === shownId ? "current" : undefined}>
                      <td><Link href={runHref(project.id, row.id)} prefetch={false} scroll={false}
                                aria-current={row.id === shownId ? "true" : undefined}><code>{row.id}</code></Link>
                        {row.id === shownId && <span className="muted fs-13" data-testid="run-row-shown"> · shown below</span>}</td>
                      <td>{row.status ? <StatusIndicator status={row.status} /> : "—"} <EvidenceChips campaign={row} /></td>
                      <td>{row.currentStage}</td>
                      <td className="num tnum">{minutes(row.elapsedSeconds)} of {minutes(row.budgetSeconds)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : !liveList.problem && (
            <p className="muted m-0" data-testid="run-campaigns-none">
              No campaign has run in this project yet. Once the MIDD lead has signed the MAP, the project&apos;s owner starts
              it above with <strong>Start the campaign</strong>; it then shows here, stage by stage.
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
          <CampaignMonitor campaign={c} tab={tab} tabHref={(t) => runHref(project.id, c.id, t)} />
        </section>
      )}

      <AutoRefresh active={live2} />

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
