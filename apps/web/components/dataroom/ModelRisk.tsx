"use client";

// The model risk (ICH M15) in the Data room (T18b-3; parity v2 S4a to S4d): the influence and consequence ratings, the
// tier among the admitted tiers and "Why this tier", the suggested rating taken or kept with a reason, the rationales
// m15.influence and m15.consequence, and the internal target. Moved exactly as it is on Start (the owner, 2026-12-09):
// Start's own picker, the same brief, the same PUT and question calls (no second write path); the rule and its content
// stay UNVERIFIED. Open questions on the model-risk fields the picker has no row for are answered here (T18b-2 left them
// out of its "other questions").

import { useState } from "react";

import { Card, Nothing } from "./kit";
import { QuestionRow } from "@/components/start/FieldRow";
import { RiskPicker, riskKey } from "@/components/start/RiskPicker";
import { narrow, send } from "@/lib/api";
import type { BriefView, Citation } from "@/lib/brief";
import { useMutation, useResource, type After } from "@/lib/hooks";
import { marks as startMarks, type BriefChange } from "@/lib/start";

const BRIEF = "/api/v1/projects/{project_id}/brief" as const;
/** A change to the brief: it, the steps and the inputs follow it (as on Start). */
const BRIEF_CHANGED: After = {
  reads: [BRIEF, "/api/v1/projects/{project_id}/steps", "/api/v1/projects/{project_id}/inputs",
          "/api/v1/projects/{project_id}/client-data", "/api/v1/projects/{project_id}/dataroom"],
  server: true,
};
const RISK = /^(m15\.|acceptance\.)/;
/** The picker's own rows for questions: its rationale fields. */
const IN_PICKER = new Set(["m15.influence", "m15.consequence"]);

export function ModelRisk({ projectId }: { projectId: string }) {
  const page = useResource(BRIEF, { project_id: projectId }, { select: (d) => narrow<BriefView>(d), poll: (d) => d.extraction_running });
  const { run } = useMutation();
  const [note, setNote] = useState<string | null>(null);
  const [focus, setFocus] = useState<Citation | null>(null);
  const view = page.data;
  if (page.problem) return <Card title="Model risk (ICH M15)" testId="room-risk"><div className="banner err" role="alert">{page.problem}</div></Card>;
  if (!view) return <Card title="Model risk (ICH M15)" testId="room-risk"><Nothing>Reading the brief…</Nothing></Card>;

  async function save(changes: BriefChange[]): Promise<string | null> {
    const { problem } = await run(() => send("put", BRIEF, { project_id: projectId }, { changes }), BRIEF_CHANGED);
    return problem;
  }
  async function answer(questionId: string, text: string, status: "answered" | "accepted_as_limitation") {
    const { problem } = await run(() => send("post", "/api/v1/projects/{project_id}/brief/questions/{question_id}",
      { project_id: projectId, question_id: questionId }, { answer: text, status }), BRIEF_CHANGED);
    if (problem) setNote(problem);
  }
  const marks = startMarks(view, answer);
  const open = (c: Citation) => setFocus(c);
  const questions = view.brief.questions.filter((q) => q.status === "open" && RISK.test(q.field) && !IN_PICKER.has(q.field));
  return (
    <div data-testid="room-risk" className="start-screen">
      <RiskPicker key={riskKey(view)} view={view} save={save} open={open} marks={marks} numbered={false} />
      {questions.length > 0 && (
        <div data-testid="room-risk-questions">
          <h3 className="start-sub">Open questions on the model risk</h3>
          {questions.map((q) => <QuestionRow key={q.id} q={q} onAnswer={answer} />)}
        </div>
      )}
      {note && <div className="banner err" role="alert" data-testid="room-risk-problem">{note}</div>}
      {focus && <p className="muted" data-testid="room-risk-source">{focus.source}: “{focus.quote}”</p>}
    </div>
  );
}
