"use client";

// What the modeler settles in the Data room (plan 2026-11-21 v2 §5 steps 6, 7, 9; §7): the decisions with their options
// and evidence, the data requests coded A-D with their wording to the client, the simulation plan, the values a person
// still enters or settles before the send (the slot map lists every PK-Sim input: UX-03), and "Send to the model", signed.

import { createContext, useContext, useRef, useState } from "react";

import { Button } from "@/components/kit/Button";
import { Proposal } from "@/components/kit/Proposal";
import { useMayWrite } from "@/components/start/may-write";
import { send } from "@/lib/api";
import {
  AREA, BLOCK, METRIC, REQUEST_STATUS, valueText, when,
  type DataRequest, type Decision, type InputRow, type Publication, type Room,
} from "@/lib/dataroom";
import { useMutation, useResource } from "@/lib/hooks";
import { plain } from "@/lib/plain";
import { ENTERED_REASONS, OTHER_OPTION_REASONS, PICK_REASONS, SEND_REASONS, WITHDRAW_REASONS } from "@/lib/reasons";

import { PUBLICATION, ROOM, useRoomActs } from "./acts";
import { Card, Nothing, Row, Sources, StatusTag, Table, namedIn, usePaper, usePeople } from "./kit";

// --- reasons, picked with a click -------------------------------------------------------------------------------------

/** A reason the record needs, picked with one click from a short list (the owner's rule 2: nothing to type; plan
 *  2026-11-27-one-way-in step 2). `onPick` acts at once, or `picked` holds it for a later button. */
function Reasons({ label, reasons, picked, onPick, busy, testId }: {
  label: string; reasons: readonly string[]; picked?: string; onPick: (reason: string) => void; busy?: boolean; testId: string;
}) {
  return (
    <div className="dr-reasons" role="group" aria-label={label} data-testid={testId}>
      <span className="dr-reasons-label">{label}</span>
      <div className="dr-seg">
        {reasons.map((r, i) => (
          <button key={r} type="button" aria-pressed={picked === r} className={picked === r ? "on" : ""} disabled={busy}
                  onClick={() => onPick(r)} data-testid={`${testId}-${i}`}>{r}</button>
        ))}
      </div>
    </div>
  );
}

// --- decisions ---------------------------------------------------------------------------------------------------------

/** Who proposes a room decision's suggestion: the room's code, by its rules, from the delivery as read
 *  (`modeler_project.dataroom.assemble`: "code ... proposes the decisions"). No agent proposes one and the API names
 *  none per decision, so no agent's name is given here: naming one would misstate who proposed it (UX-24). */
const PROPOSED_BY = "the Data room's rules";

