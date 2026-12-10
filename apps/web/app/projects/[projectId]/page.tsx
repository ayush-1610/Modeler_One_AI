import Link from "next/link";

import { FixtureChip } from "@/components/campaign/FixtureChip";
import { ApiProblem, Hero } from "@/components/kit";
import { ProjectNotices } from "@/components/project/ProjectNotices";
import { RiskBadge } from "@/components/kit/Badge";
import { StatusIndicator } from "@/components/kit/StatusIndicator";
import { serverGet } from "@/lib/api";
import { getAudit, getSteps, STEP_ROUTES, type StepRow } from "@/lib/pipeline";
import { STEP_NAME, standing, workItems } from "@/lib/portfolio";
import { headerRisk } from "@/lib/rated-risk";
import { getArchived, getCampaigns, getEscalations, getMe, getMembers, getProject } from "@/lib/reads";
import { auditSentence, stepReason } from "@/lib/words";

// A project's Overview (P-10, the console redesign's slice 3): where it stands and what to do next. Its address was the
// Run page's; Run is now /projects/{id}/campaigns, one click away in the side navigation and from the steps below.
// Nothing is decided here: each item links to the page where it is done. One primary action (UX-15, R14): the next step's
// button in the header; the steps table and "Waiting on you" do not repeat it. The activity is five sentences, each with
// its raw record one link away on History. Nothing is added here that the Data room's Overview could not hold (OJ1(a)).

const STATE_WORD: Record<StepRow["state"], string> = { done: "Done", needs_you: "Needs you", running: "Running", not_started: "Not started" };
const STATE_CLASS: Record<StepRow["state"], string> = { done: "low", needs_you: "medium", running: "brand", not_started: "neutral" };

