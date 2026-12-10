// The ICH M15 model risk a person rated (UX-04, audit R01), for the badges that show a project's risk. Never
// `ProjectRecord.risk`: the API fills it with "medium" when no one rated the project (write_api.py), so it is an assumed
// value, not a rating. A project no one rated is null, which `RiskBadge` shows as "not rated".

export type Tier = "low" | "medium" | "high";

const ORDER: Record<Tier, number> = { low: 1, medium: 2, high: 3 };

function tier(value: unknown): Tier | null {
  return typeof value === "string" && value in ORDER ? (value as Tier) : null;
}

/** The highest of the given tiers; null when none is a tier. */
export function highestRisk(...tiers: unknown[]): Tier | null {
  return tiers.map(tier).reduce<Tier | null>((top, t) => (t && (!top || ORDER[t] > ORDER[top]) ? t : top), null);
}

/** The highest `modelRisk` a person gave the project's questions (`GET /projects`, `GET /projects/{id}`); null when none. */
export function ratedRisk(p: { questions?: { modelRisk?: string | null }[] | null }): Tier | null {
  return highestRisk(...(p.questions ?? []).map((q) => q.modelRisk));
}

/** The tier held by the brief (`GET /projects/{id}/brief`, `acceptance.tier`), where the Data room's question section
 *  and Start save it. A person-only field (brief_ops.HUMAN_ONLY): it counts once set or confirmed, not while MISSING. */
export function briefRisk(view: { brief?: { fields?: Record<string, { value?: unknown; status?: string } | undefined> } } | null | undefined): Tier | null {
  const field = view?.brief?.fields?.["acceptance.tier"];
  return field && (field.status === "EDITED" || field.status === "CONFIRMED") ? tier(field.value) : null;
}

type BriefRead = { data: Parameters<typeof briefRisk>[0]; problem: string | null; notFound: boolean };

/** A project header's risk: the highest of the brief's tier and the questions' ratings. A project with no brief yet (404)
 *  has only its questions'; a brief that could not be read is a problem, never "not rated" (H1 review focus 4). */
export function headerRisk(brief: BriefRead, project: Parameters<typeof ratedRisk>[0]): { tier: Tier | null; problem: string | null } {
  if (brief.problem && !brief.notFound) return { tier: null, problem: brief.problem };
  return { tier: highestRisk(briefRisk(brief.data), ratedRisk(project)), problem: null };
}
