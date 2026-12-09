import Link from "next/link";
import { notFound } from "next/navigation";

import { LinkTabs, PricingSwitch, USAGE_HEADS, UsageCells, UsageKpis } from "@/components/admin/AdminParts";
import { CompanyState } from "@/components/admin/CompanyAdmin";
import { FilesGo } from "@/components/admin/FilesGo";
import { GiveProjects } from "@/components/admin/GiveProjects";
import { People } from "@/components/admin/People";
import { ApiProblem, Hero } from "@/components/kit";
import { Panel } from "@/components/kit/Panel";
import { getCompany, getPeople, pricedAs, refused } from "@/lib/admin";
import { COMPANY_TABS, companyTab, withQuery } from "@/lib/admin-console";

export const metadata = { title: "Company · Modeler One" };

const LEDE: Record<string, string> = {
  overview: "What its agents used and its projects, archived ones too.",
  people: "Its people: their sign-in accounts (kept in Keycloak), what each one's agents used, and projects given to them.",
  settings: "Where its client files may go, and whether its people can sign in at all.",
};

/** One company, by what the administrator is looking after (docs/admin-transformation/DESIGN.md): its use and projects
 *  (the console, build A), its people's sign-in accounts in Keycloak, added and changed here (the owner, 2026-11-27),
 *  and its settings: where its client files may go, set for all its projects at once (the owner, 2026-11-24), and,
 *  last, disabling it. The tab is in the address (`?tab=`), so each part can be linked to; Keycloak is read only on the
 *  People tab. */
export default async function CompanyPage({ params, searchParams }: {
  params: Promise<{ tenantId: string }>; searchParams: Promise<{ priced_as?: string; tab?: string }>;
}) {
  const tenantId = decodeURIComponent((await params).tenantId);
  const query = await searchParams;
  const priced = pricedAs(query.priced_as);
  const tab = companyTab(query.tab);
  const [live, accounts] = await Promise.all([getCompany(tenantId, priced), tab === "people" ? getPeople(tenantId) : null]);
  // An unknown company and a person without modeler-admin (the API's 403) look the same: the app's 404.
  if (live.notFound || refused(live.problem)) notFound();
  const data = live.data;
  const base = `/admin/companies/${encodeURIComponent(tenantId)}`;
  const tabQuery = tab === "overview" ? undefined : tab;

  return (
    <main>
      <Hero tone="admin" title={data?.name || tenantId} lede={LEDE[tab]}
            actions={<PricingSwitch priced={priced} base={base} query={{ tab: tabQuery }} />} />
      {live.problem && <ApiProblem problem={live.problem} />}
      {data && (
        <>
          {data.disabled_reason !== null && (
            <div className="banner err mb-16" data-testid="company-disabled">
              Disabled: none of its people can sign in ({data.disabled_reason}).{" "}
              {tab !== "settings" && <Link href={withQuery(base, { tab: "settings", priced_as: priced })}>Settings</Link>}
            </div>
          )}
          <LinkTabs label="This company" testId="company-tabs" current={tab}
                    items={COMPANY_TABS.map((t) => ({ id: t.id, label: t.label,
                      href: withQuery(base, { tab: t.id === "overview" ? undefined : t.id, priced_as: priced }) }))} />

          {tab === "overview" && (
            <>
              <Panel title="What its agents used"><UsageKpis usage={data.usage} /></Panel>
              <Panel title={`Projects (${data.projects.length})`}
                     action={<Link href={withQuery("/admin/usage", { tenant_id: tenantId, priced_as: priced })}>Its runs, one by one →</Link>}>
                {data.projects.length === 0 ? <p className="muted m-0">No project yet.</p> : (
                  <div className="table-scroll">
                    <table className="admin-table" data-testid="admin-projects">
                      <thead><tr><th>Project</th><th>Compounds</th><th>Members</th><th>State</th>{USAGE_HEADS}</tr></thead>
                      <tbody>
                        {data.projects.map((p) => (
                          <tr key={p.id}>
                            <td className="admin-name">{p.name}<div className="muted"><code>{p.id}</code></div></td>
                            <td>{p.compounds.join(", ") || "—"}</td>
                            <td>{p.members.join(", ") || "—"}</td>
                            <td>{p.archived ? <>Archived<div className="muted">{p.archived_reason}</div></> : "Active"}</td>
                            <UsageCells usage={p.usage} />
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </Panel>
            </>
          )}

          {tab === "people" && (
            <>
              {accounts?.problem && <ApiProblem problem={accounts.problem} />}
              {accounts?.data && <People initial={accounts.data} tenantId={tenantId} />}
              <Panel title="What each person used">
                <div className="table-scroll">
                  <table className="admin-table" data-testid="admin-people">
                    <thead><tr><th>Name</th><th>Sign-in id</th><th>Projects</th>{USAGE_HEADS}</tr></thead>
                    <tbody>
                      {data.people.map((p) => (
                        <tr key={p.subject}>
                          <td>{p.name}</td>
                          <td className="muted"><code>{p.subject}</code></td>
                          <td>{p.projects.length ? p.projects.join(", ") : "—"}</td>
                          <UsageCells usage={p.usage} />
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <p className="muted mt-10 mb-0">A person&apos;s runs are those their actions started, recorded from 10 November 2026.</p>
              </Panel>
              <GiveProjects tenantId={tenantId} people={data.people.map((p) => ({ subject: p.subject, name: p.name,
                                                                                   projects: p.projects }))} />
            </>
          )}

          {tab === "settings" && (
            <>
              <FilesGo tenantId={tenantId} permissions={data.data_permissions} />
              <section className="danger-zone" aria-label="Disabling this company" data-testid="company-danger-zone">
                <CompanyState tenantId={tenantId} disabledReason={data.disabled_reason} />
              </section>
            </>
          )}
        </>
      )}
    </main>
  );
}