function DecisionCard({ d }: { d: Decision }) {
  const acts = useRoomActs();
  const paper = usePaper();
  const write = useMayWrite();     // read only (T92 role-true): the choices drawn, held disabled
  const [choice, setChoice] = useState(d.chosen ?? d.suggested);
  const [problem, setProblem] = useState<string | null>(null);
  // no suggestion (T28: an arm or batch nothing ties): the options are open, and the choice needs no reason
  const none = !d.suggested;
  const [open, setOpen] = useState(none);
  const option = (id: string) => d.options.find((o) => o.id === id);
  const label = (id: string) => option(id)?.label ?? id;
  const name = `decision-${d.id}`;
  const choose = async (id: string, why: string) => {
    const got = await acts!.decide(d.id, id, why);
    setProblem(got.problem);
    if (!got.problem) setOpen(false);
  };
  const suggested = option(d.suggested);
  const others = d.options.length - 1;
  return (
    <Card title={d.title} testId={`decision-${d.id}`}
          aside={d.chosen ? <span className="dr-tag ok" data-testid="decision-chosen">Chosen</span> : <span className="dr-tag warn">Waiting</span>}>
      <p className="dr-lede">{d.question}</p>
      {paper ? (
        <dl className="dr-facts">
          <div className="wide"><dt>Suggested</dt><dd>{none ? "No suggestion" : label(d.suggested)}{d.why && ` · ${d.why}`}</dd></div>
          <div className="wide"><dt>Chosen</dt><dd>{d.chosen ? `${label(d.chosen)} · by ${d.by} · ${when(d.at)}${d.reason ? ` · ${d.reason}` : ""}` : "not yet"}</dd></div>
          <div className="wide"><dt>Other options</dt><dd>{d.options.filter((o) => o.id !== d.suggested).map((o) => o.label).join(" · ") || "none"}</dd></div>
          {d.evidence.length > 0 && <div className="wide"><dt>Evidence</dt><dd><Sources chips={d.evidence} /></dd></div>}
        </dl>
      ) : (
        <>
          {d.chosen ? (
            <div className="dr-made" data-testid="decision-made">
              <span className="dr-suggest-label">Chosen</span><strong>{label(d.chosen)}</strong>
              <span className="muted">by {d.by}, {when(d.at)}{d.reason ? ` · ${d.reason}` : ""}</span>
            </div>
          ) : none ? (
            // nothing proposed (T28: an arm or batch nothing ties): no proposal, the options below are open
            <div className="dr-suggest" data-testid="decision-suggestion">
              <span className="dr-suggest-label">Suggested</span>
              <span className="dr-suggest-choice">No suggestion</span>
              {d.why && <span className="dr-suggest-why">{d.why}</span>}
              {d.evidence.length > 0 && <span className="dr-sources">Evidence: <Sources chips={d.evidence} max={3} /></span>}
            </div>
          ) : (
            // the suggestion as every proposal is shown (UX-24, C21): who proposes it, the option, why, its sources
            <Proposal testId="decision-suggestion" by={PROPOSED_BY}
                      value={<>{suggested?.label ?? d.suggested}
                        {suggested?.detail && <div className="dr-option-detail fw-400">{suggested.detail}</div>}</>}
                      why={d.why}
                      sources={d.evidence.length > 0 ? <Sources chips={d.evidence} max={3} /> : undefined}
                      actions={
                        <button type="button" className="btn primary" disabled={!write || acts?.busy} onClick={() => void choose(d.suggested, "")}
                                data-testid="decision-accept">Choose the suggestion</button>} />
          )}
          {(others > 0 || d.chosen) && (
            <details className="dr-fold" open={open} onToggle={(e) => setOpen((e.currentTarget as HTMLDetailsElement).open)}>
              <summary data-testid="decision-others">{d.chosen ? "Change the choice" : none ? "Choose one" : `${others === 1 ? "The other option" : `The other ${others} options`}`}</summary>
              <fieldset disabled={!write} style={{ display: "contents" }}>
              <div className="dr-form">
                <fieldset className="dr-options">
                  <legend className="sr-only">{d.question}</legend>
                  {d.options.map((o) => (
                    <label key={o.id} className={`dr-option${choice === o.id ? " on" : ""}`} data-testid={`option-${o.id}`}>
                      <input type="radio" name={name} value={o.id} checked={choice === o.id} onChange={() => setChoice(o.id)} />
                      <span className="dr-option-text">
                        <span>{o.label}{o.id === d.suggested && <span className="dr-tag info small">Suggested</span>}
                          {o.id === d.chosen && <span className="dr-tag ok small">Chosen</span>}</span>
                        {o.detail && <span className="dr-option-detail">{o.detail}</span>}
                      </span>
                    </label>
                  ))}
                </fieldset>
                {none ? (
                  <div className="dr-form-row">
                    <button type="button" className="btn primary" disabled={acts?.busy || !choice || choice === d.chosen}
                            onClick={() => void choose(choice, "")} data-testid="decision-choose">Choose it</button>
                  </div>
                ) : choice === d.suggested ? (
                  <div className="dr-form-row">
                    <button type="button" className="btn primary" disabled={acts?.busy || choice === d.chosen}
                            onClick={() => void choose(choice, "")} data-testid="decision-choose">Choose the suggestion</button>
                  </div>
                ) : choice !== d.chosen && (
                  // another option than the suggestion is chosen by picking why (the record keeps it as the reason)
                  <Reasons label="Choose it because" reasons={OTHER_OPTION_REASONS} busy={acts?.busy}
                           onPick={(r) => void choose(choice, r)} testId="decision-reason" />
                )}
              </div>
              </fieldset>
            </details>
          )}
          {problem && <div className="banner err" role="alert">{problem}</div>}
        </>
      )}
    </Card>
  );
}

