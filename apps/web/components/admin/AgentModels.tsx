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
// person did not choose or type.

import Link from "next/link";
import { useState } from "react";

import { ConfirmAction } from "@/components/admin/Confirm";
import { Panel } from "@/components/kit/Panel";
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

function RunsOn({ row }: { row: Row }) {
  const r = row.runs_on;
  return r.enabled
    ? <span className="chip low" data-testid={`runs-on-${row.agent}`}><span className="chip-dot" />{r.provider} · {r.model}
        {(r.then ?? []).length > 0 && <span className="muted"> · then {(r.then ?? []).join(", ")}</span>}</span>
    : <span className="chip high" data-testid={`runs-on-${row.agent}`} title={r.problem ?? ""}>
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

/** What a model can do, in small marks: every one calls tools; only Claude reads a scanned page itself. */
function Capabilities({ choice }: { choice: Choice }) {
  return (
    <span className="model-caps">
      <span className="cap-yes">tools ✓</span>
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

/** The detailed form behind "More…": any provider, a model name, an effort and (on Claude) a fallback, with a reason. */
function AgentEditor({ row, page, onSaved }: { row: Row; page: Page; onSaved: (p: Page) => void }) {
  const [provider, setProvider] = useState(row.provider);
  const [model, setModel] = useState(row.model);
  const [effort, setEffort] = useState(row.effort);
  const [fallback, setFallback] = useState(row.fallback);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const needsModel = page.providers.find((p) => p.id === provider)?.needs_model ?? false;
  const claude = provider === "bedrock" || provider === "anthropic";
  const efforts = effortsFor(page, provider);
  const changed = provider !== row.provider || (needsModel && model.trim() !== row.model)
    || (efforts.length > 0 && effort !== row.effort) || (claude && fallback !== row.fallback);

  function changeProvider(next: string) {
    setProvider(next);
    const d = next === row.provider ? { model: row.model, effort: row.effort } : defaultsFor(page, next);
    setModel(d.model);
    setEffort(d.effort);
    setFallback(next === row.provider ? row.fallback : "");
  }

  async function save() {
    setBusy(true);
    setProblem(null);
    const env = await send("put", "/api/v1/admin/agents/{agent}", { agent: row.agent },
                           { provider, model: needsModel ? model.trim() : "", effort: efforts.length ? effort : "",
                             fallback: claude ? fallback : "", reason: reason.trim() });
    setBusy(false);
    if (env.errors?.length || !env.data) { setProblem(env.errors?.[0]?.message ?? "no answer"); return; }
    setReason("");
    onSaved(env.data);
  }

  return (
    <div className="admin-filter" data-testid={`agent-editor-${row.agent}`}>
      <label>Provider
        <select value={provider} onChange={(e) => changeProvider(e.target.value)} data-testid={`agent-provider-${row.agent}`}>
          {page.providers.map((p) => (
            <option key={p.id} value={p.id}>{p.label}{p.needs_model && !p.has_active_key ? " (no active key)" : ""}</option>
          ))}
        </select>
      </label>
      {needsModel && (
        <ModelPick page={page} provider={provider} value={model} saved={provider === row.provider ? row.model : ""}
                   onChange={setModel} testId={`agent-model-${row.agent}`} />
      )}
      {efforts.length > 0 && (
        <label>Effort
          <select value={effort} onChange={(e) => setEffort(e.target.value)} data-testid={`agent-effort-${row.agent}`}>
            <option value="">the model&apos;s default</option>
            {efforts.map((e) => <option key={e} value={e}>{e}</option>)}
          </select>
        </label>
      )}
      {claude && (
        <label>Fallback model
          <select value={fallback} onChange={(e) => setFallback(e.target.value)} data-testid={`agent-fallback-${row.agent}`}>
            <option value="">none</option>
            {pickList(page.models, provider, provider === row.provider ? row.fallback : "").filter((m) => m !== model.trim())
              .map((m) => <option key={m} value={m}>{m}</option>)}
          </select>
        </label>
      )}
      <label>Why<input value={reason} onChange={(e) => setReason(e.target.value)} placeholder="the reason, kept with the change"
                       data-testid={`agent-reason-${row.agent}`} /></label>
      <button type="button" className="btn primary" disabled={busy || !changed || !reason.trim() || (needsModel && !model.trim())}
              onClick={() => void save()} data-testid={`agent-save-${row.agent}`}>Save</button>
      {problem && <span className="banner err" data-testid={`agent-problem-${row.agent}`}>{problem}</span>}
    </div>
  );
}

/** One click for every agent at once (plan 2026-11-24 §3): Free, In-house only, Claude demo, Claude all Opus, each with
 *  its estimated cost for one delivery of about ten files (an estimate until the calibration run measures it). */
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
    <Panel title="Presets">
      <p className="muted mt-0">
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
    </Panel>
  );
}

/** Every agent onto one provider in one step (the owner, 2026-11-11): Claude on Bedrock, or back to the in-house model
 *  when Bedrock is lost. A provider whose key is not active is refused by the API, and offered here only once it is. */
function SwitchEveryAgent({ page, onSaved }: { page: Page; onSaved: (p: Page) => void }) {
  const [provider, setProvider] = useState("environment");
  const [model, setModel] = useState("");      // the provider starts as the server's environment, which takes no model
  const [effort, setEffort] = useState("");
  const [fallback, setFallback] = useState("");
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const chosen = page.providers.find((p) => p.id === provider);
  const needsModel = chosen?.needs_model ?? false;
  const claude = provider === "bedrock" || provider === "anthropic";
  const efforts = effortsFor(page, provider);
  const usable = !needsModel || Boolean(chosen?.has_active_key);
  const now = [...new Set(page.agents.map((a) => (a.runs_on.enabled ? `${a.runs_on.provider} · ${a.runs_on.model}` : "off")))];
  const server = page.environment;         // what "as the server's environment says" runs on

  function changeProvider(next: string) {
    setProvider(next);
    const d = defaultsFor(page, next);
    setModel(d.model);
    setEffort(d.effort);
    setFallback("");
  }

  async function save() {
    setBusy(true);
    setProblem(null);
    setDone(null);
    const env = await send("put", "/api/v1/admin/agents", {},
                           { provider, model: needsModel ? model.trim() : "", effort: efforts.length ? effort : "",
                             fallback: claude ? fallback : "", reason: reason.trim() });
    setBusy(false);
    if (env.errors?.length || !env.data) { setProblem(env.errors?.[0]?.message ?? "no answer"); return; }
    setReason("");
    setDone(`Every agent now: ${chosen?.label ?? provider}${needsModel ? ` · ${model.trim()}` : ""}. The next run of each takes it.`);
    onSaved(env.data);
  }

  return (
    <Panel title="Switch every agent">
      <p className="muted mt-0">
        Puts all {page.agents.length} agents on one model at once, for example back on the in-house model (&ldquo;as the
        server&apos;s environment says&rdquo;) if Claude on Bedrock stops answering, and onto Claude again later. Running
        now on: <strong data-testid="agents-now">{now.join(", ")}</strong>.
      </p>
      {/* Enter in the form sends nothing: only the dialog's confirming button switches */}
      <form className="admin-filter" onSubmit={(e) => e.preventDefault()} data-testid="switch-every-agent">
        <label>Provider
          <select value={provider} onChange={(e) => changeProvider(e.target.value)} data-testid="switch-provider">
            {page.providers.map((p) => (
              <option key={p.id} value={p.id}>{p.label}{p.needs_model && !p.has_active_key ? " (no active key: add one under Keys)" : ""}</option>
            ))}
          </select>
        </label>
        {needsModel && (
          <ModelPick page={page} provider={provider} value={model} saved="" onChange={setModel} testId="switch-model" />
        )}
        {efforts.length > 0 && (
          <label>Effort
            <select value={effort} onChange={(e) => setEffort(e.target.value)} data-testid="switch-effort">
              <option value="">the model&apos;s default</option>
              {efforts.map((e) => <option key={e} value={e}>{e}</option>)}
            </select>
          </label>
        )}
        {claude && (
          <label>Fallback model
            <select value={fallback} onChange={(e) => setFallback(e.target.value)} data-testid="switch-fallback">
              <option value="">none</option>
              {pickList(page.models, provider).filter((m) => m !== model.trim()).map((m) => <option key={m} value={m}>{m}</option>)}
            </select>
          </label>
        )}
        <label>Why<input value={reason} onChange={(e) => setReason(e.target.value)} placeholder="kept with each agent's change"
                         data-testid="switch-reason" /></label>
        <ConfirmAction className="btn primary" testId="switch-submit" label="Switch every agent" confirmLabel="Switch every agent"
                       disabled={busy || !usable || !reason.trim() || (needsModel && !model.trim())} onConfirm={save}
                       title={`Put every agent on “${chosen?.label ?? provider}${needsModel ? ` · ${model.trim()}` : ""}”?`}
                       consequence={provider === "off" || (provider === "environment" && !server.enabled)
                         ? `All ${page.agents.length} agents stop using a model from their next run: each step goes on its manual path.`
                         : switchAllConsequence(page.agents.length,
                                                servicesOf(page, [provider === "environment" ? server.provider ?? "" : provider]))} />
      </form>
      {problem && <div className="banner err mt-10" data-testid="switch-problem">{problem}</div>}
      {done && <div className="banner ok mt-10" data-testid="switch-done">{done}</div>}
    </Panel>
  );
}

/** What every agent goes on with when its own model cannot answer (the owner, 2026-11-22: "switch at that moment to
 *  another, so the task continues"): an ordered list of the one-click models, each with what its service does with the
 *  files it is sent. Saving needs a reason and the step-up: a cloud model here receives client files. */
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
  }

  return (
    <Panel title="When a model cannot answer">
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
      {page.chain.set_at && (
        <p className="muted" data-testid="chain-last">Last set {when(page.chain.set_at)}: {page.chain.reason}
          {page.chain.set_by ? ` (${page.chain.set_by})` : ""}</p>
      )}
      {problem && <div className="banner err mt-10" data-testid="chain-problem">{problem}</div>}
    </Panel>
  );
}

