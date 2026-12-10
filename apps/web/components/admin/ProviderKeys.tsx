"use client";

// The providers' keys (docs/plans/2026-11-10-admin-console.md, D): added write-only (the browser never reads one
// back), tested, made active (the provider's active key is then retired) and retired. Each change needs a reason and a
// fresh step-up; the list shows a key by its last 4 characters. Making a key active is confirmed first, naming the key it
// retires (H1 plan Task 16, UX-19). A key is a row; choosing one opens the kit's side panel with its facts, history, Test
// and Make active, and Retire last as a danger; both confirmations take their reason in the dialog (Task 17, UX-20).

import { useCallback, useRef, useState } from "react";

import { ConfirmAction } from "@/components/admin/Confirm";
import { Panel } from "@/components/kit/Panel";
import { SidePanel } from "@/components/kit/SidePanel";
import { makeActiveConsequence } from "@/lib/admin-consequence";
import { send, type Schema } from "@/lib/api";
import { when } from "@/lib/admin";

type Page = Schema<"KeysPage">;
type Key = Page["keys"][number];

const STATE_CHIP: Record<string, string> = { active: "low", new: "medium", retired: "neutral" };

function AddKey({ page, onDone }: { page: Page; onDone: (p: Page) => void }) {
  const [provider, setProvider] = useState(page.providers[0]?.id ?? "");
  const [label, setLabel] = useState("");
  const [fields, setFields] = useState<Record<string, string>>({});
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const spec = page.providers.find((p) => p.id === provider);

  async function add() {
    setBusy(true);
    setProblem(null);
    const env = await send("post", "/api/v1/admin/keys", {}, { provider, label, fields, reason: reason.trim() });
    setBusy(false);
    if (env.errors?.length || !env.data) { setProblem(env.errors?.[0]?.message ?? "no answer"); return; }
    setFields({});                                           // the secret leaves the page once stored
    setLabel("");
    setReason("");
    onDone(env.data);
  }

  return (
    <Panel title="Add a key">
      <form className="admin-filter" autoComplete="off" onSubmit={(e) => { e.preventDefault(); void add(); }} data-testid="key-add">
        <label>Provider
          <select value={provider} onChange={(e) => { setProvider(e.target.value); setFields({}); }} data-testid="key-provider">
            {page.providers.map((p) => <option key={p.id} value={p.id}>{p.label}</option>)}
          </select>
        </label>
        <label>Name<input value={label} onChange={(e) => setLabel(e.target.value)} placeholder="e.g. Nov 2026 rotation" /></label>
        {spec?.fields.map((f) => (
          <label key={f.name}>{f.label}{f.required ? "" : " (or)"}
            <input type={f.secret ? "password" : "text"} autoComplete={f.secret ? "new-password" : "off"}
                   value={fields[f.name] ?? ""} onChange={(e) => setFields({ ...fields, [f.name]: e.target.value })}
                   data-testid={`key-field-${f.name}`} />
          </label>
        ))}
        <label>Why<input value={reason} onChange={(e) => setReason(e.target.value)} placeholder="kept with the change"
                         data-testid="key-reason" /></label>
        <button type="submit" className="btn primary" disabled={busy || !reason.trim() || !page.master_key} data-testid="key-add-submit">
          Add the key
        </button>
      </form>
      {problem && <div className="banner err mt-10" data-testid="key-problem">{problem}</div>}
      <p className="muted mb-0">A new key is not used until it is made active. Test it first.</p>
    </Panel>
  );
}

/** Puts the focus on the element with this test id once the page has drawn (the row a closed panel was opened from). */
function focusTestId(id: string) {
  requestAnimationFrame(() => document.querySelector<HTMLElement>(`[data-testid="${id}"]`)?.focus());
}

function KeyFields({ k }: { k: Key }) {
  return (
    <>
      {Object.entries(k.plain).map(([f, v]) => <span key={f}>{f} {v} · </span>)}
      {Object.entries(k.last4).map(([f, v]) => <span key={f}>{f} ••••{v} </span>)}
    </>
  );
}

function LastTest({ k }: { k: Key }) {
  return k.tested_at ? <>{k.test_ok ? "answers" : "failed"} · {when(k.tested_at)}<div className="muted">{k.test_message}</div></>
    : <span className="muted">not tested</span>;
}

