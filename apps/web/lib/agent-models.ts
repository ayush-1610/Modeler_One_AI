// The admin console's Models page (plan 2026-11-28-one-journey P21; the audit's LLM-02): each agent's model picked from
// its provider's own ids, and the provider's answer about it shown as the row's status. Pure helpers, no page and no
// API, so a spec checks them as they are.

import type { Schema } from "./api";

export type ModelCheck = Schema<"AgentCheck">;
export type Tone = "low" | "medium" | "high" | "neutral";

/** The ids the form offers for `provider` (the page's `models`: Claude's own in each provider's form; for the others
 *  the ids the active key's last test listed, else the one-click model), with any of `keep` (the saved model, the
 *  one being edited) that the list lacks, so a model saved earlier stays shown as it is. Empty: the name is typed
 *  (another OpenAI-compatible service whose key has listed none yet). */
export function pickList(models: Record<string, string[]>, provider: string, ...keep: string[]): string[] {
  const ids = models[provider] ?? [];
  return ids.length === 0 ? [] : [...new Set([...ids, ...keep.filter((m) => m.trim())])];
}

/** The pick list's last option: an id typed by hand, for a model the provider serves but its key's last test did not
 *  list (the review of P21: a cut list, or a model added since). The provider is asked about it on save all the same. */
export const ANOTHER_MODEL = "…another model";             // no provider's id: ids hold no "…" nor a space

/** The options of the model's select: `pickList`'s ids, then "another model…" (`ANOTHER_MODEL`) to type one. Empty:
 *  the name is typed (the provider lists none). */
export function modelOptions(models: Record<string, string[]>, provider: string, ...keep: string[]): string[] {
  const ids = pickList(models, provider, ...keep);
  return ids.length === 0 ? [] : [...ids, ANOTHER_MODEL];
}

/** The model a form starts on when its provider is chosen: the one-click model when the list holds it, else the
 *  list's first, else the one-click model (typed). */
export function firstModel(models: Record<string, string[]>, provider: string, oneClick: string): string {
  const ids = models[provider] ?? [];
  return ids.length === 0 || ids.includes(oneClick) ? oneClick : ids[0];
}

/** The status chip of the provider's last answer about an agent's model: served, not served (its words in the title),
 *  not checked (no active key, no answer), or never asked. */
export function checkChip(check: ModelCheck | null | undefined): { label: string; tone: Tone } {
  if (!check) return { label: "not checked yet", tone: "neutral" };
  if (check.ok === true) return { label: "served", tone: "low" };
  if (check.ok === false) return { label: "not served", tone: "high" };
  return { label: "not checked", tone: "medium" };
}
