"use client";

// The Data room's Overview and Files (plan 2026-11-21 v2 §5 steps 3-5): four headline numbers, what needs you first and
// the way to the send (the question card is drawn once, in its section; the rail lists the sections: UX-03); every file
// with its type, pages, purpose and reason, scans read by OCR, turned pages and duplicates grouped.

import { useSearchParams } from "next/navigation";
import { useState } from "react";

import { narrow } from "@/lib/api";
import type { BriefView } from "@/lib/brief";
import { useResource } from "@/lib/hooks";
import { plain } from "@/lib/plain";

import { PURPOSE, baseName, fullCard, roleColour, sectionTitle, shownLayout, type FileView, type NeedItem, type Problem, type QuestionCard as Card_, type Room, type Run } from "@/lib/dataroom";

import { useMayWrite } from "@/components/start/may-write";

import { useRoomActs } from "./acts";
import { Card, Nothing, Row, Sources, Table, usePaper } from "./kit";
import type { RoomStage } from "./layout";
import { SLOTS, isGap } from "./SlotMap";

const ROLES: Card_["products"][number]["role"][] = ["reference", "test", "original", "reformulated", "other"];

function QuestionForm({ card, onDone }: { card: Card_ | null; onDone: () => void }) {
  const acts = useRoomActs();
  const [draft, setDraft] = useState<Card_>(card ?? { question: "", regulator: "", approach: "", context_of_use: "", products: [],
                                                       checklist: [], quotes: [] });
  const [problem, setProblem] = useState<string | null>(null);
  const set = (k: "question" | "regulator" | "approach" | "context_of_use", v: string) => setDraft({ ...draft, [k]: v });
  const save = async (confirmed: boolean) => {
    const got = await acts!.question(draft, confirmed, confirmed ? "confirmed as edited" : "");
    if (got.problem) setProblem(got.problem); else onDone();
  };
  return (
    <form className="dr-form" onSubmit={(e) => { e.preventDefault(); void save(true); }} data-testid="question-form">
      <label className="dr-field"><span>What must the modelling answer?</span>
        <textarea rows={2} value={draft.question} onChange={(e) => set("question", e.target.value)} required data-testid="question-text" />
      </label>
      <div className="dr-form-row">
        <label className="dr-field"><span>For whom</span><input value={draft.regulator} onChange={(e) => set("regulator", e.target.value)} /></label>
        <label className="dr-field"><span>Approach</span><input value={draft.approach} onChange={(e) => set("approach", e.target.value)} /></label>
      </div>
      <label className="dr-field"><span>Context of use</span>
        <input value={draft.context_of_use} onChange={(e) => set("context_of_use", e.target.value)} /></label>
      <fieldset className="dr-field">
        <legend>Products compared</legend>
        {draft.products.map((p, i) => (
          <div key={i} className="dr-form-row">
            <input aria-label="Product" value={p.name} onChange={(e) => setDraft({ ...draft, products: draft.products.map((q, j) => j === i ? { ...q, name: e.target.value } : q) })} />
            <select aria-label="Role" value={p.role} onChange={(e) => setDraft({ ...draft, products: draft.products.map((q, j) => j === i ? { ...q, role: e.target.value as typeof p.role } : q) })}>
              {ROLES.map((r) => <option key={r} value={r}>{r}</option>)}
            </select>
            <button type="button" className="btn small" onClick={() => setDraft({ ...draft, products: draft.products.filter((_q, j) => j !== i) })}>Remove</button>
          </div>
        ))}
        <button type="button" className="btn small" onClick={() => setDraft({ ...draft, products: [...draft.products, { name: "", role: "test", note: "" }] })}>Add a product</button>
      </fieldset>
      {problem && <div className="banner err" role="alert">{problem}</div>}
      <div className="dr-actions">
        <button type="submit" className="btn primary" disabled={acts?.busy || !draft.question.trim()}>Save and confirm</button>
        <button type="button" className="btn" disabled={acts?.busy || !draft.question.trim()} onClick={() => void save(false)}>Save as draft</button>
        {card && <button type="button" className="btn ghost" onClick={onDone}>Cancel</button>}
      </div>
    </form>
  );
}

