import Link from "next/link";
import type { ReactNode } from "react";

import { Panel } from "@/components/kit/Panel";
import { PRICED_AS, percent, tokens, usd, when, type LimitRow, type PricedAs, type Usage, type UsageGroup } from "@/lib/admin";
import { withQuery } from "@/lib/admin-console";

/** A page's views as links (a company's tabs, the usage page's groupings): the address holds the choice, so a view can
 *  be linked to and the page stays read on the server. The look is the shared `.tabs.page-tabs` rule. */
export function LinkTabs({ label, items, current, testId }: {
  label: string; items: { id: string; label: string; href: string }[]; current: string; testId?: string;
}) {
  return (
    <nav className="tabs page-tabs" aria-label={label} data-testid={testId}>
      {items.map((it) => (
        <Link key={it.id} href={it.href} prefetch={false} aria-current={it.id === current ? "page" : undefined}
              data-testid={testId ? `${testId}-tab-${it.id}` : undefined}>{it.label}</Link>
      ))}
    </nav>
  );
}

/** On the pages with costs, the model the costs are priced at: a link per model, since the page is read on the server.
 *  The console's pages themselves are in the side navigation (the console redesign: slice 1, the tabs removed in 8). */
export function PricingSwitch({ priced = "claude-opus-5-5", base, query = {} }: {
  priced?: PricedAs; base: string; query?: Record<string, string | undefined>;
}) {
  const href = (p: PricedAs) => withQuery(base, { ...query, priced_as: p });
  return (
    <div className="pricing-switch" data-testid="priced-as">
      <span className="muted fs-13">Costs as if run on</span>
      <div className="view-switch" role="group" aria-label="Costs priced as">
        {PRICED_AS.map((p) => (
          <Link key={p.id} href={href(p.id)} prefetch={false} aria-current={p.id === priced ? "true" : undefined}
                className={p.id === priced ? "on" : undefined}>{p.label}</Link>
        ))}
      </div>
    </div>
  );
}

/** The share of input read from the prompt cache (none sent: none read). */
const cacheShare = (usage: Usage) => percent(usage.input_tokens ? usage.cache_read_tokens / usage.input_tokens : null);

/** Time the models took, in hours, minutes or seconds. */
export const modelTime = (seconds: number) => {
  if (!seconds) return "—";
  const s = Math.round(seconds);
  if (s < 60) return `${s} s`;
  const m = Math.round(s / 60);
  return m < 60 ? `${m} min` : `${(m / 60).toFixed(1)} h`;
};

/** Runs, failed runs, tokens, what was spent, the cache, the models' time and the estimated cost, side by side (the
 *  Data room's agents included: plan 2026-11-28, phase 0). */
export function UsageKpis({ usage }: { usage: Usage }) {
  const items: [string, ReactNode][] = [
    ["agent runs", usage.runs], ["did not finish", usage.failed_runs], ["input tokens", tokens(usage.input_tokens)],
    ["output tokens", tokens(usage.output_tokens)], ["read from cache", cacheShare(usage)],
    ["model time", modelTime(usage.model_seconds)], ["spent on paid models", usd(usage.spent_usd)],
    ["estimated cost, cached", usd(usage.usd)],
  ];
  return (
    <div data-testid="usage-kpis">
      <div className="kpi">
        {items.map(([label, value]) => <div className="k" key={label}><div className="v">{value}</div><div className="l">{label}</div></div>)}
      </div>
      {/* a moment, not a quantity: a line under the figures rather than one of them */}
      <p className="muted fs-13 mt-10 mb-0" data-testid="usage-last-run">Last run: {when(usage.last_run_at)}</p>
    </div>
  );
}

/** Tokens in and out in one cell, as the Companies table shows them, so a usage table fits its card. */
const inOut = (usage: Usage) => `${tokens(usage.input_tokens)} / ${tokens(usage.output_tokens)}`;

export function UsageCells({ usage }: { usage: Usage }) {
  return (
    <>
      <td className="num">{usage.runs}</td>
      <td className="num">{usage.failed_runs || "—"}</td>
      <td className="num nowrap">{inOut(usage)}</td>
      <td className="num">{cacheShare(usage)}</td>
      <td className="num">{modelTime(usage.model_seconds)}</td>
      <td className="num">{usd(usage.spent_usd)}</td>
      <td className="num">{usd(usage.usd)}</td>
    </>
  );
}

