// What a high-consequence console action will do, said in its confirming dialog before anything is sent (H1 plan Task 16,
// UX-19; the audit's A02): making a key active, putting agents on a model, giving a person projects, changing where a
// company's client files may go. Each sentence names the scope (which agents, which company, whose projects) and where
// client files go. Pure helpers, no page and no API, so a spec checks them as they are.

/** The providers whose model keeps client files on the server, or that run no model: the in-house proxy (`IN_HOUSE` in
 *  modeler_project.data_permissions) and "off". Any other agent provider is a cloud service. */
const STAYS_HERE = new Set(["litellm", "off"]);

/** The cloud services among `providers` (agent provider ids), by `label`, once each and in order. */
export function cloudServices(providers: string[], label: (provider: string) => string): string[] {
  return [...new Set(providers.filter((p) => p && !STAYS_HERE.has(p)).map(label))];
}

/** "a", "a and b", "a, b and c". */
function listed(items: string[]): string {
  return items.length < 2 ? (items[0] ?? "") : `${items.slice(0, -1).join(", ")} and ${items[items.length - 1]}`;
}

/** Making a key active: every agent on its service uses it next, and the service's active key (`current`, its name; null
 *  when none is) is retired at once (platform_settings: activate retires the provider's active key). */
export function makeActiveConsequence(current: string | null): string {
  const uses = "Every agent that runs on this service uses this key from its next request.";
  return current
    ? `${uses} The key active now, ${current}, is retired at the same moment and cannot be made active again.`
    : `${uses} No other key of this service is active, so none is retired.`;
}

/** Putting `n` agents on one setting (a preset, "Switch every agent", or one agent's one-click model): from their next
 *  run, and where the client files they read go. A cloud service receives a company's files only where that company has
 *  recorded its client's written permission ("Where its files may go"); the others' files stay on the server. */
export function switchAllConsequence(n: number, services: string[]): string {
  const who = n === 1 ? "The agent runs on it from its next run" : `All ${n} agents run on it from their next run`;
  if (services.length === 0) return `${who}, and the client files ${n === 1 ? "it reads" : "they read"} stay on your server.`;
  return `${who}. Client files ${n === 1 ? "it reads" : "they read"} go to ${listed(services)}, but only for a company that has `
    + "recorded its client's written permission under “Where its files may go”; any other company's files stay on your server.";
}

/** Saving where a company's client files may go: for every person and project of the company, from the agents' next
 *  step; `services` are the cloud services ticked (none: in-house only). */
export function filesGoConsequence(services: string[]): string {
  return services.length === 0
    ? "In-house only, for every person and project of this company: from the agents' next step its client files are read "
      + "on your server and sent to no cloud service."
    : `For every person and project of this company: from the agents' next step its client files may be sent to `
      + `${listed(services)}, each on the client's written permission named here, and to no other cloud service.`;
}

/** Giving a person projects: whose projects (`from`, with how many; null: every project of the company) and whether
 *  they become the owner, in place of each project's owner now (memberships.set_owner). */
export function giveProjectsConsequence(who: string, from: { name: string; projects: number } | null, owner: boolean): string {
  const which = from ? `${from.name}'s ${from.projects} project${from.projects === 1 ? "" : "s"}` : "every project of this company";
  return owner
    ? `${who} becomes a member and the owner of ${which}, in place of each one's owner now: the only one who changes it.`
    : `${who} becomes a member of ${which}, to read them (a reviewer among them can still sign). No owner changes.`;
}