/** No card yet (the question agent has not run): one question card (the owner's D3; plan 2026-11-27-one-way-in step 4),
 *  so the form starts from the brief's question and context of use as drafted from the proposal (A1) or set there, and
 *  confirming it here confirms them in the brief too. */
function QuestionFromBrief({ projectId }: { projectId: string }) {
  const write = useMayWrite();
  const brief = useResource("/api/v1/projects/{project_id}/brief", { project_id: projectId }, {
    select: (d) => {
      const fields = narrow<BriefView>(d).brief.fields;
      return { question: String(fields["qoi.text"]?.value ?? ""), context: String(fields["qoi.context_of_use"]?.value ?? "") };
    },
  });
  if (!brief.data && !brief.problem) {
    return <Card title="The question" testId="question-card"><Nothing>Reading the brief&apos;s question…</Nothing></Card>;
  }
  const from = brief.data;
  const drafted = Boolean(from?.question.trim());
  const card: Card_ | null = drafted ? { question: from!.question, regulator: "", approach: "", context_of_use: from!.context,
                                         products: [], checklist: [], quotes: [] } : null;
  return (
    <Card title="The question" testId="question-card">
      <p className="dr-lede" data-testid="question-from-brief">
        {drafted ? "The question as drafted from the proposal: confirm it here and the brief has it too."
          : "No question card yet: the question agent drafts it when it runs, or write it here."}</p>
      {/* read only (T92): the form drawn, held disabled */}
      <fieldset disabled={!write} style={{ display: "contents" }}>
        <QuestionForm key={drafted ? "brief" : "empty"} card={card} onDone={() => undefined} />
      </fieldset>
    </Card>
  );
}

export function QuestionCard({ room }: { room: Room }) {
  const card = room.question ? fullCard(room.question) : null;
  // read only (T92 role-true): Confirm and Edit drawn disabled
  const acts = useRoomActs();
  const write = useMayWrite();
  const paper = usePaper();
  const [editing, setEditing] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  if (!card && !paper && acts) return <QuestionFromBrief projectId={acts.projectId} />;
  if (editing) {
    return (
      <Card title="The question" testId="question-card">
        <QuestionForm card={card} onDone={() => setEditing(false)} />
      </Card>
    );
  }
  if (!card) return <Card title="The question"><Nothing>No question card yet.</Nothing></Card>;
  return (
    <Card title="The question" testId="question-card"
          aside={room.question_confirmed ? <span className="dr-tag ok" data-testid="question-confirmed">Confirmed</span>
                                         : <span className="dr-tag warn">Draft: confirm it</span>}>
      <p className="dr-question" data-testid="question-text-shown">{card.question}</p>
      <dl className="dr-facts">
        {card.regulator && <div><dt>For whom</dt><dd>{card.regulator}</dd></div>}
        {card.approach && <div><dt>Approach</dt><dd>{card.approach}</dd></div>}
        {card.context_of_use && <div className="wide"><dt>Context of use</dt><dd>{card.context_of_use}</dd></div>}
      </dl>
      {card.products.length > 0 && (
        <ul className="dr-products" aria-label="Products compared">
          {card.products.map((p) => (
            <li key={p.name}><span className="dr-swatch" style={{ background: roleColour(p.role) }} aria-hidden />
              <span>{p.name}<span className="muted"> · {p.role}</span></span></li>
          ))}
        </ul>
      )}
      {problem && <div className="banner err" role="alert">{problem}</div>}
      {acts && !paper && (
        <div className="dr-actions">
          {!room.question_confirmed && (
            <button type="button" className="btn primary" disabled={!write || acts.busy} data-testid="question-confirm"
                    onClick={async () => { const got = await acts.question(card, true, "confirmed as drafted"); setProblem(got.problem); }}>
              Confirm
            </button>
          )}
          <button type="button" className="btn" disabled={!write} onClick={() => setEditing(true)} data-testid="question-edit">Edit</button>
        </div>
      )}
    </Card>
  );
}