/** The decisions, the waiting ones first; `ids`: only these (each section of the page in its groups holds its own). */
export function Decisions({ room, ids }: { room: Room; ids?: readonly string[] }) {
  const mine = ids ? room.decisions.filter((d) => ids.includes(d.id)) : room.decisions;
  if (!mine.length) return ids ? null : <Nothing>No decision is waiting: they come with the clinical and in vitro data.</Nothing>;
  const ordered = [...mine.filter((d) => !d.chosen), ...mine.filter((d) => d.chosen)];
  return <>{ordered.map((d) => <DecisionCard key={d.id} d={d} />)}</>;
}

// --- entering a value ------------------------------------------------------------------------------------------------

function EnterValue({ input, label, unit, onDone }: { input: string; label: string; unit: string; onDone: () => void }) {
  const acts = useRoomActs();
  const [value, setValue] = useState("");
  const [u, setU] = useState(unit);
  const [reason, setReason] = useState("");
  const [problem, setProblem] = useState<string | null>(null);
  return (
    <form className="dr-form dr-enter" data-testid={`enter-${input}`} onSubmit={async (e) => {
      e.preventDefault();
      const n = Number(value);
      const got = await acts!.enter(input, label, value.trim() !== "" && Number.isFinite(n) ? n : value.trim(), u.trim(), reason);
      setProblem(got.problem);
      if (!got.problem) onDone();
    }}>
      <div className="dr-form-row">
        <label className="dr-field"><span>Value</span><input value={value} onChange={(e) => setValue(e.target.value)} required data-testid="enter-value" /></label>
        <label className="dr-field"><span>Unit</span><input value={u} onChange={(e) => setU(e.target.value)} /></label>
      </div>
      <Reasons label="Where it comes from" reasons={ENTERED_REASONS} picked={reason} onPick={setReason} testId="enter-reason" />
      {problem && <div className="banner err" role="alert">{problem}</div>}
      <div className="dr-actions">
        <Button type="submit" className="btn primary" disabled={acts?.busy || !reason} why={!acts?.busy && !reason && "Pick where it comes from first"} hint>
          Enter</Button>
        <button type="button" className="btn ghost" onClick={onDone}>Cancel</button>
      </div>
    </form>
  );
}

/** A conflict settled on the page (T27): the values the sources state, side by side; the one a person picks is entered
 *  for the row with their reason and the side it was picked over, so it is their decision, not the room's. */
function PickOne({ r, onDone }: { r: InputRow; onDone: () => void }) {
  const acts = useRoomActs();
  const [picked, setPicked] = useState<number | null>(null);
  const [reason, setReason] = useState("");
  const [problem, setProblem] = useState<string | null>(null);
  const said = (c: InputRow["choices"][number]) =>
    `${valueText(c.value, c.unit)} (${c.sources.map((s) => s.file).join(", ") || "no source"})`;
  return (
    <form className="dr-form dr-enter" data-testid={`pick-${r.name}`} onSubmit={async (e) => {
      e.preventDefault();
      if (picked === null) return;
      const c = r.choices[picked];
      const over = r.choices.filter((_, i) => i !== picked).map(said).join("; ");
      const got = await acts!.enter(r.name, r.label, c.value, c.unit, `${reason}: picked ${said(c)} over ${over}`);
      setProblem(got.problem);
      if (!got.problem) onDone();
    }}>
      <div className="dr-pick" role="radiogroup" aria-label={`${r.label}: the values the sources state`}>
        {r.choices.map((c, i) => (
          <label key={i} className={`dr-pick-side${picked === i ? " picked" : ""}`} data-testid={`pick-side-${i}`}>
            <input type="radio" name={`pick-${r.name}`} checked={picked === i} onChange={() => setPicked(i)} />
            <strong className="dr-value">{valueText(c.value, c.unit)}</strong>
            <Sources chips={c.sources} max={3} />
          </label>
        ))}
      </div>
      <Reasons label="Why this one" reasons={PICK_REASONS} picked={reason} onPick={setReason} testId="pick-reason" />
      {problem && <div className="banner err" role="alert">{problem}</div>}
      <div className="dr-actions">
        <Button type="submit" className="btn primary" disabled={acts?.busy || picked === null || !reason} hint
                why={!acts?.busy && (picked === null ? "Pick a value first" : !reason && "Pick why this one first")}
                data-testid="pick-use">Use this value</Button>
        <button type="button" className="btn ghost" onClick={onDone}>Cancel</button>
      </div>
    </form>
  );
}

// --- data requests -----------------------------------------------------------------------------------------------------