export const USAGE_HEADS = (
  <>
    <th className="num">Runs</th><th className="num">Did not finish</th><th className="num">Tokens in / out</th>
    <th className="num">From cache</th><th className="num">Model time</th>
    <th className="num">Spent</th><th className="num">Est. cost</th>
  </>
);

/** One grouping of the usage (per agent, project, person, company or day). */
export function UsageTable({ title, column, rows, testId, href, action }: {
  title: string; column: string; rows: UsageGroup[]; testId: string;
  /** Where a row's name leads (a company's page), if anywhere. */
  href?: (row: UsageGroup) => string | null;
  action?: ReactNode;
}) {
  return (
    <Panel title={title} action={action}>
      {rows.length === 0 ? <p className="muted">No runs.</p> : (
        <div className="table-scroll">
          <table className="admin-table" data-testid={testId}>
            <thead><tr><th>{column}</th>{USAGE_HEADS}</tr></thead>
            <tbody>
              {rows.map((r) => {
                const to = href?.(r);
                return (
                  <tr key={r.key}>
                    <td>{to ? <Link href={to} prefetch={false}>{r.label}</Link> : r.label}</td><UsageCells usage={r.usage} />
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </Panel>
  );
}

/** When the administrator is warned of a limit (H1 plan Task 18, UX-21; the audit's A07): at the API's `warn_at` (a
 *  share of the limit, `LimitsPage.warn_at`) and when it is reached, as the page says it; without the share (the
 *  overview's read does not carry it), "as it nears", never a figure the page assumed. */
export function warnedAt(warnAt?: number | null): string {
  return warnAt == null ? "as the use nears a limit and when it is reached" : `at ${percent(warnAt)} of a limit and when it is reached`;
}

/** What a limit's level reads as: reached (100 %), or near it (from `warn_at`, named in the title when known). */
export function LimitLevel({ row, warnAt }: { row: LimitRow; warnAt?: number | null }) {
  const tone = row.level === "over" ? "high" : row.level === "warn" ? "medium" : "low";
  const text = row.level === "over" ? "reached" : row.level === "warn" ? "near" : "within";
  return (
    <span className={`chip ${tone}`} data-testid={`limit-level-${row.id}`}
          title={warnAt == null ? undefined : `near: from ${percent(warnAt)} of the limit; reached: at 100 %`}>
      <span className="chip-dot" />{text}
    </span>
  );
}

/** The limits this month's use is near (from `warn_at`) or has reached: for the administrator alone. Agents keep running. */
export function LimitWarnings({ warnings, month, priced, warnAt }: {
  warnings: LimitRow[]; month: string; priced: PricedAs;
  /** the share of a limit at which the administrator is warned (`LimitsPage.warn_at`); the overview has none */
  warnAt?: number | null;
}) {
  if (warnings.length === 0) return null;
  const reached = warnings.some((w) => w.level === "over");
  return (
    <div className={`banner ${reached ? "err" : "warn"} mb-16`} data-testid="limit-warnings">
      <strong>{reached ? "A monthly limit is reached" : "A monthly limit is near"}</strong> ({month}; you are warned {warnedAt(warnAt)};
      the agents keep running, and the companies&apos; people see nothing of it):
      <ul className="plain-list m-6-0-0">
        {warnings.map((w) => (
          <li key={w.id} data-testid={`limit-warning-${w.id}`}>
            <strong>{w.level === "over" ? "reached" : "near"}</strong> · {w.label}, {w.scope}:{" "}
            {[w.usd !== null && `spend ${usd(w.used_usd)} of ${usd(w.usd)} (${percent(w.usd_share)})`,
              w.tokens !== null && `tokens ${tokens(w.used_tokens)} of ${tokens(w.tokens)} (${percent(w.tokens_share)})`]
              .filter(Boolean).join("; ")}
          </li>
        ))}
      </ul>
      <Link href={`/admin/limits?priced_as=${priced}`}>Open the limits</Link>
    </div>
  );
}