/** The headline numbers (the Overview and the report's cover). The inputs are counted on the slot map, the single source
 *  of readiness (T51; UX-03, DR-30): the required PK-Sim inputs, and how many of them no gap holds up. */
export function Headline({ room, projectId }: { room: Room; projectId: string }) {
  const slots = useResource(SLOTS, { project_id: projectId });
  const read = room.files.filter((f) => f.state === "read" || f.state === "partly_read").length;
  const required = (slots.data?.slots ?? []).filter((s) => s.required);
  const filled = required.filter((s) => !isGap(s)).length;
  const tiles: [string, string, string][] = [
    ["files", String(read), read === 1 ? "file read" : "files read"],
    ["inputs", slots.data ? `${filled} of ${required.length}` : "…", "required inputs filled"],
    ["requests", String(room.requests.filter((r) => r.status === "open").length), "data requests open"],
    ["decisions", String(room.decisions.filter((d) => !d.chosen && !d.on_inputs).length), "decisions waiting"],
  ];
  return (
    <div className="dr-tiles" data-testid="headline">
      {tiles.map(([id, v, l]) => <div key={id} className="dr-tile" data-testid={`headline-${id}`}><span className="v">{v}</span><span className="l">{l}</span></div>)}
    </div>
  );
}

const NEED_KIND: Record<NeedItem["kind"], [string, string]> = {
  question: ["info", "Question"], decision: ["warn", "Decide"], conflict: ["bad", "Settle"], check: ["warn", "Check"],
  not_in_brief: ["warn", "Apply"], two_values: ["bad", "Settle"],
};

// a brief item: the room's value against the brief's (Start's step), each kept or applied here (S9; UX-03, DR-35)
const TAKE: Record<"apply" | "room" | "start", string> = { apply: "Apply", room: "Use the room's", start: "Keep the brief's" };

/** What needs a person first (plan 2026-11-26 §9, slice 5d), as code lists it (`room.needs_you`): the question, what
 *  holds an error, what disagrees, the checks to settle, then the decisions waiting. Each opens the one section where it
 *  is done; a brief item (P6) is settled here, with its own buttons. A fact the page shows no section for (pool only,
 *  slot-first decision 2) is listed without one; a decision opens its card. The population, sex, meal template and
 *  release model are Inputs' (D1): the sections that hold their facts say so. */
