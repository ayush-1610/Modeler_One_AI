"use client";

// Each agent's model, chosen in the console (docs/plans/2026-11-10-admin-console.md, C). A change needs a reason and a
// fresh step-up (the API asks for it; the browser's session confirms the person and sends the change once more).
// Each agent's row offers three one-click models (plan 2026-11-21 v2 §9): Qwen Coder, Claude and gpt-oss-120b on
// GroqCloud. "More…" keeps the detailed form for any other choice (a model, an effort, a fallback). Since plan
// 2026-11-28-one-journey P21 (the audit's LLM-02) the model is picked from its provider's own ids, the provider is asked
// about it on save (an id it does not serve is refused in its words) and on the row's Test, and its answer is the row's
// status. Since H1 plan Task 16 (UX-19; the audit's A02, A03) a one-click model, a preset and "Switch every agent" are
// confirmed first, in a dialog naming how many agents move and where their client files go; the one-click and preset
// dialogs ask for the reason, offering "one-click switch" as a chip that only fills the field: no reason is sent that the
// person did not choose or type. Since H1 plan Task 18 (UX-21; the audit's C29, proposal P4 option A) the page reads as
// current → change → history: a table of every agent's setting, whose Change opens the agent in a side panel (its
// setting, its one-click models, the one form for any other model, its own changes); one form sets one agent or, from
// "Switch every agent", all of them; one banner names the providers with no active key; the changes list below.

import Link from "next/link";
import { useState } from "react";

import { ConfirmAction } from "@/components/admin/Confirm";
import { focusSoon, useFocusOnClose } from "@/components/kit/focus";
import { Panel } from "@/components/kit/Panel";
import { SidePanel } from "@/components/kit/SidePanel";
import { cloudServices, switchAllConsequence } from "@/lib/admin-consequence";
import { ANOTHER_MODEL, checkChip, firstModel, modelOptions, pickList } from "@/lib/agent-models";
import { send, type Schema } from "@/lib/api";
import { when } from "@/lib/admin";
import { Icon } from "@/components/kit/icons";

type Page = Schema<"AgentsPage">;
type Row = Page["agents"][number];
type Choice = Page["choices"][number];

/** The reason offered for a one-click change or a preset: a chip in its dialog that fills the field, never sent unless
 *  the person picks it (Part 11: the person states why; the page never states it for them). */
const ONE_CLICK = "one-click switch";

/** The cloud services a provider id (or several) sends client files to, by the page's provider names. */
function servicesOf(page: Page, providers: string[]): string[] {
  return cloudServices(providers, (id) => page.providers.find((p) => p.id === id)?.label ?? id);
}

/** Where an agent runs now; `brief` (its table row) leaves out the models it goes on with, which the page's failover
 *  row says once for every agent and the side panel repeats. */
function RunsOn({ row, testId = `runs-on-${row.agent}`, brief = false }: { row: Row; testId?: string; brief?: boolean }) {
  const r = row.runs_on;
  return r.enabled
    ? <span className="chip low" data-testid={testId}><span className="chip-dot" />{r.provider} · {r.model}
        {!brief && (r.then ?? []).length > 0 && <span className="muted"> · then {(r.then ?? []).join(", ")}</span>}</span>
    : <span className="chip high" data-testid={testId} title={r.problem ?? ""}>
        <span className="chip-dot" />{r.problem ?? "no model"}
      </span>;
}

/** What the agent's provider last answered about its model (on save, and on Test, which asks again): served, not served
 *  (its words beside it), not checked (no active key, no answer). */
function ModelStatus({ row, onSaved }: { row: Row; onSaved: (p: Page) => void }) {
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const chip = checkChip(row.check);

  async function test() {
    setBusy(true);
    setProblem(null);
    const env = await send("post", "/api/v1/admin/agents/{agent}:test", { agent: row.agent });
    setBusy(false);
    if (env.errors?.length || !env.data) { setProblem(env.errors?.[0]?.message ?? "no answer"); return; }
    onSaved(env.data);
  }

  return (
    <div className="model-status" data-testid={`agent-status-${row.agent}`}>
      <span className={`chip ${chip.tone}`} title={row.check ? `${row.check.said} (${when(row.check.at)})` : ""}
            data-testid={`agent-check-${row.agent}`}><span className="chip-dot" />{chip.label}</span>
      <button type="button" className="btn small" disabled={busy} onClick={() => void test()}
              data-testid={`agent-test-${row.agent}`}>{busy ? "Asking…" : "Test"}</button>
      {row.check && <div className="muted" data-testid={`agent-check-said-${row.agent}`}>{row.check.said}</div>}
      {problem && <span className="banner err" data-testid={`agent-test-problem-${row.agent}`}>{problem}</span>}
    </div>
  );
}

