"use client";

import { type ReactNode } from "react";

import { FieldRow, NeedsYou, QuestionRow } from "@/components/start/FieldRow";
import type { BriefView } from "@/lib/brief";
import { defOf, recordOf, type Marks, type Open, type Save } from "@/lib/start";

/** One numbered block of the Start screen. */
export function Block({ n, title, lede, testId, children }: {
  n?: number; title: string; lede?: ReactNode; testId: string; children: ReactNode;
}) {
  return (
    <section className="card start-block" data-testid={testId}>
      <header className="start-block-head">
        {n !== undefined && <span className="start-block-n" aria-hidden>{n}</span>}
        <div>
          <h2>{title}</h2>
          {lede && <p className="muted">{lede}</p>}
        </div>
      </header>
      {children}
    </section>
  );
}

export function Fields({ view, paths, save, open, marks, notApplicable = [], suggestions = {}, labels = {}, extras = {},
  confirmable = [] }: {
  view: BriefView; paths: string[]; save: Save; open: Open; marks: Marks; notApplicable?: string[];
  /** Fields that need a person's word, confirmed in place (the ICH M15 texts). */
  confirmable?: string[];
  suggestions?: Record<string, string[]>;
  /** A label for this screen where the catalog's speaks to the intake agent. */
  labels?: Record<string, string>;
  /** Something shown under a field's value (what an application adds). */
  extras?: Record<string, ReactNode>;
}) {
  return (
    <div className="sb-rows">
      {paths.map((p) => (
        <FieldRow key={`${p}:${recordOf(view, p).at ?? ""}`} path={p} save={save} record={recordOf(view, p)}
                  def={labels[p] ? { ...defOf(view, p), label: labels[p] } : defOf(view, p)}
                  open={open} allowNotApplicable={notApplicable.includes(p)} suggestions={suggestions[p]} extra={extras[p]}
                  issues={marks.issues(p)} questions={marks.questions(p)} onAnswer={marks.answer}
                  confirmable={confirmable.includes(p)} />
      ))}
    </div>
  );
}

/** The issues and open questions of fields Start does not show (the molecular weight and InChIKey moved off it), shown
 *  in the block they belong to, so nothing that holds Start up is out of sight. */
export function HiddenMarks({ paths, marks }: { paths: string[]; marks: Marks }) {
  return (
    <>
      {paths.map((p) => (
        <div key={p}>
          <NeedsYou issues={marks.issues(p)} />
          {marks.questions(p).map((q) => <QuestionRow key={q.id} q={q} onAnswer={marks.answer} />)}
        </div>
      ))}
    </>
  );
}