export function AgentModels({ initial }: { initial: Page }) {
  const [page, setPage] = useState(initial);
  const env = page.environment;
  return (
    <>
      <Presets page={page} onSaved={setPage} />
      <SwitchEveryAgent page={page} onSaved={setPage} />
      <FailoverChain key={page.chain.set_at ?? "none"} page={page} onSaved={setPage} />
      <Panel title="Each agent's model">
        <p className="muted mt-0">
          A click, then Switch with a reason, puts an agent on Qwen Coder (the in-house model), Claude, gpt-oss-120b (on
          GroqCloud) or Nemotron Ultra (NVIDIA&apos;s API catalog); the change is kept with who made it and why. Each uses
          its provider&apos;s active key (<Link href="/admin/keys">Keys</Link>), and the next run takes it: nothing restarts. Every one calls tools; only Claude reads a scanned page itself (the others read its OCR text).
          &ldquo;More…&rdquo; sets any other model its provider lists (a key&apos;s Test under Keys lists them), its effort
          (how much the model thinks, and so its cost and speed) or, on Claude, a fallback model. Saving asks the provider
          whether it serves the model: one it does not serve is refused in its words; its answer is the row&apos;s status,
          and Test asks again. An agent left &ldquo;as the server&apos;s environment says&rdquo; runs on{" "}
          <strong>{env.enabled ? `${env.provider} · ${env.model}` : "nothing (agents off)"}</strong>.
        </p>
        <div className="table-scroll">
          <table data-testid="admin-agents">
            <thead><tr><th>Agent</th><th>Set to</th><th>Runs on now</th><th>Last change</th></tr></thead>
            <tbody>
              {page.agents.map((a) => (
                <tr key={a.agent} data-testid={`agent-row-${a.agent}`}>
                  <td className="agent-cell">
                    <strong>{a.label}</strong>
                    <OneClick row={a} page={page} onSaved={setPage} />
                    <details className="model-more">
                      <summary data-testid={`agent-more-${a.agent}`}>More…</summary>
                      {/* keyed by the setting, so the form starts again from it after a one-click change */}
                      <AgentEditor key={`${a.provider}|${a.model}|${a.effort}|${a.fallback}|${a.set_at ?? ""}`}
                                   row={a} page={page} onSaved={setPage} />
                    </details>
                  </td>
                  <td>
                    {a.provider_label}{a.model ? <div className="muted"><code>{a.model}</code></div> : null}
                    {a.effort ? <div className="muted">effort {a.effort}</div> : null}
                    {a.fallback ? <div className="muted">fallback <code>{a.fallback}</code></div> : null}
                  </td>
                  <td>
                    <RunsOn row={a} />
                    {page.providers.find((p) => p.id === a.provider)?.needs_model && <ModelStatus row={a} onSaved={setPage} />}
                  </td>
                  <td>{a.set_at ? <>{when(a.set_at)}<div className="muted">{a.reason}{a.set_by ? ` (${a.set_by})` : ""}</div></>
                                : <span className="muted">never</span>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Panel>
      <Panel title="Changes">
        {page.history.length === 0 ? <p className="muted">No change yet.</p> : (
          <ul className="plain-list" data-testid="admin-agent-history">
            {page.history.map((h) => (
              <li key={`${h.agent}-${h.at}`}>
                {when(h.at)} · <strong>{h.agent}</strong> → {h.provider}{h.model ? ` · ${h.model}` : ""} · {h.reason}
                <span className="muted"> ({h.by})</span>
              </li>
            ))}
          </ul>
        )}
      </Panel>
    </>
  );
}