function NeedsYou({ room, go }: { room: Room; go: (section: string) => void }) {
  const paper = usePaper();
  const acts = useRoomActs();
  const write = useMayWrite();
  const [problems, setProblems] = useState<Record<string, string>>({});
  const settle = async (n: NeedItem, take: "apply" | "room" | "start") => {
    if (!acts) return;
    // the click asks for the value its button stands for, as the item shows it: a click on an item someone else settled
    // since is done only if they settled it to that value (the owner, 2026-12-04)
    const value = (n.values ?? []).find((v) => v.side === (take === "start" ? "start" : "room"))?.value ?? "";
    const got = await acts.settle(n.decision ?? "", take, n.path ?? "", n.seen ?? "", value);
    setProblems((was) => ({ ...was, [n.id]: got.problem ?? "" }));
  };
  // T18c (I1a): a status filter (by kind) and "Only what needs me", read from ?status= and ?only= as Inputs' To do was; with
  // "only" off, the data requests still open with the client are listed after what is the person's own
  const search = useSearchParams();
  const [kind, setKind] = useState<string>(((k) => (k && k in NEED_KIND ? k : ""))(search.get("status")));
  const [only, setOnly] = useState(search.get("only") !== "0");
  const mine = room.needs_you ?? [];
  const items = mine.filter((n) => !kind || n.kind === kind);
  const waitingOnClient = only ? [] : room.requests.filter((r) => r.status === "open");
  const kinds = [...new Set(mine.map((n) => n.kind))];
  const titles = new Map(shownLayout(room.layout ?? []).flatMap((g) => g.sections.map((s) => [s.id, sectionTitle(s)] as const)));
  // a section the page does not show (pool only) has no "Open": the item says where its facts are kept
  const shownAt = (n: NeedItem) => titles.has(n.section);
  const shown = paper ? items : items.slice(0, 10);
  return (
    <Card title="Needs you" testId="needs-you" aside={<span className="muted dr-small">Each opens where it is done; a brief item is settled here</span>}>
      {!paper && (
        <div className="dr-actions" data-testid="needs-controls">
          <div className="dr-seg" role="group" aria-label="Show">
            <button type="button" aria-pressed={kind === ""} className={kind === "" ? "on" : ""} data-testid="needs-filter-all" onClick={() => setKind("")}>
              All <span className="status-num">{mine.length}</span></button>
            {kinds.map((k) => (
              <button key={k} type="button" aria-pressed={kind === k} className={kind === k ? "on" : ""} data-testid={`needs-filter-${k}`}
                      onClick={() => setKind(k)}>{NEED_KIND[k][1]} <span className="status-num">{mine.filter((n) => n.kind === k).length}</span></button>
            ))}
          </div>
          <label className="only-mine">
            <input type="checkbox" checked={only} onChange={(e) => setOnly(e.target.checked)} data-testid="needs-only" /> Only what needs me
          </label>
        </div>
      )}
      {items.length ? (
        <ul className="dr-list">
          {shown.map((n) => (
            <li key={n.id} className="dr-flag dr-need" data-testid={`need-${n.id}`} data-kind={n.kind}>
              <span className={`dr-tag ${n.severity === "error" ? "bad" : NEED_KIND[n.kind][0]} small`}>{NEED_KIND[n.kind][1]}</span>
              <span className="dr-need-body">
                <span><strong>{plain(n.title)}</strong>{(n.count ?? 1) > 1 ? <span className="muted"> ({n.count})</span> : null}</span>
                {n.detail && <span className="muted dr-small">{plain(n.detail)}</span>}
                {(n.values ?? []).map((v) => (
                  <span key={v.side} className="dr-small" data-testid={`need-value-${v.side}-${n.id}`}>
                    {v.side === "start" ? "The brief" : "The room"}: {v.value}{v.by ? ` (${v.by})` : ""}
                  </span>
                ))}
                {(n.sources ?? []).length > 0 && <Sources chips={n.sources ?? []} max={2} />}
                {problems[n.id] && <span className="dr-small" role="alert" data-testid={`need-problem-${n.id}`}>{problems[n.id]}</span>}
              </span>
              {!paper && (n.takes ?? []).length > 0 && (
                <span className="dr-need-open">
                  {(n.takes ?? []).map((take) => (
                    <button key={take} type="button" className="btn small" disabled={!write || !acts || acts.busy}
                            aria-label={`${TAKE[take]}: ${n.title}`} onClick={() => settle(n, take)} data-testid={`need-take-${take}-${n.id}`}>{TAKE[take]}</button>
                  ))}
                </span>
              )}
              {!paper && !(n.takes ?? []).length && shownAt(n) && (
                <span className="dr-need-open">
                  <span className="muted dr-small">{titles.get(n.section) ?? ""}</span>
                  <button type="button" className="btn small" onClick={() => go(n.kind === "decision" ? n.id : n.section)} data-testid={`need-open-${n.id}`}
                          aria-label={`Open ${titles.get(n.section) ?? "its section"}: ${plain(n.title)}`}>Open</button>
                </span>
              )}
              {!paper && !(n.takes ?? []).length && !shownAt(n) && (
                <span className="dr-need-open muted dr-small" data-testid={`need-pool-${n.id}`}>Kept with the files: no model input takes it</span>
              )}
            </li>
          ))}
        </ul>
      ) : <p className="muted m-0" data-testid="needs-you-none">{kind ? "Nothing of this kind waits for you." : "Nothing in this delivery waits for you."}</p>}
      {waitingOnClient.length > 0 && (
        <div data-testid="needs-waiting-client">
          <h4 className="dr-sections-group-title">Waiting on the client</h4>
          <ul className="dr-list">
            {waitingOnClient.map((r) => <li key={r.id} data-testid={`waiting-${r.id}`}><strong>{r.id}</strong> {r.title}</li>)}
          </ul>
        </div>
      )}
      {!paper && items.length > shown.length && <p className="muted">and {items.length - shown.length} more, each in its section</p>}
    </Card>
  );
}