/** A provider's model, picked from its own ids (`modelOptions`), or typed: for another OpenAI-compatible service whose
 *  key has listed none yet (Keys → Test lists them), and through "another model…" for an id the list lacks (the review
 *  of P21: a model past the list's cut could not be chosen). The provider is asked about a typed id on save. */
function ModelPick({ page, provider, value, saved, onChange, testId }: {
  page: Page; provider: string; value: string; saved: string; onChange: (model: string) => void; testId: string;
}) {
  const [typing, setTyping] = useState(false);
  const options = modelOptions(page.models, provider, saved, value);
  if (options.length === 0 || typing) {
    return (
      <label>Model<input value={value} onChange={(e) => onChange(e.target.value)} data-testid={testId}
                         placeholder="the model's id, as the service lists it" />
        {options.length > 0 && (
          <button type="button" className="btn small" onClick={() => setTyping(false)} data-testid={`${testId}-list`}>
            Pick from the list</button>
        )}
      </label>
    );
  }
  const listed = page.models[provider] ?? [];
  return (
    <label>Model
      <select value={value} onChange={(e) => (e.target.value === ANOTHER_MODEL ? setTyping(true) : onChange(e.target.value))}
              data-testid={testId}>
        {!value && <option value="">choose a model</option>}
        {options.map((m) => m === ANOTHER_MODEL
          ? <option key={m} value={m}>another model… (type its id)</option>
          : <option key={m} value={m}>{m}{listed.includes(m) ? "" : " (not in the provider's list)"}</option>)}
      </select>
    </label>
  );
}

/** The efforts a provider takes: Claude's own, GroqCloud's (low, medium, high), none for the others. */
function effortsFor(page: Page, provider: string): string[] {
  return provider === "bedrock" || provider === "anthropic" ? page.efforts : provider === "groq" ? page.groq_efforts : [];
}

/** A provider's one-click model (or its list's first) and effort, the form's starting point when the provider is changed
 *  in it. */
function defaultsFor(page: Page, provider: string): { model: string; effort: string } {
  const c = page.choices.find((x) => x.provider === provider);
  return { model: firstModel(page.models, provider, c?.model ?? ""), effort: c?.effort ?? "" };
}

/** "a", "a and b", "a, b and c". */
function listed(items: string[]): string {
  return items.length < 2 ? (items[0] ?? "") : `${items.slice(0, -1).join(", ")} and ${items[items.length - 1]}`;
}

/** What the one-click models can do, said from what the API reports of each (`tools`, `reads_scans`), never assumed. */
export function capabilitiesSentence(choices: Pick<Choice, "label" | "tools" | "reads_scans">[]): string {
  if (choices.length === 0) return "";
  const noTools = choices.filter((c) => !c.tools).map((c) => c.label);
  const scans = choices.filter((c) => c.reads_scans).map((c) => c.label);
  const tools = noTools.length === 0 ? "Every one-click model calls tools"
    : `${listed(noTools)} ${noTools.length === 1 ? "calls" : "call"} no tools`;
  const reads = scans.length === 0 ? "none reads a scanned page itself (each reads its OCR text)"
    : scans.length === choices.length ? "every one reads a scanned page itself"
    : `only ${listed(scans)} ${scans.length === 1 ? "reads" : "read"} a scanned page itself (the others read its OCR text)`;
  return `${tools}; ${reads}.`;
}

/** The one banner for the one-click models whose provider has no active key (proposal P4: it was a note on each of them,
 *  on every agent's row): null when every one has its key. */
export function noKeySentence(choices: Pick<Choice, "label" | "provider" | "has_active_key">[],
                              providerLabel: (provider: string) => string): string | null {
  const waiting = choices.filter((c) => !c.has_active_key);
  if (waiting.length === 0) return null;
  const providers = [...new Set(waiting.map((c) => providerLabel(c.provider)))];
  return `No active key for ${listed(providers)}: ${listed(waiting.map((c) => c.label))} cannot be chosen until one is added.`;
}

/** What a model can do, in small marks, as the API reports it: whether it calls tools, whether it reads a scanned page
 *  itself. */
