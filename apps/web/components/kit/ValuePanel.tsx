"use client";

// The value panel (H1 plan task 19, UX-22; C08, R15): one value's record on the kit's side panel, beside the list it was
// opened from: where it comes from (its file, page and place on the page, or its DOI, PubMed id or link), who decided it
// and when, why it has its grade and under which rubric, and how it was converted to PK-Sim's unit. Only what the API
// holds for a value (`EvidenceItem`): nothing is said of what uses it, the API has no such link. A value from a file that
// holds a blinded study's values (D-15: the project's documents say so, `DocumentView.blinded`) is masked with why, as the
// delivery's source view and the source peek mask it (`WITHHELD`, `withheldWhy`): its number, its PK-Sim number, its
// quote and its conversion are never shown, here or in a name, and its page is not offered. Until the panel knows
// whether the file is withheld, it shows none of them either.

import { useEffect, useRef, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";

import { WITHHELD } from "@/components/delivery/shared";
import { PeekButton } from "@/components/kit/SourcePeek";
import { SidePanel } from "@/components/kit/SidePanel";
import type { Schema } from "@/lib/api";
import { useResource } from "@/lib/hooks";
import { paramLabel, unitText, whenText, withheldWhy } from "@/lib/words";

type Item = Schema<"EvidenceItemView">;

/** A panel opened elsewhere on the page closes this one: one value's record at a time. */
const OPENED = "value-panel-opened";

/** The address as an http(s) link, or null for any other scheme (`javascript:`, `data:`, …) or a malformed one. */
export function httpUrl(url: string | null | undefined): string | null {
  if (!url) return null;
  try {
    const u = new URL(url);
    return u.protocol === "https:" || u.protocol === "http:" ? u.href : null;
  } catch {
    return null;
  }
}

const num = (v: number | string | null) => (v === null ? "—" : typeof v === "number" ? String(+v.toPrecision(6)) : v);

/** Who made a proposal or a decision, in words: the software's own rule, an agent's run, or the person's id. */
function byWhom(actor: string | null | undefined): string {
  if (!actor) return "someone not recorded";
  if (actor === "code") return "the software (a rule applied when it was stored)";
  if (actor.startsWith("agent:")) return `an agent (run ${actor.slice("agent:".length)})`;
  return actor;
}

const SOURCE_KIND: Record<Item["source_type"], string> = {
  CLIENT_REPORT: "client report", CLIENT_FILE: "client file", REGULATORY_REVIEW: "regulatory review", PUBLICATION: "publication",
  DATABASE: "database", OSP_LIBRARY: "OSP library", PROPOSAL: "the proposal", PREDICTED: "predicted", ASSUMPTION: "assumption (no source)",
};

/** What a person decided about the value, with who and when: "Accepted by dev on 11 Dec 2026, 10:20". */
function decision(item: Item): string {
  const when = item.decided_at ? ` on ${whenText(item.decided_at)}` : "";
  if (item.state === "ACCEPTED") return `Accepted by ${byWhom(item.decided_by)}${when}.`;
  if (item.state === "REJECTED") return `Excluded by ${byWhom(item.decided_by)}${when}.`;
  return `Not decided yet: proposed by ${byWhom(item.proposed_by)} on ${whenText(item.proposed_at)}, waiting for a person to accept or exclude it.`;
}

function Row({ term, children, testId }: { term: string; children: ReactNode; testId?: string }) {
  return <><dt>{term}</dt><dd data-testid={testId}>{children}</dd></>;
}

export function ValuePanel({ value: item, projectId, onClose }: {
  value: Item;
  /** the project, whose documents name the value's file and say whether it is withheld (D-15) */
  projectId: string;
  onClose: () => void;
}) {
  const name = paramLabel(item.target);
  const s = item.source;
  const sha = s.doc_sha256 ?? null;
  const docs = useResource("/api/v1/projects/{project_id}/documents", { project_id: projectId }, { enabled: Boolean(sha) });
  const doc = sha ? docs.data?.documents.find((d) => d.sha256 === sha) : undefined;
  // withheld: true, false, or not known yet (the documents are being read, or could not be): shown as withheld meanwhile
  const known = !sha || docs.data !== null;
  // the API's own word first (T72: GET /evidence masks the value of a file or study withheld now), then the documents'
  const withheld = Boolean(item.withheld) || !known || Boolean(doc?.blinded);
  const file = doc?.name ?? (s.title || null);

  // the focus goes back to what opened the panel when it closes (Close, Escape), unless another panel took it
  const [opener] = useState(() => (typeof document === "undefined" ? null : document.activeElement as HTMLElement | null));
  useEffect(() => () => {
    const now = document.activeElement;
    if (opener?.isConnected && (!now || now === document.body)) opener.focus();
  }, [opener]);
  const close = useRef(onClose);
  close.current = onClose;
  useEffect(() => {
    const me = {};
    window.dispatchEvent(new CustomEvent(OPENED, { detail: me }));
    const other = (e: Event) => { if ((e as CustomEvent).detail !== me) close.current(); };
    window.addEventListener(OPENED, other);
    return () => window.removeEventListener(OPENED, other);
  }, []);

  // a source's url is data (read from a document or an agent): only an http(s) address becomes a link, never a
  // `javascript:` or other scheme; anything else is shown as text
  const webUrl = httpUrl(s.url);
  const link = webUrl || (s.doi ? `https://doi.org/${s.doi}` : "");
  const masked = (shown: ReactNode) => (withheld ? <span className="muted">{known ? WITHHELD : "…"}</span> : shown);
  return (
    <SidePanel title={name} label={`The value of ${name}`} onClose={onClose} testId="value-panel">
      {withheld && known && (
        <p className="delivery-withheld m-0-0-8" data-testid="value-panel-withheld">
          {WITHHELD}: {file ?? "its file"} is withheld until the plan is signed: {withheldWhy(doc?.blinded_by ?? [])}. Its number,
          quote and conversion are not shown here.
        </p>
      )}
      {sha && docs.problem && (
        <p className="delivery-problem" role="alert" data-testid="value-panel-problem">
          Whether its file is withheld could not be read, so its number is not shown: {docs.problem}</p>
      )}
      <dl className="facts" style={{ overflowWrap: "anywhere" }}>
        <Row term="Value" testId="value-panel-value">{masked(<>{num(item.value)} {unitText(item.unit)}</>)}</Row>
        {/* a withheld value's row is said withheld, whether it had a PK-Sim number or not (the API leaves it out, T72) */}
        {(item.value_pksim !== null || withheld) && <Row term="In PK-Sim" testId="value-panel-pksim">{masked(<>{num(item.value_pksim)} {unitText(item.unit_pksim)}</>)}</Row>}
        <Row term="Conversion" testId="value-panel-conversion">{masked(item.conversion || <span className="muted">none recorded</span>)}</Row>
      </dl>

      <h3 className="fs-13 m-12-0-0">Where it comes from</h3>
      <dl className="facts mt-4" data-testid="value-panel-source" style={{ overflowWrap: "anywhere" }}>
        <Row term={sha ? "File" : "Source"} testId="value-panel-file">{file ?? <span className="muted">no title recorded</span>}</Row>
        {(s.authors || s.year) && <Row term="Authors">{[s.authors, s.year].filter(Boolean).join(", ")}</Row>}
        {s.page !== null && s.page !== undefined && <Row term="Page" testId="value-panel-page">{s.page}</Row>}
        {s.locator && <Row term="Place on the page" testId="value-panel-locator">{s.locator}</Row>}
        {s.doi && <Row term="DOI" testId="value-panel-doi"><a href={`https://doi.org/${s.doi}`} target="_blank" rel="noreferrer">{s.doi}</a></Row>}
        {s.pmid && <Row term="PubMed"><a href={`https://pubmed.ncbi.nlm.nih.gov/${s.pmid}/`} target="_blank" rel="noreferrer">{s.pmid}</a></Row>}
        {s.url && <Row term="Link">{webUrl
          ? <a href={webUrl} target="_blank" rel="noopener noreferrer">{s.url}</a>
          : <span data-testid="value-panel-url-text">{s.url}</span>}</Row>}
        <Row term="Kind">{SOURCE_KIND[item.source_type] ?? item.source_type.toLowerCase()} · {item.provider === "CLIENT" ? "the client's" : "literature"}</Row>
        {(item.quote || withheld) && <Row term="Quote" testId="value-panel-quote">{masked(item.quote ? <>“{item.quote}”</> : null)}</Row>}
      </dl>
      {/* the page itself, in the source peek; not offered for a withheld file (its pages wait, as on Client files) */}
      {!withheld && (sha || link || s.pmid || item.quote) && (
        <p className="row gap-6 m-0 fs-13">
          <PeekButton projectId={projectId} source={{ ...s, quote: item.quote }} label={name} testId="value-panel-peek" />
          <span className="muted">Open the source{s.page ? ` at page ${s.page}` : ""}</span>
        </p>
      )}

      <h3 className="fs-13 m-12-0-0">Who decided it</h3>
      <p className="m-4-0-0" data-testid="value-panel-decided">{decision(item)}</p>

      <h3 className="fs-13 m-12-0-0">Its grade</h3>
      <dl className="facts mt-4" data-testid="value-panel-grade">
        <Row term="Grade">{item.confidence}</Row>
        <Row term="Why" testId="value-panel-grade-reason">{item.grade_reason || <span className="muted">not recorded (graded before the rubric named its rule)</span>}</Row>
        <Row term="Rubric" testId="value-panel-grade-rubric">{item.grade_rubric ? `the evidence grading rubric, version ${item.grade_rubric}` : <span className="muted">not recorded</span>}</Row>
      </dl>
    </SidePanel>
  );
}

/** A value on a row that opens its record in the value panel: `evidenceId` is the value's id; its record is read from the
 *  project's evidence when the panel opens. Its name says whose value it is, never the value (D-15). */
export function ValueOpen({ projectId, evidenceId, name, children, testId }: {
  projectId: string; evidenceId: string; name: string; children: ReactNode; testId?: string;
}) {
  const [open, setOpen] = useState(false);
  const read = useResource("/api/v1/projects/{project_id}/evidence", { project_id: projectId }, {
    enabled: open, select: (page) => ({ item: page.evidence.find((e) => e.id === evidenceId) ?? null }),
  });
  const item = read.data?.item ?? null;
  return (
    <>
      <button type="button" className="link-btn" aria-expanded={open} aria-busy={open && !read.data && !read.problem}
              aria-label={`The value of ${name}: its source, decision and grade`} data-testid={testId}
              onClick={(e) => { e.stopPropagation(); setOpen(!open); }}>
        {children}
      </button>
      {/* the panel opens once the record is read, so the focus it takes goes back to this button when it closes; drawn on
          the page's body, so it takes none of the row's type (a value cell is set in the mono face), and its clicks stop
          there, so none reaches the row (a conflict's row picks its value when clicked) */}
      {open && item && createPortal(
        <div onClick={(e) => e.stopPropagation()}>
          <ValuePanel value={item} projectId={projectId} onClose={() => setOpen(false)} />
        </div>, document.body)}
      {open && (read.problem || (read.data && !item)) && (
        <span className="muted fs-12" role="alert"> {read.problem ?? "This value's record was not found."}</span>
      )}
    </>
  );
}