export default async function ProjectOverview({ params }: { params: Promise<{ projectId: string }> }) {
  const { projectId } = await params;
  const [live, liveSteps, liveCampaigns, liveAudit, liveMembers, liveEscalations, liveMe, liveArchived, liveBrief] = await Promise.all([
    getProject(projectId), getSteps(projectId), getCampaigns(projectId), getAudit(projectId), getMembers(projectId),
    getEscalations(), getMe(), getArchived(projectId),
    serverGet("/api/v1/projects/{project_id}/brief", { project_id: projectId }),
  ]);
  const project = live.data;
  if (!project) {
    return (
      <main>
        <Hero title={projectId} />
        <ApiProblem problem={live.problem ?? `Project ${projectId} does not exist.`} />
      </main>
    );
  }
  const base = `/projects/${encodeURIComponent(project.id)}`;
  const steps = liveSteps.data;
  const st = standing(steps);
  const members = liveMembers.data;
  const campaigns = liveCampaigns.data ?? [];
  const latest = campaigns.at(-1) ?? null;
  const me = liveMe.data ? { user_id: liveMe.data.user_id, roles: liveMe.data.roles } : null;
  // the one primary action: the step that waits, as the header's button (R14)
  const nextHref = st.focus ? STEP_ROUTES[st.focus](encodeURIComponent(project.id)) : null;
  const allWork = workItems([{ ...project, steps: steps ?? undefined, owner: members?.owner ?? null, owner_name: members?.owner_name ?? null }],
                            liveEscalations.data ?? [], campaigns, me).filter((w) => w.projectId === project.id);
  // the header's button already says it: "Waiting on you" lists the rest
  const work = allWork.filter((w) => !(w.href === nextHref && w.what === st.next));
  // the audit read lists the newest first (project_api.get_audit); five sentences, the rest on History
  const events = (liveAudit.data?.events ?? []).slice(0, 5);
  const questions = project.questions ?? [];
  // until Start is done, a later step that has not begun does not open (as in the side navigation; page review 1)
  const startDone = (steps ?? []).find((x) => x.step === "start")?.state === "done";
  // the model risk a person rated (UX-04, R01): the brief's tier, where the Data room and Start save it, or a question's
  // rating; never `project.risk`, the API's assumed "medium"
  const risk = headerRisk(liveBrief, project);
  const locked = (s: StepRow) => !startDone && s.step !== "start" && s.state === "not_started";
  // a read that failed, or records it could not read, are named, never shown as nothing (UX-08, R07)
  const count = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;

  return (
    <main>
      <Hero title={project.name} testId="overview-head"
            lede={<>{project.compounds.join(", ") || "No compound yet"}{members?.owner_name ? <> · owned by <strong>{members.owner_name}</strong></> : null}</>}
            actions={<>
              {/* an exploratory project may sign TEST ONLY verdicts (plan §9.4, UX-05 R16): named where the project is */}
              {project.exploratory && <span className="chip medium" data-testid="exploratory-chip"
                title="Exploratory: its S4/S5 verdicts may rest on test data and stay labelled TEST ONLY">Exploratory</span>}
              <span data-testid="overview-risk">{risk.problem ? <span className="chip neutral" title={risk.problem}>risk not read</span> : <RiskBadge rating={risk.tier} />}</span>
              {nextHref && <Link className="btn primary" href={nextHref} data-testid="overview-next">{st.next}</Link>}
            </>} />
      <ProjectNotices project={project} members={members} archived={liveArchived.archived} />
      {liveArchived.problem && <div className="banner warn mb-16" role="status" data-testid="archived-unknown">
        Whether this project is archived could not be read ({liveArchived.problem}).</div>}
      {(liveSteps.problem || liveCampaigns.problem) && <ApiProblem problem={(liveSteps.problem ?? liveCampaigns.problem)!} />}

      <div className="home-cols">
        <div>
          <section className="tbl" aria-labelledby="steps-title" data-testid="overview-steps">
            <div className="tbl-head"><h2 id="steps-title">Steps</h2></div>
            <div className="tbl-scroll">
              <table>
                <thead><tr><th scope="col">Step</th><th scope="col">State</th><th scope="col">What it waits on</th><th scope="col">Open</th></tr></thead>
                <tbody>
                  {(steps ?? []).map((s, i) => (
                    <tr key={s.step} data-testid={`overview-step-${s.step}`}>
                      <td><strong>{i + 1} · {STEP_NAME[s.step]}</strong></td>
                      <td><span className={`chip ${STATE_CLASS[s.state]}`}>{STATE_WORD[s.state]}</span></td>
                      <td className="muted">{s.reasons[0] ? stepReason(s.reasons[0], s.formulation) : "—"}</td>
                      <td>{locked(s) ? <span className="muted" data-testid={`overview-step-${s.step}-locked`}>after Start</span>
                        : <Link href={STEP_ROUTES[s.step](encodeURIComponent(project.id))}>{s.state === "done" ? "View" : "Open"}</Link>}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {!steps && <div className="tbl-empty">The steps could not be read.</div>}
          </section>

          <section className="tbl" aria-labelledby="questions-title" data-testid="overview-questions">
            <div className="tbl-head"><h2 id="questions-title">Questions of interest</h2><span className="grow" /><Link href={STEP_ROUTES.start(encodeURIComponent(project.id))} data-testid="overview-edit-question">Edit the question</Link></div>
            {questions.length === 0 ? <div className="tbl-empty">No question of interest yet: edit the question to set one.</div> : (
              <div className="tbl-scroll">
                <table>
                  <thead><tr><th scope="col">Question</th><th scope="col">Application</th><th scope="col">Model risk</th><th scope="col">Stage</th><th scope="col" className="num">Failing criteria</th></tr></thead>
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
          </section>

          <section className="tbl" aria-labelledby="activity-title" data-testid="overview-activity">
            <div className="tbl-head"><h2 id="activity-title">Recent activity</h2><span className="grow" /><Link href={`${base}/history`}>Full history</Link></div>
            {liveAudit.problem ? <div className="tbl-empty">The audit trail could not be read ({liveAudit.problem}).</div>
              : events.length === 0 ? <div className="tbl-empty">Nothing recorded yet.</div> : (
                <div className="tbl-scroll">
                  <table>
                    <thead><tr><th scope="col">When</th><th scope="col">What happened</th><th scope="col"><span className="sr-only">Raw record</span></th></tr></thead>
                    <tbody>
                      {events.map((e) => (
                        // a sentence (UX-14, C17): the actor, action and record only, never a value (D-15); the raw
                        // record is behind the link, on History's audit trail (R14)
                        <tr key={e.seq} data-testid={`activity-${e.seq}`}>
                          <td className="nowrap">{e.occurred_at.slice(0, 16).replace("T", " ")}</td>
                          <td data-testid={`activity-said-${e.seq}`}>
                            {auditSentence({ ...e, resource_id: e.resource_id.startsWith(`${projectId}/`)
                              ? e.resource_id.slice(projectId.length + 1) : e.resource_id })}</td>
                          <td className="nowrap"><Link href={`${base}/history?tab=audit`} className="fs-12"
                                aria-label={`Raw record of entry ${e.seq}`}>Raw record</Link></td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
          </section>
        </div>
        <div>
          <section className="panel" aria-labelledby="open-title" data-testid="overview-open">
            <div className="panel-head"><h2 id="open-title">Waiting on you</h2></div>
            <div className="panel-body">
              {liveEscalations.problem && <p className="banner warn m-0-0-8" role="status" data-testid="overview-escalations-problem">
                The escalations could not be read ({liveEscalations.problem}): a decision waiting on you may not be listed.</p>}
              {liveEscalations.unreadable > 0 && <p className="banner warn m-0-0-8" role="status" data-testid="overview-escalations-unreadable">
                {count(liveEscalations.unreadable, "escalation cannot be read", "escalations cannot be read")}: one may wait on a
                decision here.</p>}
              {work.length === 0 ? <p className="muted m-0">{allWork.length > work.length ? "Nothing else waits on you." : "Nothing here waits on you."}</p> : (
                <ul className="list-plain">
                  {work.map((w) => <li key={w.key}><Link href={w.href}>{w.what}</Link><span className="muted fs-12">{w.step}</span></li>)}
                </ul>
              )}
            </div>
          </section>
          <section className="panel" aria-labelledby="latest-title" data-testid="overview-latest">
            <div className="panel-head"><h2 id="latest-title">Latest campaign</h2><span className="grow" /><Link href={`${base}/campaigns`}>Run</Link></div>
            <div className="panel-body">
              {liveCampaigns.unreadable > 0 && <p className="banner warn m-0-0-8" role="status" data-testid="overview-campaigns-unreadable">
                {count(liveCampaigns.unreadable, "campaign cannot be read", "campaigns cannot be read")}: the latest may not be
                the one shown.</p>}
              {!latest ? <p className="muted m-0">{liveCampaigns.unreadable > 0 ? "No campaign that can be read." : "No campaign yet. It runs once the plan is signed."}</p> : (
                <dl className="kv-list">
                  <dt>Campaign</dt><dd><Link href={`/campaigns/${encodeURIComponent(latest.id)}`}><code>{latest.id}</code></Link></dd>
                  <dt>Status</dt><dd><StatusIndicator status={latest.status} /> <FixtureChip engine={latest.engine} /></dd>
                  <dt>Stage</dt><dd>{latest.currentStage}</dd>
                </dl>
              )}
            </div>
          </section>
          <section className="panel" aria-labelledby="records-title">
            <div className="panel-head"><h2 id="records-title">Records</h2></div>
            <div className="panel-body">
              <ul className="list-plain">
                <li><Link href={`${base}/compounds`}>Compounds</Link><span className="muted fs-12">{project.compounds.length}</span></li>
                <li><Link href={`${base}/library`}>Documents</Link></li>
                <li><Link href={`${base}/history`}>History</Link></li>
                <li><Link href={`${base}/members`}>Members</Link>{members && <span className="muted fs-12">{members.members.length}</span>}</li>
                <li><Link href={`${base}/settings`}>Settings</Link></li>
              </ul>
            </div>
          </section>
        </div>
      </div>
    </main>
  );
}