function Capabilities({ choice }: { choice: Choice }) {
  return (
    <span className="model-caps">
      {choice.tools
        ? <span className="cap-yes">tools ✓</span>
        : <span title="Calls no tools: it answers from what it is sent">no tools</span>}
      {choice.reads_scans
        ? <span className="cap-yes">reads scans ✓</span>
        : <span title="Reads text only: a scanned page reaches it as the OCR's text">text only</span>}
    </span>
  );
}

/** The three one-click models on an agent's row. The active one is marked; one whose provider has no active key is
 *  disabled and says where to add one. Another one opens a dialog with the change and its reason; Confirm sends it. */
function OneClick({ row, page, onSaved }: { row: Row; page: Page; onSaved: (p: Page) => void }) {
  const [busy, setBusy] = useState<string | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [reason, setReason] = useState("");

  async function pick(c: Choice) {
    if (c.id === row.choice) return;
    setBusy(c.id);
    setProblem(null);
    const env = await send("put", "/api/v1/admin/agents/{agent}", { agent: row.agent },
                           { provider: c.provider, model: c.model, effort: c.effort, fallback: "", reason: reason.trim() });
    setBusy(null);
    if (env.errors?.length || !env.data) { setProblem(env.errors?.[0]?.message ?? "no answer"); return; }
    setReason("");
    onSaved(env.data);
  }

  return (
    <>
      <div className="model-pick" role="group" aria-label={`Model for ${row.label}`} data-testid={`agent-choices-${row.agent}`}>
        {page.choices.map((c) => {
          const on = c.id === row.choice;
          const name = (
            <>
              <span className="model-choice-name">
                {c.label}{on && <span className="model-choice-on"> · in use</span>}
                {busy === c.id && <span className="model-choice-on"> · switching…</span>}
              </span>
              <Capabilities choice={c} />
              {!c.has_active_key && <span className="model-choice-note">Add a key under Keys</span>}
            </>
          );
          // the model in use: marked, and a press changes nothing
          if (on) {
            return (
              <button key={c.id} type="button" className="model-choice on" aria-pressed disabled={!c.has_active_key || busy !== null}
                      title={c.has_active_key ? `${c.model}${c.effort ? `, effort ${c.effort}` : ""}` : "Add a key under Keys"}
                      data-testid={`agent-choice-${row.agent}-${c.id}`}>
                {name}
              </button>
            );
          }
          return (
            <ConfirmAction key={c.id} className="model-choice" disabled={!c.has_active_key || busy !== null} onConfirm={() => pick(c)}
                           testId={`agent-choice-${row.agent}-${c.id}`} label={name} title={`Put ${row.label} on ${c.label}?`}
                           pressed={false} tip={c.has_active_key ? `${c.model}${c.effort ? `, effort ${c.effort}` : ""}` : "Add a key under Keys"}
                           confirmLabel="Switch" reason={{ value: reason, onChange: setReason, suggestions: [ONE_CLICK] }}
                           consequence={`${c.model}${c.effort ? `, effort ${c.effort}` : ""}. ${switchAllConsequence(1, servicesOf(page, [c.provider]))}`} />
          );
        })}
      </div>
      {problem && <span className="banner err" data-testid={`agent-choice-problem-${row.agent}`}>{problem}</span>}
    </>
  );
}

/** One click for every agent at once (plan 2026-11-24 §3): Free, In-house only, Claude demo, Claude all Opus, each with
 *  its estimated cost for one delivery of about ten files (an estimate until the calibration run measures it). Since
 *  UX-21 in the "Switch every agent" side panel, above the form. */