/** A key's actions in its panel by its state (UX-20's preservation list): Test, and Make active for a new key, as
 *  routine; Retire in the danger section; none for a retired key. */
export function keyActions(state: string): { routine: ("test" | "activate")[]; danger: "retire"[] } {
  if (state === "retired") return { routine: [], danger: [] };
  return { routine: state === "new" ? ["test", "activate"] : ["test"], danger: ["retire"] };
}

/** One key in the side panel (H1 plan Task 17, UX-20): its facts, its history, the routine actions (Test; Make active,
 *  confirmed with the key it retires named, UX-19), then the danger section: Retire, confirmed as a danger. Both
 *  confirmations take their reason inside the dialog. `service`: the provider's name; `current`: the name of its active
 *  key, which making `k` active retires (null: none). The requests and their reasons are those the row's actions sent. */
function KeyDetail({ k, service, current, rotateAfter, onDone }: {
  k: Key; service: string; current: string | null; rotateAfter: number; onDone: (p: Page) => void;
}) {
  const [activateWhy, setActivateWhy] = useState("");
  const [retireWhy, setRetireWhy] = useState("");
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const box = useRef<HTMLDivElement>(null);
  const acts = keyActions(k.state);

  async function act(action: "test" | "activate" | "retire") {
    setBusy(true);
    setProblem(null);
    const params = { key_id: k.id };
    const env = action === "test"
      ? await send("post", "/api/v1/admin/keys/{key_id}:test", params)
      : action === "activate"
        ? await send("post", "/api/v1/admin/keys/{key_id}:activate", params, { reason: activateWhy.trim() })
        : await send("post", "/api/v1/admin/keys/{key_id}:retire", params, { reason: retireWhy.trim() });
    setBusy(false);
    if (env.errors?.length || !env.data) { setProblem(env.errors?.[0]?.message ?? "no answer"); return; }
    if (action === "activate") setActivateWhy("");
    if (action === "retire") setRetireWhy("");
    onDone(env.data);
    // the button pressed may be gone (a retired key has none): the focus stays in the panel, so Tab and Escape still work
    requestAnimationFrame(() => {
      const aside = box.current?.closest("aside");
      if (aside && !aside.contains(document.activeElement)) aside.querySelector<HTMLElement>("h2")?.focus();
    });
  }

  return (
    <div ref={box} data-testid={`key-detail-${k.id}`}>
      <dl className="kv-list">
        <dt>Service</dt><dd>{service}</dd>
        <dt>Name</dt><dd>{k.label}</dd>
        <dt>Fields</dt><dd><KeyFields k={k} /></dd>
        <dt>State</dt>
        <dd>
          <span className={`chip ${STATE_CHIP[k.state] ?? "neutral"}`}>{k.state}</span>
          {k.active_days !== null && <span className="muted"> {k.active_days} days active</span>}
          {k.due && <div className="banner warn mt-6">Due for rotation ({rotateAfter} days): add a new key, test it, make it active.</div>}
        </dd>
      </dl>

      <h3 className="mt-16 mb-8">History</h3>
      <ul className="m-0" data-testid={`key-history-${k.id}`}>
        <li>Added {when(k.added_at)} by {k.added_by}</li>
        {k.activated_at && <li>Made active {when(k.activated_at)}</li>}
        <li>Last test: <LastTest k={k} /></li>
        {k.retired_at && <li>Retired {when(k.retired_at)}</li>}
      </ul>

      {acts.danger.length === 0 ? (
        <p className="muted mt-16 mb-0">A retired key cannot be tested or made active again; it stays listed.</p>
      ) : (
        <>
          <h3 className="mt-16 mb-8">Check and use</h3>
          <div className="admin-filter">
            <button type="button" className="btn" disabled={busy} onClick={() => void act("test")} data-testid={`key-test-${k.id}`}>Test</button>
            {acts.routine.includes("activate") && (
              <ConfirmAction className="btn primary" disabled={busy} onConfirm={() => act("activate")}
                             reason={{ value: activateWhy, onChange: setActivateWhy }}
                             testId={`key-activate-${k.id}`} label="Make active" title={`Make ${k.label} the active key for ${service}?`}
                             confirmLabel="Make it active"
                             consequence={`${makeActiveConsequence(current)}${k.test_ok ? "" : k.tested_at ? " Its last test failed." : " It has not been tested."}`} />
            )}
          </div>
          <section className="danger-zone" aria-labelledby={`key-danger-title-${k.id}`} data-testid={`key-danger-${k.id}`}>
            <div className="card">
              <h3 id={`key-danger-title-${k.id}`} className="mt-0 mb-8">Retire this key</h3>
              <ConfirmAction disabled={busy} onConfirm={() => act("retire")} testId={`key-retire-${k.id}`} label="Retire" tone="danger"
                             reason={{ value: retireWhy, onChange: setRetireWhy }}
                             title={`Retire the key ${k.label}?`} confirmLabel="Retire it"
                             consequence={k.state === "active"
                               ? "It is no longer used: the agents that run on this service have no key for it until another of its keys is made active. A retired key is not offered here again."
                               : "It can no longer be made active. It stays listed as retired."} />
            </div>
          </section>
        </>
      )}
      {problem && <div className="banner err mt-10" data-testid={`key-action-problem-${k.id}`}>{problem}</div>}
    </div>
  );
}

