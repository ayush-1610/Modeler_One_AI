import { AutoRefresh } from "@/components/AutoRefresh";
import { RiskBadge } from "@/components/kit/Badge";
import { StatusIndicator } from "@/components/kit/StatusIndicator";
import { CampaignMonitor } from "@/components/campaign/CampaignMonitor";
import { FixtureChip } from "@/components/campaign/FixtureChip";
import { getCampaign } from "@/lib/reads";
import { ApiProblem, Hero } from "@/components/kit";

// A campaign's own page (P-16, the console redesign's slice 6): its head, then the monitor (components/campaign/
// CampaignMonitor, shared with its project's Run screen since T92). A campaign with a project is shown on that project's
// Run screen too (`/projects/{p}/run?campaign={id}`); one with no project (a reference run) has only this page.
export default async function CampaignPage({ params, searchParams }: {
  params: Promise<{ campaignId: string }>; searchParams: Promise<{ tab?: string }>;
}) {
  const { campaignId } = await params;
  const { tab } = await searchParams;
  const live = await getCampaign(campaignId);
  const c = live.data;
  if (!c) {
    // Never a sample campaign in its place: say what is actually the case, and keep checking.
    return (
      <main>
        <Hero tone="run" eyebrow="Campaign" title={<code>{campaignId}</code>} />
        {live.notFound ? (
          <div className="banner warn" data-testid="campaign-pending">
            This campaign is not recorded yet. A campaign you have just started appears within a few seconds;
            this page checks again on its own. If it never appears, the API log says why it did not start.
          </div>
        ) : (
          <ApiProblem problem={live.problem ?? "The campaign could not be read."} />
        )}
        <AutoRefresh active />
      </main>
    );
  }
  const base = `/campaigns/${encodeURIComponent(c.id)}`;
  return (
    <main>
      <Hero tone="run" eyebrow="Campaign" title={c.compound} lede={c.question}
            actions={<>{c.status && <span data-testid="campaign-status"><StatusIndicator status={c.status} /></span>}
              <FixtureChip engine={c.engine} /><RiskBadge rating={c.modelRisk} /></>} />
      <CampaignMonitor campaign={c} tab={tab} tabHref={(t) => `${base}?tab=${t}`} on="campaign" />
    </main>
  );
}
