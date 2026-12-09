import Link from "next/link";

import { LinkTabs, PricingSwitch, UsageKpis, UsageTable } from "@/components/admin/AdminParts";
import { ApiProblem, Hero } from "@/components/kit";
import { Panel } from "@/components/kit/Panel";
import { getUsage, hideUnlessAdmin, pricedAs, tokens, usd, when } from "@/lib/admin";
import { USAGE_BY, usageBy, withQuery } from "@/lib/admin-console";

export const metadata = { title: "Usage and cost · Modeler One" };

const LEDE = "What the agents used, per agent, project, person, company and day, and each run with who started it. " +
  "Costs are estimates at the chosen Claude model's list prices, with caching.";

const company = (tenant: string) => `/admin/companies/${encodeURIComponent(tenant)}`;

/** The agents' usage and its cost (the console, build B). The filters are a plain form and the grouping a set of links
 *  (`?by=`, docs/admin-transformation/DESIGN.md): the page is read on the server, and every view can be linked to. */
export default async function UsagePage({ searchParams }: {
  searchParams: Promise<{ since?: string; tenant_id?: string; priced_as?: string; by?: string }>;
}) {
  const query = await searchParams;
  const priced = pricedAs(query.priced_as);
  const since = query.since && /^\d{4}-\d{2}-\d{2}$/.test(query.since) ? query.since : undefined;
  const tenant = query.tenant_id || undefined;
  const by = usageBy(query.by);
  const byQuery = by === "agent" ? undefined : by;
  const live = await getUsage({ since, tenant_id: tenant, priced_as: priced });
  hideUnlessAdmin(live.problem);
  const data = live.data;
  const grouping = USAGE_BY.find((b) => b.id === by)!;
  // the companies offered while typing: those with runs in this view, and the one chosen
  const companies = [...new Set([...(data?.by_company.map((c) => c.key) ?? []), ...(tenant ? [tenant] : [])])].sort();

  return (
    <main>
      <Hero tone="admin" title="Usage and cost" lede={LEDE}
            actions={<PricingSwitch priced={priced} base="/admin/usage" query={{ since, tenant_id: tenant, by: byQuery }} />} />
      {live.problem && <ApiProblem problem={live.problem} />}
      <Panel>
        <form className="admin-filter" method="get" action="/admin/usage" data-testid="usage-filter">
          <label>Since<input type="date" name="since" defaultValue={since ?? ""} /></label>
          {/* typed, with the companies seen offered: once filtered, the runs name only that company, and another must
              still be one step away */}
          <label>Company
            <input type="text" name="tenant_id" defaultValue={tenant ?? ""} placeholder="every company" list="usage-companies"
                   autoComplete="off" data-testid="usage-company" />
            <datalist id="usage-companies">{companies.map((c) => <option key={c} value={c} />)}</datalist>
          </label>
          <input type="hidden" name="priced_as" value={priced} />
          {byQuery && <input type="hidden" name="by" value={byQuery} />}
          <button type="submit" className="btn">Show</button>
        </form>
      </Panel>
      {data && (
        <>
          <Panel title={tenant ? `Company ${tenant}` : "Every company"}
                 action={tenant ? <Link href={withQuery(company(tenant), { priced_as: priced })}>Open the company →</Link> : undefined}>
            <UsageKpis usage={data.total} />
          </Panel>
          <LinkTabs label="Group by" testId="usage-by" current={by}
                    items={USAGE_BY.map((b) => ({ id: b.id, label: `By ${b.label.toLowerCase()}`,
                      href: withQuery("/admin/usage", { since, tenant_id: tenant, priced_as: priced, by: b.id === "agent" ? undefined : b.id }) }))} />
          <UsageTable title={`By ${grouping.label.toLowerCase()}`} column={grouping.column} testId={`usage-by-${by}`}
                      rows={data[`by_${by}`]} href={by === "company" ? (r) => withQuery(company(r.key), { priced_as: priced }) : undefined} />
          <Panel title={`Runs (newest first${data.runs.length >= data.limit ? `, the first ${data.limit}` : ""})`}>
            {data.runs.length === 0 ? <p className="muted">No runs.</p> : (
              <div className="table-scroll">
                <table className="admin-table" data-testid="usage-runs">
                  <thead>
                    <tr><th>Started</th><th>Agent</th><th>Company · project</th><th>Started by</th><th>Status</th>
                      <th className="num">Turns</th><th className="num">Input</th><th className="num">Output</th>
                      <th className="num">Est. cost</th></tr>
                  </thead>
                  <tbody>
                    {data.runs.map((r) => (
                      <tr key={r.run_id}>
                        <td className="nowrap">{when(r.started_at)}</td>
                        <td>{r.agent}<div className="muted">{r.model}</div></td>
                        <td><Link href={withQuery(company(r.tenant_id), { priced_as: priced })} prefetch={false}>{r.tenant_id}</Link>
                          {r.project_id ? ` · ${r.project_id}` : ""}</td>
                        <td>{r.started_by_name ?? r.started_by ?? <span className="muted">not recorded</span>}</td>
                        <td>{r.status}</td>
                        <td className="num">{r.turns}</td>
                        <td className="num">{tokens(r.input_tokens)}</td>
                        <td className="num">{tokens(r.output_tokens)}</td>
                        <td className="num">{usd(r.usd)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Panel>
          <p className="muted">
            Prices of {priced} per million tokens: input ${data.prices.input}, cache write ${data.prices.cache_write_5m},
            cache read ${data.prices.cache_read}, output ${data.prices.output}.
          </p>
        </>
      )}
    </main>
  );
}