/** "Send to the model" reachable from the Overview (T18b-2, S12): it opens the section that holds the send, where its
 *  blockers, reason and signature are. The send itself stays there (one place, one signature). */
function SendFromOverview({ room, go }: { room: Room; go: (section: string) => void }) {
  const target = (room.layout ?? []).flatMap((g) => g.sections).find((s) => s.parts.includes("inputs"))?.id ?? "inputs";
  return (
    <Card title="Send to PK-Sim" testId="overview-send">
      <p className="dr-note m-0">What is sent, what still blocks it and the signature are in the section that holds the send.</p>
      <button type="button" className="btn primary" onClick={() => go(target)} data-testid="overview-send-go">Open the send</button>
    </Card>
  );
}

/** The Overview (UX-03): the headline numbers once a file is read, what needs you first (the question to write or confirm
 *  among it), and the way to the send. The question card is in Question and Context of Use (DR-26); the rail lists every
 *  section with its dot and, while it is empty, what it will hold (DR-40, DR-41). */
export function Overview({ room, go, stage = "read" }: { room: Room; go: (section: string) => void; stage?: RoomStage }) {
  const paper = usePaper();
  const acts = useRoomActs();
  return (
    <>
      {stage !== "empty" && acts && <Headline room={room} projectId={acts.projectId} />}
      <NeedsYou room={room} go={go} />
      {!paper && <SendFromOverview room={room} go={go} />}
    </>
  );
}

// --- files -----------------------------------------------------------------------------------------------------------

const KIND: Record<string, string> = {
  pdf: "PDF", docx: "Word", workbook: "Workbook", delimited: "Table (text)", text: "Text", image: "Image", archive: "Archive", other: "Other",
};

function pages(list: readonly number[]): string {
  const out: string[] = [];
  let i = 0;
  while (i < list.length) {
    let j = i;
    while (j + 1 < list.length && list[j + 1] === list[j] + 1) j++;
    out.push(j > i ? `${list[i]}–${list[j]}` : String(list[i]));
    i = j + 1;
  }
  return out.join(", ");
}

function Purpose({ file }: { file: FileView }) {
  const t = file.triage;
  if (file.duplicate_of) return <span className="dr-tag">Duplicate</span>;
  if (!t) return <span className="dr-tag quiet">Not sorted yet</span>;
  return <span className={`dr-tag ${t.purpose === "used" ? "ok" : t.purpose === "context" ? "info" : "quiet"}`}>{PURPOSE[t.purpose]}</span>;
}

function notes(file: FileView): string[] {
  const out: string[] = [];
  if (file.ocr_pages.length) out.push(`read by OCR: p. ${pages(file.ocr_pages)}`);
  if (file.turned_pages.length) out.push(`turned upright: p. ${pages(file.turned_pages)}`);
  if (file.duplicate_of) out.push(`same file as ${baseName(file.duplicate_of)}`);
  if (file.same_content_as) out.push(`same content as ${baseName(file.same_content_as)}`);
  if (file.state === "unreadable" || file.state === "unsupported") out.push(file.reason || "not read");
  if (file.state === "partly_read") out.push(`partly read${file.reason ? `: ${file.reason}` : ""}`);
  return out;
}

/** Why a file is withheld (D-15, T47; the decision's number is not shown: UX-03, DR-102): the studies whose values it holds, and that it opens once the MAP is signed. */
function blindedWhy(f: FileView): string {
  const by = f.blinded_by.length ? f.blinded_by.join(", ") : "a blinded study";
  return `Holds the values of ${by}, blinded until the MAP is signed: not opened in the room until then.`;
}

/** A check about a whole file, shown as a tag on its row (slice 5d). */
const FILE_TAG: Record<string, string> = { PERSONAL_DATA: "Personal data", FILE_NAMES_NOT_THE_DRUG: "Never names the drug" };