function RequestItem({ r }: { r: DataRequest }) {
  const acts = useRoomActs();
  const paper = usePaper();
  const write = useMayWrite();     // read only (T92): its controls drawn, held disabled
  const [entering, setEntering] = useState(false);
  const [rewording, setRewording] = useState<string | null>(null);   // T18c (I10a): the wording to the client, edited here
  const [problem, setProblem] = useState<string | null>(null);
  if (paper) {
    return (
      <li className="dr-request" data-testid={`request-${r.id}`}>
        <span className="dr-code">{r.id}</span>
        <div><strong>{r.title}</strong> <span className="muted">· {REQUEST_STATUS[r.status]}</span>
          <p className="dr-request-wording">{r.wording || r.why}</p></div>
      </li>
    );
  }
  return (
    <li className={`dr-request ${r.status}`} data-testid={`request-${r.id}`}>
      <span className="dr-code">{r.id}</span>
      <div className="dr-request-body">
        <div className="spread"><strong>{r.title}</strong>
          <div className="dr-seg" role="group" aria-label={`Status of ${r.id}`}>
            {(["open", "not_needed", "answered"] as const).map((s) => (
              <button key={s} type="button" aria-pressed={r.status === s} className={r.status === s ? "on" : ""} disabled={!write || acts?.busy}
                      data-testid={`request-${r.id}-${s}`}
                      onClick={async () => setProblem((await acts!.request(r.id, { status: s })).problem)}>{REQUEST_STATUS[s]}</button>
            ))}
          </div>
        </div>
        <p className="muted dr-request-why">{r.why}</p>
        {/* the wording to the client, as drafted; a person may reword it (T18c, I10a: the API's `wording`, as Inputs' request) */}
        {rewording === null ? (
          <>
            <p className="dr-request-wording" data-testid={`request-${r.id}-wording`}>{r.wording || r.why}</p>
            <div className="dr-actions">
              <button type="button" className="btn small" data-testid={`request-${r.id}-reword`} disabled={!write}
                      onClick={() => setRewording(r.wording || r.why)}>Edit the wording</button>
            </div>
          </>
        ) : (
          <form className="dr-form-row" onSubmit={async (e) => {
            e.preventDefault();
            const got = await acts!.request(r.id, { wording: rewording });
            setProblem(got.problem);
            if (!got.problem) setRewording(null);
          }}>
            <textarea rows={3} value={rewording} aria-label={`Wording of ${r.id} to the client`} data-testid={`request-${r.id}-wording-input`}
                      onChange={(e) => setRewording(e.target.value)} />
            <button type="submit" className="btn primary small" disabled={acts?.busy || !rewording.trim()}
                    data-testid={`request-${r.id}-wording-save`}>Save the wording</button>
            <button type="button" className="btn ghost small" onClick={() => setRewording(null)}>Cancel</button>
          </form>
        )}
        {r.input && !entering && (
          <div className="dr-actions">
            <button type="button" className="btn small" disabled={!write} onClick={() => setEntering(true)}>Enter the value yourself</button>
          </div>
        )}
        {entering && r.input && <EnterValue input={r.input} label={r.title} unit="" onDone={() => setEntering(false)} />}
        {problem && <div className="banner err" role="alert">{problem}</div>}
      </div>
    </li>
  );
}

function requestsText(room: Room): string {
  const lines: string[] = [];
  for (const area of ["A", "B", "C", "D"] as const) {
    const list = room.requests.filter((r) => r.area === area && r.status === "open");
    if (!list.length) continue;
    lines.push(`${area}. ${AREA[area]}`);
    for (const r of list) lines.push(`${r.id}  ${r.title}\n    ${r.wording || r.why}`);
    lines.push("");
  }
  return lines.join("\n").trim();
}