export function ProviderKeys({ initial }: { initial: Page }) {
  const [page, setPage] = useState(initial);
  const [open, setOpen] = useState<string | null>(null);
  const label = (id: string) => page.providers.find((p) => p.id === id)?.label ?? id;
  const openKey = page.keys.find((k) => k.id === open) ?? null;
  const at = openKey ? page.keys.indexOf(openKey) : -1;
  const close = useCallback(() => {
    const id = open;
    setOpen(null);
    if (id) focusTestId(`key-open-${id}`);                   // back to the row it was opened from
  }, [open]);
  return (
    <>
      {!page.master_key && <div className="banner err" data-testid="master-key-missing">{page.master_problem}</div>}
      <Panel title="Keys">
        {page.keys.length === 0 ? <p className="muted">No key stored yet: the agents use the server&apos;s environment.</p> : (
          <div className="table-scroll">
            <table data-testid="admin-keys">
              <thead><tr><th>Key</th><th>State</th><th>Added</th><th>Last test</th></tr></thead>
              <tbody>
                {page.keys.map((k) => (
                  <tr key={k.id} data-testid={`key-row-${k.id}`}>
                    <td>
                      {/* the row opens the key's panel: its facts, history, Test, Make active and Retire */}
                      <button type="button" className="link-btn" aria-expanded={open === k.id} onClick={() => setOpen(k.id)}
                              data-testid={`key-open-${k.id}`}>
                        {label(k.provider)}{k.label !== label(k.provider) ? ` · ${k.label}` : ""}</button>
                      <div className="muted"><KeyFields k={k} /></div>
                    </td>
                    <td>
                      <span className={`chip ${STATE_CHIP[k.state] ?? "neutral"}`} data-testid={`key-state-${k.id}`}>{k.state}</span>
                      {k.active_days !== null && <div className="muted">{k.active_days} days active</div>}
                      {k.due && <div className="banner warn" data-testid={`key-due-${k.id}`}>Due for rotation ({page.rotate_after_days} days)</div>}
                      {k.state === "retired" && <div className="muted">retired {when(k.retired_at)}</div>}
                    </td>
                    <td>{when(k.added_at)}<div className="muted">{k.added_by}</div></td>
                    <td><LastTest k={k} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {page.keys.length > 0 && <p className="muted mb-0">Choose a key to test it, make it active or retire it.</p>}
      </Panel>
      <AddKey page={page} onDone={setPage} />
      {openKey && (
        <SidePanel title={`${label(openKey.provider)} · ${openKey.label}`} label={`Key ${openKey.label}`} testId="key-panel"
                   onClose={close} position={`${at + 1} of ${page.keys.length}`}
                   onPrev={at > 0 ? () => setOpen(page.keys[at - 1].id) : null}
                   onNext={at < page.keys.length - 1 ? () => setOpen(page.keys[at + 1].id) : null}>
          <KeyDetail key={openKey.id} k={openKey} service={label(openKey.provider)} rotateAfter={page.rotate_after_days} onDone={setPage}
                     current={page.keys.find((x) => x.provider === openKey.provider && x.state === "active" && x.id !== openKey.id)?.label ?? null} />
        </SidePanel>
      )}
    </>
  );
}
