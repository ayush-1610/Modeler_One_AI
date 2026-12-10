"use client";

// "What is modelled" in the Data room (T18b-1; parity v2 S5a to S5e): the product gates, the formulation types, the
// scenarios' routes, food state and dose, and nonlinearity and enterohepatic recycling. The same brief, the same
// fields, the same PUT as Start (no second write path); the pieces are Start's own. Since `/start` leads here (UX-25):
// the elimination and transport pathways (S3b), with their drafts and open questions, which the send waits on, and the
// brief's products (I3c: name, role, dosage form, strength, release; added and removed as on Inputs). A value's source
// opens in the source peek, which masks a blinded file's numbers (D-15).

import { useState } from "react";

import { Card, Nothing } from "./kit";
import { BriefList } from "@/components/brief/BriefList";
import { SourcePeek, type PeekSource } from "@/components/kit/SourcePeek";
import { ScopeGates } from "@/components/start/ScopeGates";
import { Pathways, Stated } from "@/components/start/ShortBrief";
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

export function WhatIsModelled({ projectId }: { projectId: string }) {
  const page = useResource(BRIEF, { project_id: projectId }, { select: (d) => narrow<BriefView>(d), poll: (d) => d.extraction_running });
  const { run } = useMutation();
  const [note, setNote] = useState<string | null>(null);
  const docs = useResource("/api/v1/projects/{project_id}/documents", { project_id: projectId });
  const [focus, setFocus] = useState<PeekSource | null>(null);
  const view = page.data;
  if (page.problem) return <Card title="What is modelled" testId="what-modelled"><div className="banner err" role="alert">{page.problem}</div></Card>;
  if (!view) return <Card title="What is modelled" testId="what-modelled"><Nothing>Reading the brief…</Nothing></Card>;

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
  // a quote from a file the project's library does not hold (a Data room file): its quote and where, not a stored page
  const open = (c: Citation) => setFocus(docs.data && !docs.data.documents.some((d) => d.sha256 === c.doc_sha256)
    ? { doc_sha256: null, page: c.page, quote: c.quote, title: c.source, locator: c.locator }
    : { doc_sha256: c.doc_sha256, page: c.page, quote: c.quote });
  const at = (path: string) => view.brief.fields[path]?.at ?? "";
  return (
    <div data-testid="what-modelled" className="start-screen">
      <ScopeGates view={view} save={save} open={open} marks={marks} numbered={false} />
      <Card title="Disposition the model must carry" testId="what-modelled-stated">
        <div className="sb-rows">
          <Pathways key={`${at("scope.pathways")}|${at("scope.pathways_stated")}`} view={view} save={save} open={open} marks={marks} />
          <Stated key={`n:${view.brief.fields["scope.nonlinearity"]?.at ?? ""}`} path="scope.nonlinearity"
                  label="Nonlinearity stated (saturation, auto-induction)" view={view} save={save} open={open} marks={marks} />
          <Stated key={`e:${view.brief.fields["scope.ehc"]?.at ?? ""}`} path="scope.ehc" label="Enterohepatic recycling stated"
                  view={view} save={save} open={open} marks={marks} />
        </div>
      </Card>
      <BriefList projectId={projectId} group="products" testId="room-products"
                 fields={["name", "role", "dosage_form", "strength", "release"]}
                 title="The products the proposal names"
                 lede="Each product becomes its own formulation." />
      {note && <div className="banner err" role="alert" data-testid="what-modelled-problem">{note}</div>}
      {focus && <SourcePeek projectId={projectId} source={focus} onClose={() => setFocus(null)} />}
    </div>
  );
}