export function Requests({ room }: { room: Room }) {
  const paper = usePaper();
  const [copied, setCopied] = useState(false);
  const list = room.requests;
  if (!list.length) return <Nothing>No data request: nothing is missing or contradictory.</Nothing>;
  const groups = (["A", "B", "C", "D"] as const).filter((a) => list.some((r) => r.area === a));
  return (
    <>
      {!paper && (
        <div className="dr-actions dr-export">
          <button type="button" className="btn" data-testid="requests-copy" onClick={async () => {
            try { await navigator.clipboard.writeText(requestsText(room)); setCopied(true); } catch { setCopied(false); }
          }}>{copied ? "Copied" : "Copy as text"}</button>
          <button type="button" className="btn" data-testid="requests-print" onClick={() => {
            document.documentElement.dataset.print = "requests";
            window.addEventListener("afterprint", () => { delete document.documentElement.dataset.print; }, { once: true });
            window.print();
          }}>Print or save as PDF</button>
        </div>
      )}
      {groups.map((a) => (
        <Card key={a} title={`${a} · ${AREA[a]}`} testId={`requests-${a}`}>
          <ul className="dr-requests">{list.filter((r) => r.area === a).map((r) => <RequestItem key={r.id} r={r} />)}</ul>
        </Card>
      ))}
      {!paper && (
        // what "Print" sends to paper: the open requests alone, worded for the client
        <div className="dr-print-requests" aria-hidden>
          <h1>Data requests</h1>
          <pre>{requestsText(room)}</pre>
        </div>
      )}
    </>
  );
}

// --- simulation plan ---------------------------------------------------------------------------------------------------

const ROLE: Record<string, string> = { development: "Development", calibration: "Calibration", verification: "Verification", prediction: "Prediction" };

export function Plan({ room }: { room: Room }) {
  if (!room.plan.length) return <Nothing>No simulation is planned yet: the plan follows the studies and products read.</Nothing>;
  return (
    <Card title="What each simulation is compared with" testId="plan">
      <Table head={["Formulation and condition", "Observed data", "Role"]} label="The simulation plan">
        {room.plan.map((r, i) => (
          <Row key={i} cells={[
            <span key="f"><strong>{r.formulation}</strong><span className="dr-file-kind">{r.condition}</span></span>,
            <span key="o">{r.observed}</span>,
            <span key="r" className={`dr-tag role-${r.role}`}>{ROLE[r.role] ?? r.role}</span>,
          ]} details={r.why ? <p className="dr-note">{r.why}</p> : undefined} />
        ))}
      </Table>
      <p className="dr-note">The plan is signed with the Modeling Analysis Plan before any calibration starts.</p>
    </Card>
  );
}

// --- PK-Sim inputs -----------------------------------------------------------------------------------------------------

// the inputs a person may enter: those a data request names (the room takes an entered value for them), and the
// reference solubility and its pH, which no request asks for once the files give a solubility: their rows say the ways
// to give them (T26)
const EnterableContext = createContext<ReadonlySet<string>>(new Set());
const ALWAYS_ENTERABLE = new Set(["phys.solubility.ref", "phys.solubility.ref_ph"]);

type Ways = { enter: boolean; pick: boolean; withdraw: boolean };

/** What a person may do on a room input row: enter it (a missing input a request names, a conflict, or a number read
 *  with no unit: T54, the send blocks a value its parameter needs a unit for until it has one), pick one of the values
 *  the sources state (a conflict, T27), or withdraw a value they entered (not a decision's choice, which Decisions
 *  changes). */
function waysOf(r: InputRow, enterable: ReadonlySet<string>): Ways {
  const unitless = r.block === "compound" && typeof r.value === "number" && !r.unit && r.status !== "entered";
  const requested = enterable.has(r.name) || ALWAYS_ENTERABLE.has(r.name);
  return {
    enter: (requested && r.status === "missing") || r.status === "conflict" || unitless,
    pick: r.status === "conflict" && r.choices.length > 1,
    withdraw: r.status === "entered" && !r.decision,
  };
}

/** Why a row waits for a person, in words (the page's list; on paper the row's status tag says it). */
function waitsFor(r: InputRow): string {
  if (r.status === "conflict") return "The sources disagree";
  if (r.status === "missing") return "Not in the files";
  if (r.status === "entered") return "Entered by a person";
  return "Read with no unit";
}

