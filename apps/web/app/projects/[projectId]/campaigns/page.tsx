import Link from "next/link";

import { FixtureChip } from "@/components/campaign/FixtureChip";
import { preloadSteps, StepWaiting } from "@/components/kit/StepWaiting";
import { RunCampaignButton } from "@/components/RunCampaignButton";
import { Panel } from "@/components/kit/Panel";
import { RiskBadge } from "@/components/kit/Badge";
import { ProjectReadOnlyNotice } from "@/components/kit/ReadOnlyNotice";
import { StatusIndicator } from "@/components/kit/StatusIndicator";
import { serverGet } from "@/lib/api";
import { headerRisk } from "@/lib/rated-risk";
import { getCampaigns, getProject, getStudies } from "@/lib/reads";
import { ApiProblem, Hero } from "@/components/kit";
import { StepBlocked } from "@/components/kit/StepBlocked";
import { valueWord } from "@/lib/words";

function points(study: { profile?: { times: number[] } | null }) {
  return study.profile?.times?.length ?? 0;
}

// A project's campaigns (P-15, the console redesign's slice 3; before, this page was the project's home at
// /projects/{id}, which is now the Overview): whether a campaign can run and what it lacks, the plan prepared, shown and
// signed by a MIDD lead before the campaign starts (T64), the studies a
// campaign fits and this project's campaigns. The model system is on Inputs' Compound area (slice 4a).
export default async function ProjectCampaignsPage({ params }: { params: Promise<{ projectId: string }> }) {
  const { projectId } = await params;
  preloadSteps(projectId); // the step bar's read runs beside the page's own, not after them (audit item 9)
  const [live, liveStudies, liveCampaigns, liveBrief] = await Promise.all([
    getProject(projectId),
    getStudies(projectId),
    getCampaigns(projectId),
    serverGet("/api/v1/projects/{project_id}/brief", { project_id: projectId }),
  ]);
  const project = live.data;
  if (!project) {
    return (
      <main>
        <Hero tone="run" eyebrow="Project" title={projectId} />
        <ApiProblem problem={live.problem ?? `Project ${projectId} does not exist.`} />
      </main>
    );
  }
  // the project's observed studies: those uploaded for the campaign path, and those Inputs assembled from the confirmed
  // data (what a signed plan stages; final review OWN-13: this list was empty while Inputs had a study in the model)
  const studies = liveStudies.data;
  const uploaded = (studies ?? []).filter((s) => (s.source ?? "upload") === "upload");
  const campaigns = liveCampaigns.data;
  const questions = project.questions ?? [];
  const compound = project.compounds[0] ?? "";
  const question = questions[0];
  // "Prepare the plan" stages the uploaded studies (campaign:prepare); the studies of Inputs run once the plan is signed on
  // Review & sign
  const runnable = Boolean(question && compound && uploaded.length > 0);
  // the model risk a person rated (UX-04, R01), as on the Overview; never `project.risk`, the API's assumed "medium"
  const risk = headerRisk(liveBrief, project);

  return (
    <main>
      <Hero tone="run" title="Run" lede="Run a modelling campaign on PK-Sim and follow this project's campaigns."
            actions={<span data-testid="run-risk">{risk.problem ? <span className="chip neutral" title={risk.problem}>risk not read</span> : <RiskBadge rating={risk.tier} />}</span>} />
      <StepWaiting projectId={project.id} current="run" />
      {/* shared with the person to read: said once, and "Prepare the plan" is shown disabled (UX-09); no signing control
          is held */}
      <ProjectReadOnlyNotice projectId={project.id} />
      {(liveStudies.problem || liveCampaigns.problem) && (
        <ApiProblem problem={(liveStudies.problem ?? liveCampaigns.problem)!} />
      )}

      {!runnable && !liveStudies.problem && (
        // a campaign cannot start yet: what is missing, in words, and the way there (not a page that just lacks its button)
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
      )}

      {runnable && (
        <Panel title="Run a modeling campaign" action={<span className="muted">MS-01 · S0 → S7</span>}>
          <p className="muted mt-0">
            Prepares the Model Analysis Plan from this project&apos;s CPF and {uploaded.length} observed
            study(ies) for you to read; a MIDD lead signs it (Part 11), then the stage loop runs on the OSP engine —
            building the model, simulating, scoring it against the acceptance tier, and either passing or stopping to
            ask you for a signed decision, on whatever page you are on.
          </p>
          <RunCampaignButton projectId={project.id} questionId={question!.id} compound={compound} />
        </Panel>
      )}

      <div>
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
      </div>


      <Panel title="Campaigns">
        {campaigns && campaigns.length > 0 ? (
          <table>
            <thead><tr><th>Campaign</th><th>Status</th><th>Current stage</th><th>Compound</th></tr></thead>
            <tbody>
              {campaigns.map((c) => (
                <tr key={c.id}>
                  <td><Link href={`/campaigns/${c.id}`}><code>{c.id}</code></Link></td>
                  <td>{c.status ? <StatusIndicator status={c.status} /> : "—"} <FixtureChip engine={c.engine} /></td>
                  <td>{c.currentStage}</td>
                  <td>{c.compound}</td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : (
          <p className="muted m-0">
            No campaigns yet — run one above and this table will fill in as it progresses.
          </p>
        )}
      </Panel>

    </main>
  );
}