function Presets({ page, onSaved }: { page: Page; onSaved: (p: Page) => void }) {
  const [busy, setBusy] = useState<string | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [reason, setReason] = useState("");

  async function apply(id: string) {
    setBusy(id);
    setProblem(null);
    const env = await send("post", "/api/v1/admin/agents:preset", {}, { preset: id, reason: reason.trim() });
    setBusy(null);
    if (env.errors?.length || !env.data) { setProblem(env.errors?.[0]?.message ?? "no answer"); return; }
    setReason("");
    onSaved(env.data);
  }

  return (
    <>
      <h3 className="mt-0">Presets</h3>
      <p className="muted m-0">
        A preset puts every agent on its models once confirmed; the next run of each takes it. The cost is an estimate for
        one delivery of about ten files, until the first Claude run measures it.
      </p>
      <div className="model-pick" role="group" aria-label="Presets" data-testid="agent-presets">
        {page.presets.map((p) => (
          <ConfirmAction key={p.id} className={`model-choice${p.current ? " on" : ""}`} disabled={p.missing_keys.length > 0 || busy !== null}
                         onConfirm={() => apply(p.id)} testId={`agent-preset-${p.id}`} title={`Put every agent on “${p.label}”?`}
                         pressed={p.current} tip={p.what}
                         confirmLabel="Switch every agent" reason={{ value: reason, onChange: setReason, suggestions: [ONE_CLICK] }}
                         consequence={`${p.what} ${switchAllConsequence(page.agents.length, servicesOf(page, p.providers))}`}
                         label={<>
                           <span className="model-choice-name">
                             {p.label}{p.current && <span className="model-choice-on"> · in use</span>}
                             {busy === p.id && <span className="model-choice-on"> · switching…</span>}
                           </span>
                           <span className="model-caps">{p.usd_per_delivery > 0 ? `≈ $${p.usd_per_delivery.toFixed(2)} a delivery` : "no charge"}</span>
                           <span className="model-choice-note">{p.what}</span>
                           {p.missing_keys.length > 0 && <span className="model-choice-note">Add a key under Keys first</span>}
                         </>} />
        ))}
      </div>
      {problem && <div className="banner err mt-10" data-testid="agent-preset-problem">{problem}</div>}
    </>
  );
}

/** The one form that sets a model in detail (H1 plan Task 18, UX-21: it was two, one behind each agent's "More…" and one
 *  for every agent): any provider, a model it lists (or typed), an effort and, on Claude, a fallback, with a reason. For
 *  one agent (`row`) Save sends it, as that agent's form did. For every agent (no `row`; the owner, 2026-11-11: Claude on
 *  Bedrock, or back to the in-house model when Bedrock is lost) it is confirmed first, naming how many agents move and
 *  where their client files go; a provider whose key is not active is refused by the API, and offered here only once it
 *  is. Enter in the form sends nothing. */
