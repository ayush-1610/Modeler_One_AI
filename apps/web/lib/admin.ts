// The platform owner's console (docs/plans/2026-11-10-admin-console.md): server reads of /api/v1/admin/*. The API
// answers only the realm role modeler-admin; anyone else gets its 403, and the page then renders the app's 404
// (notFound), as for an address that does not exist, so the console is not disclosed. Any other problem (the API
// unreachable, a 5xx) still shows as an ApiProblem, never as a missing page.

import { notFound } from "next/navigation";

import { serverGet, type Schema } from "@/lib/api";
import { whenText } from "@/lib/words";

export type Usage = Schema<"Usage">;
export type UsageGroup = Schema<"UsageGroup">;
export type PricedAs = "claude-opus-5-5" | "claude-sonnet-5-5" | "claude-haiku-5-5";
export const PRICED_AS: { id: PricedAs; label: string }[] = [
  { id: "claude-opus-5-5", label: "Claude Opus 5.5" },
  { id: "claude-sonnet-5-5", label: "Claude Sonnet 5.5" },
  { id: "claude-haiku-5-5", label: "Claude Haiku 5.5" },
];

export function pricedAs(value: string | undefined): PricedAs {
  return PRICED_AS.find((p) => p.id === value)?.id ?? "claude-opus-5-5";
}

export const getOverview = (priced: PricedAs) => serverGet("/api/v1/admin/overview", {}, { priced_as: priced });
export const getCompany = (tenantId: string, priced: PricedAs) =>
  serverGet("/api/v1/admin/companies/{tenant_id}", { tenant_id: tenantId }, { priced_as: priced });
export const getUsage = (query: { since?: string; tenant_id?: string; priced_as: PricedAs }) =>
  serverGet("/api/v1/admin/usage", {}, query);
export const getAgents = () => serverGet("/api/v1/admin/agents", {});
/** The deployment, the execution backend and whether the engine answers (R-N08; started without a job, kept a minute). */
export const getSystem = () => serverGet("/api/v1/admin/system", {});
export const getKeys = () => serverGet("/api/v1/admin/keys", {});
export const getLimits = (priced: PricedAs) => serverGet("/api/v1/admin/limits", {}, { priced_as: priced });
/** Keycloak's people of every company, or of one (`tenantId`, the company's page). */
export const getPeople = (tenantId?: string) => serverGet("/api/v1/admin/people", {}, tenantId ? { tenant_id: tenantId } : undefined);
/** Where the intake pipeline is blind, per company and in all: counts only, no file name and no value. */
export const getPipeline = (since?: string) => serverGet("/api/v1/admin/pipeline", {}, { since });
export type PipelineCounts = Schema<"PipelineCounts">;

export type LimitRow = Schema<"LimitRow">;

/** The API refused: this person is not the platform's owner (403), as against a problem reaching it. */
export function refused(problem: string | null): boolean {
  return Boolean(problem?.includes("HTTP 403"));
}

/** Every console page calls this first: the API's 403 renders the app's 404, nothing of the console. */
export function hideUnlessAdmin(problem: string | null): void {
  if (refused(problem)) notFound();
}

export const tokens = (n: number) => (n >= 1e6 ? `${(n / 1e6).toFixed(2)} M` : n >= 1e3 ? `${(n / 1e3).toFixed(1)} k` : String(n));
export const usd = (n: number) => (n > 0 && n < 0.01 ? "< $0.01" : `$${n.toFixed(2)}`);
export const when = (iso: string | null) => whenText(iso) || "—";
export const percent = (share: number | null) => (share === null ? "—" : `${Math.round(share * 100)} %`);
