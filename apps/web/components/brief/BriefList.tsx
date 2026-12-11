"use client";

import { useEffect, useRef, useState } from "react";

import { BRIEF_CHANGED } from "@/components/inputs/after";
import { InlineIssue } from "@/components/kit";
import { Button } from "@/components/kit/Button";
import { SourcePeek } from "@/components/kit/SourcePeek";
import { Fields } from "@/components/start/Blocks";
import { useMayWrite } from "@/components/start/may-write";
import { narrow, send } from "@/lib/api";
import type { BriefView, Citation } from "@/lib/brief";
import { useMutation, useResource } from "@/lib/hooks";
import { marks as startMarks, type BriefChange } from "@/lib/start";

type Focus = { sha256: string; page: number; quote: string | null } | null;

/** One list of the brief (the products, the populations), shown where it is used (page review 1, the owner's decision 3
 *  of 2026-10-29: Start no longer shows them). Each item's fields show their source and are changed in place; an item
 *  is added at the end and removed with the reason, which the brief keeps. The data plan follows every change. */
export function BriefList({ projectId, group, fields, title, lede, testId, addAt }: {
  projectId: string; group: "products" | "populations"; fields: string[]; title: string; lede: string; testId: string;
  /** when set (a moment), the form that adds an item opens, in view, with the focus on its first field (a link that
   *  names "Add a product" lands on it: round 3, owner-job gap 11) */
  addAt?: number | null;
}) {
  const page = useResource("/api/v1/projects/{project_id}/brief", { project_id: projectId }, { select: (d) => narrow<BriefView>(d) });
  const { run } = useMutation();
  const [adding, setAdding] = useState(false);
  const [removing, setRemoving] = useState<number | null>(null);
  const write = useMayWrite();     // read only (T92): Add and Remove drawn disabled
  const [reason, setReason] = useState("");
  const [problem, setProblem] = useState<string | null>(null);
  const [focus, setFocus] = useState<Focus>(null);
  const adder = useRef<HTMLDivElement>(null);
  const view = page.data;
  useEffect(() => { if (addAt) setAdding(true); }, [addAt]);
  useEffect(() => {
    if (!addAt || !adding || !view) return;
    const timer = window.setTimeout(() => {
      adder.current?.scrollIntoView({ block: "center" });
      // its first control: a field's input, or the "Set" that opens it
      adder.current?.querySelector<HTMLElement>("input, select, textarea, button")?.focus({ preventScroll: true });
    }, 50);
    return () => window.clearTimeout(timer);
  }, [addAt, adding, Boolean(view)]); // eslint-disable-line react-hooks/exhaustive-deps
  if (!view) return null;
  const def = view.catalog.groups.find((g) => g.id === group);
  if (!def) return null;
  const items = view.brief.groups[group] ?? [];
  const noun = def.label.toLowerCase().replace(/s$/, "");
  const shown = def.fields.filter((f) => fields.includes(f.id)).map((f) => f.id);
  const paths = (i: number) => shown.map((f) => `${group}[${i}].${f}`);
  const open = (c: Citation) => setFocus({ sha256: c.doc_sha256, page: c.page, quote: c.quote });

  async function save(changes: BriefChange[]): Promise<string | null> {
    const { problem: refused } = await run(() => send("put", "/api/v1/projects/{project_id}/brief", { project_id: projectId }, { changes }), BRIEF_CHANGED);
    return refused;
  }

  async function answer(questionId: string, text: string, status: "answered" | "accepted_as_limitation") {
    const { problem: refused } = await run(() => send("post", "/api/v1/projects/{project_id}/brief/questions/{question_id}",
      { project_id: projectId, question_id: questionId }, { answer: text, status }), BRIEF_CHANGED);
    setProblem(refused);
  }

  async function remove(index: number) {
    const { problem: refused } = await run(() => send("post", "/api/v1/projects/{project_id}/brief/items:remove",
      { project_id: projectId }, { group, index, reason: reason.trim() }), BRIEF_CHANGED);
    setProblem(refused);
    if (!refused) { setRemoving(null); setReason(""); }
  }

  const marks = startMarks(view, answer);
  return (
    <section className="card brief-list" data-testid={testId}>
      <h3 className="mt-0">{title} <span className="muted">· {items.length}</span></h3>
      <p className="muted mt-0">{lede}</p>
      {items.map((_, i) => (
        <div key={i} className="note-item" data-testid={`${testId}-${i}`}>
          <Fields view={view} paths={paths(i)} save={save} open={open} marks={marks} />
          {removing === i ? (
            <div className="row gap-6">
              <input value={reason} onChange={(e) => setReason(e.target.value)} placeholder="why it goes (kept with the brief)"
                     aria-label={`why ${noun} ${i + 1} goes`} className="flex-1" />
              <Button type="button" className="btn" disabled={!reason.trim()} why={!reason.trim() && "Type a reason first"} onClick={() => remove(i)}>Remove it</Button>
              <button type="button" className="btn" onClick={() => setRemoving(null)}>Keep it</button>
            </div>
          ) : (
            <button type="button" className="link-btn" data-testid={`${testId}-${i}-remove`} disabled={!write}
                    onClick={() => { setRemoving(i); setReason(""); }}>Remove this {noun}</button>
          )}
        </div>
      ))}
      {adding ? (
        <div className="note-item adding" data-testid={`${testId}-new`} ref={adder}>
          <p className="muted m-0-0-4 fs-13">A new {noun}: it is kept once one of its fields is saved.</p>
          <Fields key={items.length} view={view} paths={paths(items.length)} save={save} open={open} marks={marks} />
          <button type="button" className="link-btn" onClick={() => setAdding(false)}>Done</button>
        </div>
      ) : (
        <button type="button" className="btn" data-testid={`${testId}-add`} disabled={!write} onClick={() => setAdding(true)}>Add a {noun}</button>
      )}
      {problem && <InlineIssue severity="error">{problem}</InlineIssue>}
      {focus && (
        <SourcePeek projectId={projectId} source={{ doc_sha256: focus.sha256, page: focus.page, quote: focus.quote }}
                    onClose={() => setFocus(null)} />
      )}
    </section>
  );
}