function ModelForm({ page, row, onSaved }: { page: Page; row?: Row; onSaved: (p: Page) => void }) {
  // the form starts from the agent's setting; for every agent, from the server's environment, which takes no model
  const base = row ?? { provider: "environment", model: "", effort: "", fallback: "" };
  const [provider, setProvider] = useState(base.provider);
  const [model, setModel] = useState(base.model);
  const [effort, setEffort] = useState(base.effort);
  const [fallback, setFallback] = useState(base.fallback);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const chosen = page.providers.find((p) => p.id === provider);
  const needsModel = chosen?.needs_model ?? false;
  const claude = provider === "bedrock" || provider === "anthropic";
  const efforts = effortsFor(page, provider);
  const usable = !needsModel || Boolean(chosen?.has_active_key);
  const same = provider === base.provider;
  // one agent's Save waits for something that differs from its setting
  const changed = !row || !same || (needsModel && model.trim() !== row.model)
    || (efforts.length > 0 && effort !== row.effort) || (claude && fallback !== row.fallback);
  const server = page.environment;         // what "as the server's environment says" runs on
  const id = (part: string) => (row ? `agent-${part}-${row.agent}` : `switch-${part}`);

  function changeProvider(next: string) {
    setProvider(next);
    const d = next === base.provider ? base : defaultsFor(page, next);
    setModel(d.model);
    setEffort(d.effort);
    setFallback(next === base.provider ? base.fallback : "");
  }

  async function save() {
    setBusy(true);
    setProblem(null);
    setDone(null);
    const body = { provider, model: needsModel ? model.trim() : "", effort: efforts.length ? effort : "",
                   fallback: claude ? fallback : "", reason: reason.trim() };
    const env = row ? await send("put", "/api/v1/admin/agents/{agent}", { agent: row.agent }, body)
      : await send("put", "/api/v1/admin/agents", {}, body);
    setBusy(false);
    if (env.errors?.length || !env.data) { setProblem(env.errors?.[0]?.message ?? "no answer"); return; }
    setReason("");
    if (!row) setDone(`Every agent now: ${chosen?.label ?? provider}${needsModel ? ` · ${model.trim()}` : ""}. The next run of each takes it.`);
    onSaved(env.data);
    focusSoon(row ? `agent-now-${row.agent}` : "switch-done");   // its Save waits for the next change: the focus moves to the new state
  }

  return (
    <>
      <form className="admin-filter" onSubmit={(e) => e.preventDefault()}
            data-testid={row ? `agent-editor-${row.agent}` : "switch-every-agent"}>
        <label>Provider
          <select value={provider} onChange={(e) => changeProvider(e.target.value)} data-testid={id("provider")}>
            {page.providers.map((p) => (
              <option key={p.id} value={p.id}>{p.label}{p.needs_model && !p.has_active_key ? " (no active key: add one under Keys)" : ""}</option>
            ))}
          </select>
        </label>
        {needsModel && (
          <ModelPick page={page} provider={provider} value={model} saved={same ? base.model : ""} onChange={setModel}
                     testId={id("model")} />
        )}
        {efforts.length > 0 && (
          <label>Effort
            <select value={effort} onChange={(e) => setEffort(e.target.value)} data-testid={id("effort")}>
              <option value="">the model&apos;s default</option>
              {efforts.map((e) => <option key={e} value={e}>{e}</option>)}
            </select>
          </label>
        )}
        {claude && (
          <label>Fallback model
            <select value={fallback} onChange={(e) => setFallback(e.target.value)} data-testid={id("fallback")}>
              <option value="">none</option>
              {pickList(page.models, provider, same ? base.fallback : "").filter((m) => m !== model.trim())
                .map((m) => <option key={m} value={m}>{m}</option>)}
            </select>
          </label>
        )}
        <label>Why<input value={reason} onChange={(e) => setReason(e.target.value)} data-testid={id("reason")}
                         placeholder={row ? "the reason, kept with the change" : "kept with each agent's change"} /></label>
        {row ? (
          <button type="button" className="btn primary" disabled={busy || !changed || !reason.trim() || (needsModel && !model.trim())}
                  onClick={() => void save()} data-testid={`agent-save-${row.agent}`}>Save</button>
        ) : <>
        <ConfirmAction className="btn primary" testId="switch-submit" label="Switch every agent" confirmLabel="Switch every agent"
                       disabled={busy || !usable || !reason.trim() || (needsModel && !model.trim())} onConfirm={save}
                       title={`Put every agent on “${chosen?.label ?? provider}${needsModel ? ` · ${model.trim()}` : ""}”?`}
                       consequence={provider === "off" || (provider === "environment" && !server.enabled)
                         ? `All ${page.agents.length} agents stop using a model from their next run: each step goes on its manual path.`
                         : switchAllConsequence(page.agents.length,
                                                servicesOf(page, [provider === "environment" ? server.provider ?? "" : provider]))} />
        </>}
      </form>
      {problem && <div className="banner err mt-10" data-testid={id("problem")}>{problem}</div>}
      {done && <div className="banner ok mt-10" role="status" tabIndex={-1} data-testid="switch-done">{done}</div>}
    </>
  );
}

/** The failover list in one sentence, as the page's setting row reads it: the models in order, those with no active key
 *  named as skipped (`label` and `hasKey` by the choice's id). */
export function chainSentence(ids: string[], label: (id: string) => string, hasKey: (id: string) => boolean): string {
  if (ids.length === 0) return "No model is listed: an agent whose model cannot answer stops and says why.";
  const skipped = ids.filter((id) => !hasKey(id)).map(label);
  return `An agent whose model cannot answer goes on with ${listed(ids.map(label))}, in that order.`
    + (skipped.length ? ` ${listed(skipped)} ${skipped.length === 1 ? "has" : "have"} no active key and ${skipped.length === 1 ? "is" : "are"} skipped.` : "");
}

/** What every agent goes on with when its own model cannot answer (the owner, 2026-11-22: "switch at that moment to
 *  another, so the task continues"): an ordered list of the one-click models, each with what its service does with the
 *  files it is sent. Saving needs a reason and the step-up: a cloud model here receives client files. Since UX-21 the
 *  page says the list in one sentence (`chainSentence`) and this editor opens in the side panel from its Change; keyed by
 *  the list's last change, so it starts again from the saved list. */
