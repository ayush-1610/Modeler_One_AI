// The platform owner's console, its page logic that needs no server (docs/admin-transformation/DESIGN.md): which tab
// or grouping an address asks for, the addresses its switches build, and what the overview lists under "Needs
// attention". Kept free of Next's modules so the e2e spec can check it as it checks `lib/agent-models`.

export type CompanyTab = "overview" | "people" | "settings";
export const COMPANY_TABS: { id: CompanyTab; label: string }[] = [
  { id: "overview", label: "Overview" }, { id: "people", label: "People" }, { id: "settings", label: "Settings" },
];
/** A company page's tab from `?tab=`; anything else is its Overview. */
export const companyTab = (value?: string): CompanyTab => COMPANY_TABS.find((t) => t.id === value)?.id ?? "overview";

export type UsageBy = "agent" | "person" | "project" | "company" | "day";
export const USAGE_BY: { id: UsageBy; label: string; column: string }[] = [
  { id: "agent", label: "Agent", column: "Agent" }, { id: "person", label: "Person", column: "Person (company)" },
  { id: "project", label: "Project", column: "Project (company)" }, { id: "company", label: "Company", column: "Company" },
  { id: "day", label: "Day", column: "Day" },
];
/** The usage page's grouping from `?by=`; anything else groups by agent. */
export const usageBy = (value?: string): UsageBy => USAGE_BY.find((b) => b.id === value)?.id ?? "agent";

/** An address with the page's choices, the empty ones left out. */
export function withQuery(base: string, query: Record<string, string | undefined>): string {
  const params = new URLSearchParams(Object.entries(query).filter((e): e is [string, string] => Boolean(e[1])));
  const text = params.toString();
  return text ? `${base}?${text}` : base;
}

/** One thing the overview says needs the administrator, and the page where it is put right. */
export type Attention = { id: string; tone: "err" | "warn"; text: string; href: string; action: string };

type KeyState = { provider: string; state: string; test_ok?: boolean | null };

/** The API's own words as a sentence: capital first, one full stop. */
const sentence = (text: string) => `${text[0].toUpperCase()}${text.slice(1).replace(/\.$/, "")}.`;

/** What the overview's own reads say is wrong, most serious first. A read that failed adds nothing here: its page shows
 *  that read's problem. `oidc`: this deployment signs people in through Keycloak (the development sign-in needs no
 *  connection from the console). */
export function attentionItems(i: {
  agents?: { enabled: boolean; problem?: string | null } | null;
  store?: boolean | null;
  keys?: { master_key: boolean; master_problem?: string | null; keys: KeyState[] } | null;
  oidc: boolean;
}): Attention[] {
  const out: Attention[] = [];
  if (i.store === false) {
    out.push({ id: "store", tone: "err", text: "The project store cannot be read.", href: "/admin/system", action: "System status" });
  }
  const keys = i.keys;
  if (keys && (!keys.master_key || keys.master_problem)) {
    out.push({ id: "master-key", tone: "err", href: "/admin/keys", action: "Keys",
               text: keys.master_problem ? sentence(keys.master_problem) : "No master key: the providers' keys cannot be stored or read." });
  }
  const active = keys?.keys.filter((k) => k.state === "active") ?? [];
  // agents that answer need no stored key: they may run from the server's environment (MODELER_LLM_PROVIDER)
  if (keys && !i.agents?.enabled && !active.some((k) => k.provider !== "keycloak")) {
    out.push({ id: "no-ai-key", tone: "warn", text: "No AI service has an active key.", href: "/admin/keys", action: "Keys" });
  }
  if (active.some((k) => k.test_ok === false)) {
    out.push({ id: "key-test-failed", tone: "err", text: "An active key failed its last test.", href: "/admin/keys", action: "Keys" });
  }
  if (i.agents && !i.agents.enabled) {
    // the API's own words say why (they begin "agents are off"): said as they are, once
    const why = i.agents.problem?.trim();
    out.push({ id: "agents-off", tone: "warn", href: "/admin/models", action: "Agents and models",
               text: why ? sentence(why) : "The agents are off." });
  }
  if (i.oidc && keys && !active.some((k) => k.provider === "keycloak")) {
    out.push({ id: "keycloak", tone: "warn", href: "/admin/people", action: "People",
               text: "The console is not connected to Keycloak: people cannot be added or changed here." });
  }
  return out;
}

/** What the engine check says, when it needs attention: not answering, or not PK-Sim. */
export function engineAttention(engine?: { reachable: boolean; kind: string } | null): Attention | null {
  if (!engine) return null;
  const at = { id: "engine", href: "/admin/system", action: "System status" };
  if (!engine.reachable) return { ...at, tone: "err", text: "The engine does not answer: simulations cannot run." };
  if (engine.kind === "software-fixture") {
    return { ...at, tone: "warn", text: "The engine is a software fixture, not PK-Sim: its numbers are never PBPK results." };
  }
  if (engine.kind !== "pksim") return { ...at, tone: "warn", text: "The engine is not identified as PK-Sim." };
  return null;
}
