import { PricingSwitch, LimitWarnings, warnedAt } from "@/components/admin/AdminParts";
import { Limits } from "@/components/admin/Limits";
import { ApiProblem, Hero } from "@/components/kit";
import { getLimits, hideUnlessAdmin, pricedAs } from "@/lib/admin";

export const metadata = { title: "Limits · Modeler One" };

/** The page's lede, with the share at which the API warns (`warn_at`, UX-21), not a figure assumed here. */
const lede = (warnAt?: number) => `A monthly spend and token limit per company, project or person. You are warned ${warnedAt(warnAt)}; ` +
  "the agents keep running, and the companies' people see nothing of it. Paid models alone have a hard cap per run and " +
  "per month, which pauses the run.";

/** The monthly limits (docs/plans/2026-11-10-admin-console.md, E; the owner's answer 2). */
export default async function LimitsPage({ searchParams }: { searchParams: Promise<{ priced_as?: string }> }) {
  const priced = pricedAs((await searchParams).priced_as);
  const live = await getLimits(priced);
  hideUnlessAdmin(live.problem);
  return (
    <main>
      <Hero tone="admin" eyebrow="Admin console" title="Limits" lede={lede(live.data?.warn_at)}
            actions={<PricingSwitch priced={priced} base="/admin/limits" />} />
      {live.problem && <ApiProblem problem={live.problem} />}
      {live.data && (
        <>
          <LimitWarnings warnings={live.data.warnings} month={live.data.month} priced={priced} warnAt={live.data.warn_at} />
          <Limits initial={live.data} priced={priced} />
        </>
      )}
    </main>
  );
}