function FailoverChain({ page, onSaved }: { page: Page; onSaved: (p: Page) => void }) {
  const [order, setOrder] = useState<string[]>(page.chain.choices);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const byId = new Map(page.choices.map((c) => [c.id, c]));
  const left = page.choices.filter((c) => !order.includes(c.id));
  const changed = order.join("|") !== page.chain.choices.join("|");

  function move(i: number, by: number) {
    const next = [...order];
    const [x] = next.splice(i, 1);
    next.splice(i + by, 0, x);
    setOrder(next);
  }

  async function save() {
    setBusy(true);
    setProblem(null);
    const env = await send("put", "/api/v1/admin/agent-chain", {}, { choices: order, reason });
    setBusy(false);
    if (env.errors?.length || !env.data) { setProblem(env.errors?.[0]?.message ?? "no answer"); return; }
    setReason("");
    onSaved(env.data);
    focusSoon("chain-last-head");      // the panel is drawn again from the saved list: the focus moves to its last change
  }

  return (
    <>
      <p className="muted mt-0" data-testid="chain-notice">{page.chain.notice}</p>
      {order.length === 0
        ? <p data-testid="chain-empty">No model is listed: an agent whose model cannot answer stops and says why.</p>
        : (
          <ol className="chain-list" data-testid="chain-list">
            {order.map((id, i) => {
              const c = byId.get(id);
              return (
                <li key={id} data-testid={`chain-${id}`}>
                  <strong>{c?.label ?? id}</strong>
                  {c && !c.has_active_key && <span className="chip high"><span className="chip-dot" />no active key: skipped</span>}
                  <div className="muted">{c?.terms}</div>
                  <span className="chain-moves">
                    <button type="button" className="btn small" disabled={i === 0} onClick={() => move(i, -1)}
                            aria-label={`Move ${c?.label ?? id} up`}><Icon name="arrowu" /></button>
                    <button type="button" className="btn small" disabled={i === order.length - 1} onClick={() => move(i, 1)}
                            aria-label={`Move ${c?.label ?? id} down`}><Icon name="arrowd" /></button>
                    <button type="button" className="btn small" onClick={() => setOrder(order.filter((x) => x !== id))}
                            aria-label={`Take ${c?.label ?? id} out`}>Take out</button>
                  </span>
                </li>
              );
            })}
          </ol>
        )}
      {left.length > 0 && (
        <div className="chain-add" role="group" aria-label="Add a model to the list">
          {left.map((c) => (
            <button key={c.id} type="button" className="btn small" data-testid={`chain-add-${c.id}`}
                    onClick={() => setOrder([...order, c.id])} title={c.terms}>+ {c.label}</button>
          ))}
        </div>
      )}
      <div className="chain-save">
        <label>Why<input value={reason} onChange={(e) => setReason(e.target.value)} data-testid="chain-reason"
                         placeholder="kept with the change" /></label>
        <button type="button" className="btn primary" disabled={busy || !changed || !reason.trim()} onClick={() => void save()}
                data-testid="chain-save">Save the list</button>
      </div>
      {problem && <div className="banner err mt-10" data-testid="chain-problem">{problem}</div>}
      <h3 className="mt-16" id="chain-last-head" tabIndex={-1}>Its last change</h3>
      <p className="muted m-0" data-testid="chain-last">
        {page.chain.set_at
          ? <>Set {when(page.chain.set_at)}: {page.chain.reason}{page.chain.set_by ? ` (${page.chain.set_by})` : ""}</>
          : "Never set."}
      </p>
    </>
  );
}

/** One change of an agent's model, as the changes lists show it. */
function ChangeLine({ h }: { h: Page["history"][number] }) {
  return (
    <li>
      {when(h.at)} · <strong>{h.agent}</strong> → {h.provider}{h.model ? ` · ${h.model}` : ""} · {h.reason}
      <span className="muted"> ({h.by})</span>
    </li>
  );
}

/** The changes the page shows before "All … changes" opens the rest. */
const RECENT = 3;

/** One agent in the side panel, as current → change → history: its setting, where it runs now and its provider's last
 *  answer (with Test); its one-click models and the form for any other model, effort or fallback; its own changes. */