/** `checks`: the room's checks the layout places with the files (slice 5d); without a layout, every check (as before). */
export function Files({ room, run, checks }: { room: Room; run: Run | null; checks?: readonly Problem[] }) {
  // duplicates under the file they repeat, in the delivery's order
  const firsts = room.files.filter((f) => !f.duplicate_of);
  const ordered = firsts.flatMap((f) => [f, ...room.files.filter((d) => d.duplicate_of === f.path)]);
  const placed = checks ?? room.problems;
  const onFile = (path: string) => placed.filter((p) => FILE_TAG[p.code] && p.where?.file === path);
  const reading = placed.filter((p) => p.severity !== "info" && !(FILE_TAG[p.code] && p.where));
  const unsorted = run?.stages.find((s) => s.id === "triage")?.state === "skipped";
  if (!room.files.length) return <Nothing>No file is read yet: add the client&apos;s files and run.</Nothing>;
  return (
    <>
      <Card title={`${room.files.length} files`} testId="files-card"
            aside={unsorted ? <span className="muted dr-small">Not sorted: the sorting step has no AI model yet</span> : undefined}>
        <Table head={["File", "Pages", "Purpose", "Notes"]} label="The delivery's files" testId="files-table">
          {ordered.map((f) => (
            <Row key={f.path} testId={`file-row-${baseName(f.path)}`} cells={[
              <span key="n" className={`dr-file${f.duplicate_of ? " dup" : ""}`}><span className="dr-file-name">{f.name}</span>
                <span className="dr-file-kind">{KIND[f.kind] ?? f.kind}</span></span>,
              <span key="p" className="tnum">{f.pages || "—"}</span>,
              <Purpose key="u" file={f} />,
              <span key="o" className="dr-notes">
                {f.blinded && <span className="dr-tag warn" data-testid="file-blinded" title={blindedWhy(f)}>Blinded</span>}
                {onFile(f.path).map((p) => <span key={p.code} className="dr-tag warn" data-testid={`file-check-${p.code}`}>{FILE_TAG[p.code]}</span>)}
                {f.ocr_pages.length > 0 && <span className="dr-tag info" data-testid="read-by-ocr">Read by OCR</span>}
                {notes(f).filter((n) => !n.startsWith("read by OCR")).join(" · ")}
              </span>,
            ]} details={(
              <dl className="dr-facts">
                <div className="wide"><dt>In the delivery</dt><dd>{f.path}</dd></div>
                {f.blinded && <div className="wide"><dt>Blinded</dt><dd data-testid="file-blinded-why">{blindedWhy(f)}</dd></div>}
                {f.triage?.reason && <div className="wide"><dt>Why</dt><dd>{f.triage.reason}</dd></div>}
                {f.triage?.study && <div><dt>Study</dt><dd>{f.triage.study}</dd></div>}
                {notes(f).length > 0 && <div className="wide"><dt>Reading</dt><dd>{notes(f).join(" · ")}</dd></div>}
                {onFile(f.path).map((p) => <div key={p.code} className="wide"><dt>{FILE_TAG[p.code]}</dt><dd>{p.message}</dd></div>)}
              </dl>
            )} />
          ))}
        </Table>
      </Card>
      {room.withheld.length > 0 && (
        <Card title="Withheld until the MAP is signed" testId="files-withheld"
              aside={<span className="muted dr-small">Blinded studies&apos; values are not shown in the room</span>}>
          <ul className="dr-list">
            {room.withheld.map((w) => (
              <li key={w.study} data-testid={`withheld-${w.study}`}>
                <span>Study {w.study}: its values are withheld ({plain(w.why)}){w.files.length > 0 ? `; ${w.files.length === 1 ? "its file" : `its ${w.files.length} files`} not opened here` : ""}.</span>
              </li>
            ))}
          </ul>
        </Card>
      )}
      {reading.length > 0 && (
        <Card title="Reading checks" testId="reading-checks"
              aside={<span className="muted dr-small">What code refused or could not place, and why</span>}>
          <ul className="dr-list">
            {reading.slice(0, 12).map((p, i) => <li key={i}><span>{p.message}</span> {p.where && <Sources chips={[p.where]} />}</li>)}
          </ul>
          {reading.length > 12 && <p className="muted">and {reading.length - 12} more</p>}
        </Card>
      )}
    </>
  );
}