function InputLine({ r }: { r: InputRow }) {
  const acts = useRoomActs();
  const paper = usePaper();
  const [entering, setEntering] = useState(false);
  const [withdrawing, setWithdrawing] = useState(false);
  const [picking, setPicking] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const write = useMayWrite();
  // Enter / Pick one / Withdraw drawn disabled where the person may not change the project (T92 role-true)
  const live = !paper && acts !== null;
  const ways = waysOf(r, useContext(EnterableContext));
  return (
    <>
      <Row testId={`input-${r.name}`} highlight={r.status === "missing"} cells={[
        <span key="n" className="dr-file"><code className="dr-pk">{r.block === "target" ? METRIC[r.name] ?? r.name : pkName(r.name)}</code>
          <span className="dr-file-kind">{r.block === "target" ? targetLabel(r) : r.label}</span></span>,
        <span key="v" className="dr-value">{valueText(r.value, r.unit)}</span>,
        live ? <span key="s" className="muted dr-small">{waitsFor(r)}</span> : <StatusTag key="s" status={r.status} />,
        <span key="o" className="dr-sources">
          <Sources chips={r.sources} />
          {live && ways.enter && !entering && !picking && (
            <button type="button" className="btn small" disabled={!write} onClick={() => setEntering(true)} data-testid={`enter-open-${r.name}`}>Enter</button>)}
          {live && ways.withdraw && !withdrawing && (
            <button type="button" className="btn small ghost" disabled={!write} onClick={() => { setProblem(null); setWithdrawing(true); }}
                    data-testid={`withdraw-open-${r.name}`}>Withdraw</button>)}
          {live && ways.pick && !picking && !entering && (
            <button type="button" className="btn small" disabled={!write} onClick={() => setPicking(true)} data-testid={`pick-open-${r.name}`}
                    aria-label={`Pick one: ${r.label}`}>Pick one</button>)}
        </span>,
      ]} details={(r.note || r.decision) ? (
        <dl className="dr-facts">
          {r.note && <div className="wide"><dt>Note</dt><dd>{r.note}</dd></div>}
          {r.decision && <div className="wide"><dt>Follows</dt><dd>a decision in Decisions</dd></div>}
        </dl>
      ) : undefined} />
      {entering && (
        <tr className="dr-detail"><td colSpan={4}><EnterValue input={r.name} label={r.label} unit={r.unit || r.choices.find((c) => c.unit)?.unit || ""} onDone={() => setEntering(false)} /></td></tr>
      )}
      {picking && (
        <tr className="dr-detail"><td colSpan={4}><PickOne r={r} onDone={() => setPicking(false)} /></td></tr>
      )}
      {withdrawing && (
        <tr className="dr-detail"><td colSpan={4}>
          <div className="dr-form" data-testid={`withdraw-${r.name}`}>
            <Reasons label="Withdraw it because" reasons={WITHDRAW_REASONS} busy={acts?.busy} testId="withdraw-reason"
                     onPick={async (why) => {
                       const got = await acts!.withdraw(r.name, why);
                       setProblem(got.problem);
                       if (!got.problem) setWithdrawing(false);
                     }} />
            {problem && <div className="banner err" role="alert">{problem}</div>}
            <div className="dr-actions"><button type="button" className="btn ghost" onClick={() => { setProblem(null); setWithdrawing(false); }}>Cancel</button></div>
          </div>
        </td></tr>
      )}
    </>
  );
}

/** One press of "Send to the model" (T70): its id goes with the request and with every resend of that request (the
 *  step-up's retry, a browser's resend of a request whose answer was lost), so the API makes one send of it, signed once
 *  (T66 R-22: one press made three signed sends). Random, from the browser's own generator. */
function pressId(): string {
  return `press-${Array.from(crypto.getRandomValues(new Uint8Array(16)), (b) => b.toString(16).padStart(2, "0")).join("")}`;
}

/** Why no observed dataset would be sent (UX chat N-05), from what the room shows: no study read, no profile read, the
 *  studies with profiles withheld until the MAP is signed (D-15), or what still keeps the send. "" when some are sent. */
function noDatasetsWhy(room: Room, p: Publication): string {
  if (p.datasets.length > 0) return "";
  const hidden = room.withheld.length;
  const profiles = room.studies.filter((s) => (s.profiles ?? []).length > 0).length;
  const blinded = hidden ? `${hidden} ${hidden === 1 ? "study is" : "studies are"} withheld until the MAP is signed (D-15)` : "";
  if (!room.studies.length) return blinded ? `${blinded}, and no other study was read.` : "no study was read from the files yet.";
  if (!profiles) return `no study's concentration–time profiles were read${blinded ? `, and ${blinded}` : ""}.`;
  return p.blocked.length ? "the studies' profiles go once nothing below keeps the send." : "see what is sent otherwise below.";
}