function AgentDetail({ row, page, onSaved }: { row: Row; page: Page; onSaved: (p: Page) => void }) {
  const mine = page.history.filter((h) => h.agent === row.agent);
  const asks = page.providers.find((p) => p.id === row.provider)?.needs_model ?? false;
  return (
    <div data-testid={`agent-detail-${row.agent}`}>
      <h3 className="mt-0" id={`agent-now-${row.agent}`} tabIndex={-1}>Now</h3>
      <dl className="kv-list">
        <dt>Set to</dt>
        <dd>
          {row.provider_label}{row.model ? <> · <code>{row.model}</code></> : null}
          {row.effort ? <div className="muted">effort {row.effort}</div> : null}
          {row.fallback ? <div className="muted">fallback <code>{row.fallback}</code></div> : null}
        </dd>
        <dt>Runs on now</dt>
        <dd><RunsOn row={row} testId={`agent-detail-runs-on-${row.agent}`} /></dd>
        {asks && <><dt>Its provider says</dt><dd><ModelStatus row={row} onSaved={onSaved} /></dd></>}
        <dt>Last change</dt>
        <dd>{row.set_at ? <>{when(row.set_at)}<div className="muted">{row.reason}{row.set_by ? ` (${row.set_by})` : ""}</div></>
                        : <span className="muted">never</span>}</dd>
      </dl>
      <h3 className="mt-16">Change</h3>
      <p className="muted m-0">
        A click, then Switch with a reason, puts it on a one-click model, on its provider&apos;s active key
        (<Link href="/admin/keys">Keys</Link>); the next run takes it, nothing restarts. {capabilitiesSentence(page.choices)}
      </p>
      {/* after a one-click change its button is the one in use: the focus moves to the new state */}
      <OneClick row={row} page={page} onSaved={(next) => { onSaved(next); focusSoon(`agent-now-${row.agent}`); }} />
      <p className="muted mt-16 mb-8">
        Or any other model its provider lists (a key&apos;s Test under Keys lists them), its effort (how much the model
        thinks, and so its cost and speed) or, on Claude, a fallback model. Saving asks the provider whether it serves the
        model: one it does not serve is refused in its words.
      </p>
      {/* keyed by the setting, so the form starts again from it after any change */}
      <ModelForm key={`${row.provider}|${row.model}|${row.effort}|${row.fallback}|${row.set_at ?? ""}`}
                 row={row} page={page} onSaved={onSaved} />
      <h3 className="mt-16">Its changes</h3>
      {mine.length === 0 ? <p className="muted m-0">No change yet.</p> : (
        <ul className="plain-list" data-testid={`agent-detail-history-${row.agent}`}>
          {mine.map((h) => <ChangeLine key={h.at} h={h} />)}
        </ul>
      )}
    </div>
  );
}

/** The side panel's items besides an agent: every agent at once (the presets and the form), and the failover list. */
const EVERY = "every";
const CHAIN = "chain";
const OPENERS: Record<string, string> = { [EVERY]: "switch-open", [CHAIN]: "chain-open" };

export function AgentModels({ initial }: { initial: Page }) {
  const [page, setPage] = useState(initial);
  // what the side panel shows (an agent, every agent or the failover list) and the button that opened it, which has the
  // focus back when the panel closes
  const [open, setOpen] = useState<string | null>(null);
  const [opener, setOpener] = useState<string | null>(null);
  const closing = useFocusOnClose(open, opener);
  const env = page.environment;
  const now = [...new Set(page.agents.map((a) => (a.runs_on.enabled ? `${a.runs_on.provider} · ${a.runs_on.model}` : "off")))];
  const at = page.agents.findIndex((a) => a.agent === open);
  const row = at >= 0 ? page.agents[at] : null;
  const choice = (id: string) => page.choices.find((c) => c.id === id);
  const noKey = noKeySentence(page.choices, (provider) => page.providers.find((p) => p.id === provider)?.label ?? provider);
  const preset = page.presets.find((p) => p.current);

  function show(id: string) {
    setOpen(id);
    setOpener(OPENERS[id] ?? `agent-open-${id}`);
  }

  function close() {
    closing();
    setOpen(null);
  }

  return (
    <>
      {noKey && <div className="banner warn mb-16" data-testid="agents-no-key">{noKey} <Link href="/admin/keys">Add a key under Keys</Link></div>}
      <Panel title="Each agent's model">
        <p className="muted mt-0">
          An agent left &ldquo;as the server&apos;s environment says&rdquo; runs on{" "}
          <strong>{env.enabled ? `${env.provider} · ${env.model}` : "nothing (agents off)"}</strong>.
        </p>
        <div className="panel-row" data-testid="every-agent-now">
          <span className="flex-1 minw-200">
            Running now on <strong data-testid="agents-now">{now.join(", ")}</strong>.{" "}
            <span data-testid="preset-now">{preset ? <>The &ldquo;{preset.label}&rdquo; preset is in use.</>
                                                    : "No preset matches the agents' models now."}</span>
          </span>
          <button type="button" className="btn" onClick={() => show(EVERY)} aria-expanded={open === EVERY}
                  data-testid="switch-open">Switch every agent</button>
        </div>
        <div className="panel-row" data-testid="chain-now">
          <span className="flex-1 minw-200">
            <strong>When a model cannot answer:</strong>{" "}
            {chainSentence(page.chain.choices, (id) => choice(id)?.label ?? id, (id) => choice(id)?.has_active_key ?? false)}
            {page.chain.set_at && <span className="muted"> Last set {when(page.chain.set_at)}.</span>}
          </span>
          <button type="button" className="btn" onClick={() => show(CHAIN)} aria-expanded={open === CHAIN}
                  data-testid="chain-open">Change the list</button>
        </div>
        <div className="table-scroll mt-16">
          <table className="admin-table" data-testid="admin-agents">
            <thead>
              <tr><th>Agent</th><th>Set to</th><th>Runs on now</th><th><span className="sr-only">Change</span></th></tr>
            </thead>
            <tbody>
              {page.agents.map((a) => {
                const asks = page.providers.find((p) => p.id === a.provider)?.needs_model ?? false;
                const chip = checkChip(a.check);
                return (
                  <tr key={a.agent} data-testid={`agent-row-${a.agent}`} aria-current={open === a.agent ? "true" : undefined}>
                    <td><strong>{a.label}</strong></td>
                    {/* a line a row: the model is in "Runs on now"; its id, effort, fallback and last change with its reason
                        are in the side panel, and every change in the list below */}
                    <td data-testid={`agent-set-${a.agent}`}>{a.provider_label}</td>
                    <td className="nowrap">
                      <RunsOn row={a} brief />
                      {/* the provider's last answer about the model; its words and Test are in the side panel */}
                      {asks && (
                        <> <span className={`chip ${chip.tone}`} title={a.check ? `${a.check.said} (${when(a.check.at)})` : ""}
                                 data-testid={`row-check-${a.agent}`}><span className="chip-dot" />{chip.label}</span></>
                      )}
                    </td>
                    <td>
                      <button type="button" className="btn small" onClick={() => show(a.agent)} aria-expanded={open === a.agent}
                              aria-label={`Change ${a.label}`} data-testid={`agent-open-${a.agent}`}>Change</button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </Panel>
      <Panel title="Changes">
        {page.history.length === 0 ? <p className="muted m-0">No change yet.</p> : (
          <>
            <ul className="plain-list" data-testid="admin-agent-history">
              {page.history.slice(0, RECENT).map((h) => <ChangeLine key={`${h.agent}-${h.at}`} h={h} />)}
            </ul>
            {page.history.length > RECENT && (
              <details className="model-more" data-testid="admin-agent-history-more">
                <summary>All {page.history.length} changes</summary>
                <ul className="plain-list">
                  {page.history.slice(RECENT).map((h) => <ChangeLine key={`${h.agent}-${h.at}`} h={h} />)}
                </ul>
              </details>
            )}
          </>
        )}
      </Panel>
      {row && (
        <SidePanel title={row.label} label={`Agent ${row.label}`} onClose={close} testId="agent-panel"
                   position={`${at + 1} of ${page.agents.length}`}
                   onPrev={at > 0 ? () => show(page.agents[at - 1].agent) : null}
                   onNext={at < page.agents.length - 1 ? () => show(page.agents[at + 1].agent) : null}>
          <AgentDetail row={row} page={page} onSaved={setPage} />
        </SidePanel>
      )}
      {open === EVERY && (
        <SidePanel title="Switch every agent" label="Switch every agent" onClose={close} testId="agent-panel">
          <p className="mt-0" id="every-now" tabIndex={-1}>Running now on <strong>{now.join(", ")}</strong>.</p>
          {/* after a preset the focus moves to what every agent runs on now */}
          <Presets page={page} onSaved={(next) => { setPage(next); focusSoon("every-now"); }} />
          <h3 className="mt-16">Or one model for every agent</h3>
          <p className="muted mt-0 mb-8">
            Puts all {page.agents.length} agents on one model at once, for example back on the in-house model (&ldquo;as the
            server&apos;s environment says&rdquo;) if Claude on Bedrock stops answering, and onto Claude again later.
          </p>
          <ModelForm page={page} onSaved={setPage} />
          <p className="muted mt-16 mb-0">Each agent&apos;s change is kept with who made it and why, in the page&apos;s Changes.</p>
        </SidePanel>
      )}
      {open === CHAIN && (
        <SidePanel title="When a model cannot answer" label="When a model cannot answer" onClose={close} testId="agent-panel">
          <FailoverChain key={page.chain.set_at ?? "none"} page={page} onSaved={setPage} />
        </SidePanel>
      )}
    </>
  );
}