function Publish({ projectId, room, go }: { projectId: string; room: Room; go: (section: string) => void }) {
  const paper = usePaper();
  const write = useMayWrite();
  const people = usePeople(projectId);
  const plan = useResource(PUBLICATION, { project_id: projectId });
  const { run, busy } = useMutation();
  const [reason, setReason] = useState("");
  const [result, setResult] = useState<{ text: string; ok: boolean } | null>(null);
  // a press in flight, set at once: a second submit before the button is drawn disabled is not a second send (T70)
  const sending = useRef(false);
  // the press's id, kept until a send succeeds: a press again after one that got no answer (its request may have been
  // sent and signed, the answer lost) is the same send. Nothing is stored under an id the API refused, so keeping it
  // after a refusal changes nothing
  const intent = useRef<string | null>(null);
  if (paper) return null;
  const p: Publication | null = plan.data;
  const last = p?.last ?? null;
  return (
    <Card title="Send to PK-Sim" testId="publish">
      {plan.problem && <div className="banner err">{plan.problem}</div>}
      {p && (
        <>
          {/* 12-04 F-26: what was sent, by whom and when; sending again is a new press, with its reason picked again */}
          {last && (
            <p className="dr-lede" data-testid="publish-sent">
              <strong>Sent by {people(last.by)} at {when(last.at)}</strong> (signed): {last.evidence}{" "}
              {last.evidence === 1 ? "input" : "inputs"} and {last.datasets} observed {last.datasets === 1 ? "dataset" : "datasets"}{" "}
              written.{" "}
              {/* T92: what was sent is the room's record, "Sent to PK-Sim" (Inputs' after-send parts, as they are) */}
              <a href="?section=sent" onClick={(e) => { e.preventDefault(); go("sent"); }} data-testid="publish-record">
                Open what was sent</a>
            </p>
          )}
          <p className="dr-lede" data-testid="publish-counts">
            {p.evidence.length} {p.evidence.length === 1 ? "input" : "inputs"} and {p.datasets.length} observed{" "}
            {p.datasets.length === 1 ? "dataset" : "datasets"} will be sent{last ? " if you send again" : ""}, each with its source.
            The MAP then starts from them.
          </p>
          {p.datasets.length === 0 && (
            <p className="dr-note" data-testid="publish-no-datasets">No observed dataset: {noDatasetsWhy(room, p)}</p>
          )}
          {p.blocked.length > 0 ? (
            <div className="dr-blocked" data-testid="publish-blocked">
              <h4>What still keeps it from being sent</h4>
              <ul>{p.blocked.map((b) => <li key={b}>{namedIn(plain(b), people)}</li>)}</ul>
            </div>
          ) : <p className="dr-note">Nothing blocks it. Sending asks you to confirm your identity: it is signed.</p>}
          {p.notes.length > 0 && (
            <div className="dr-note" data-testid="publish-notes">
              <h4>Sent otherwise than the files might suggest</h4>
              <ul>{p.notes.map((n) => <li key={n}>{namedIn(plain(n), people)}</li>)}</ul>
            </div>
          )}
          <Reasons label="Why now" reasons={SEND_REASONS} picked={reason} onPick={setReason} busy={busy || !write} testId="publish-reason" />
          <form className="dr-form-row" onSubmit={async (e) => {
            e.preventDefault();
            if (sending.current) return;
            sending.current = true;
            // one id for this press, the same in every resend of its request and in a press again after a failure
            intent.current ??= pressId();
            const press = { reason, intent: intent.current };
            try {
              const got = await run(() => send("post", "/api/v1/projects/{project_id}/dataroom/publish", { project_id: projectId }, press),
                                    { reads: [PUBLICATION, ROOM] });
              if (!got.problem) {
                setReason("");
                intent.current = null;            // the next press is a new send
              }
              // a press that reached the API more than once is answered with its one send (`repeated`): said so
              setResult(got.problem ? { text: got.problem, ok: false } : {
                ok: true,
                text: `Sent as ${got.data?.publication}: ${got.data?.evidence} inputs and ${got.data?.datasets} datasets (${got.data?.skipped} already there, ${got.data?.superseded} earlier ones replaced). Signed ${got.data?.manifestation}.${got.data?.repeated ? " The request reached the server more than once: it was sent and signed once." : ""}`,
              });
            } finally {
              sending.current = false;
            }
          }}>
            <Button type="submit" className="btn primary" disabled={!write || busy || p.blocked.length > 0 || !reason} data-testid="publish-send" hint
                    why={!busy && (!write ? "Only the project's owner sends it" : p.blocked.length > 0
                      ? "Settle what still keeps it from being sent first" : !reason && "Pick why now first")}>
              {last ? "Send again" : "Send to PK-Sim"}</Button>
          </form>
          {result && <div className={`banner ${result.ok ? "ok" : "err"}`} role={result.ok ? "status" : "alert"}>{result.text}</div>}
        </>
      )}
    </Card>
  );
}

/** The PK-Sim input a row fills: an arm's infusion time is keyed per arm in the room ("infusion_time:<study>:<arm>"),
 *  PK-Sim's own name for it is "Infusion time". */
function pkName(name: string): string {
  return name.startsWith("infusion_time:") ? "Infusion time" : name;
}

/** An evaluation target's label in words: "Cmax (geometric mean, modeling set, N = 6)". */
function targetLabel(r: InputRow): string {
  const rest = r.label.startsWith(r.name) ? r.label.slice(r.name.length) : ` ${r.label}`;
  return `${METRIC[r.name] ?? r.name}${rest.replace(/\bauc set\b/, "AUC set")}`;
}

/** One building block of the room's inputs, every row as read: the printed evidence report's record (DR-125). */
function InputBlock({ block, rows }: { block: InputRow["block"]; rows: InputRow[] }) {
  const missing = rows.filter((r) => r.status === "missing").length;
  const owners = [...new Set(rows.map((r) => r.owner))];
  return (
    <Card title={BLOCK[block]} testId={`inputs-${block}`} aside={<span className="muted dr-small">{rows.length - missing} of {rows.length} filled</span>}>
      <Table head={["PK-Sim name", "Value", "Status", "Source"]} label={`PK-Sim inputs: ${BLOCK[block]}`}>
        {owners.map((o) => (
          <OwnerRows key={o || "-"} owner={o} rows={rows.filter((r) => r.owner === o)} many={owners.length > 1 || Boolean(o)} />
        ))}
      </Table>
    </Card>
  );
}

function OwnerRows({ owner, rows, many }: { owner: string; rows: InputRow[]; many: boolean }) {
  return (
    <>
      {many && owner && <tr className="dr-group"><th colSpan={4} scope="rowgroup">{owner}</th></tr>}
      {rows.map((r, i) => <InputLine key={`${r.name}-${i}`} r={r} />)}
    </>
  );
}

/** The room's PK-Sim inputs and the send (UX-03, DR-88; the owner's answer to Q4, 2026-12-10). On the page the slot map
 *  ("Model inputs by building block") is the one list of PK-Sim's inputs and their readiness (T51): only what a person
 *  still does on the values the room read stays here, beside the send: pick one of the values the sources state (T27),
 *  enter a value with its unit (T54), or withdraw one entered. The send's conflicts open here (Needs you). On paper, the
 *  evidence report keeps every row as read (DR-125, the owner's to decide). */
export function Inputs({ room, projectId, go }: { room: Room; projectId: string; go: (section: string) => void }) {
  const paper = usePaper();
  const enterable = new Set(room.requests.map((q) => q.input).filter(Boolean));
  if (paper) {
    if (!room.inputs.length) return <Nothing>No PK-Sim input yet.</Nothing>;
    const blocks = (Object.keys(BLOCK) as InputRow["block"][]).filter((b) => room.inputs.some((r) => r.block === b));
    return <>{blocks.map((b) => <InputBlock key={b} block={b} rows={room.inputs.filter((r) => r.block === b)} />)}</>;
  }
  const waiting = room.inputs.filter((r) => Object.values(waysOf(r, enterable)).some(Boolean));
  return (
    <EnterableContext.Provider value={enterable}>
      <Card title="Values to enter or settle before the send" testId="inputs-to-settle"
            aside={<button type="button" className="dr-link" onClick={() => go("slots")} data-testid="inputs-to-slots">
              Every input: Model inputs by building block</button>}>
        <p className="muted dr-small m-0">Each PK-Sim input&apos;s state and source is in Model inputs by building block. Here: a value the
          sources disagree on, one to enter with its unit, and one a person entered.</p>
        {waiting.length === 0 ? <Nothing>No value the room read waits for you.</Nothing> : (
          <Table head={["PK-Sim name", "Value", "Why", "Source"]} label="Values to enter or settle before the send">
            {waiting.map((r, i) => <InputLine key={`${r.name}-${i}`} r={r} />)}
          </Table>
        )}
      </Card>
      <Publish projectId={projectId} room={room} go={go} />
    </EnterableContext.Provider>
  );
}
