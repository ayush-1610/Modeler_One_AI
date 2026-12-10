"use client";

// What the modeler changes in the Data room, each through its typed route (lib/api.ts). Every change answers the room
// as it now is, which is written into the page's cache (`After.write`), so nothing is read again for it; the "Send to
// the model" plan is read again, since any change may unblock it.

import { useQueryClient } from "@tanstack/react-query";
import { createContext, useContext } from "react";

import { send, type Schema } from "@/lib/api";
import type { Room } from "@/lib/dataroom";
import { put, useMutation, type After } from "@/lib/hooks";

export const ROOM = "/api/v1/projects/{project_id}/dataroom" as const;
export const RUN = "/api/v1/projects/{project_id}/dataroom/run" as const;
export const RESUME = "/api/v1/projects/{project_id}/dataroom/run:resume" as const;
export const ESTIMATE = "/api/v1/projects/{project_id}/dataroom/run/estimate" as const;
export const UPLOADS = "/api/v1/projects/{project_id}/dataroom/uploads" as const;
export const PUBLICATION = "/api/v1/projects/{project_id}/dataroom/publication" as const;

type Outcome = { problem: string | null };

export type Acts = {
  projectId: string;
  busy: boolean;
  question: (card: Schema<"QuestionCard">, confirmed: boolean, reason?: string) => Promise<Outcome>;
  decide: (id: string, chosen: string, reason: string) => Promise<Outcome>;
  settle: (decision: string, take: "apply" | "room" | "start", path: string, seen: string, value: string) => Promise<Outcome>;
  enter: (key: string, label: string, value: number | string, unit: string, reason: string) => Promise<Outcome>;
  withdraw: (key: string, reason: string) => Promise<Outcome>;
  /** A subject left out of a study's analysis by hand (T68), with the period, why and where it is written. */
  exclude: (study: string, subject: string, period: string, reason: string, source: string) => Promise<Outcome>;
  request: (id: string, change: { wording?: string; status?: Schema<"DataRequest">["status"] }) => Promise<Outcome>;
};

export function useActs(projectId: string): Acts {
  const { run, busy } = useMutation();
  const client = useQueryClient();
  const params = { project_id: projectId };
  const after: After<Room> = { write: (data, c) => put(c, [ROOM, params, {}], data), reads: [PUBLICATION] };
  // a decision or a click on a brief item changes Start's fields and the steps' status as well
  const afterDecision: After<Room> = {
    ...after, reads: [PUBLICATION, "/api/v1/projects/{project_id}/brief", "/api/v1/projects/{project_id}/steps"],
  };
  return {
    projectId,
    busy,
    question: (card, confirmed, reason = "") =>
      // a confirmed card drafts the brief from the room (the brief's fields and the steps change: UX-25, S7b's button)
      run(() => send("put", "/api/v1/projects/{project_id}/dataroom/question", params, { card, confirmed, reason }), afterDecision),
    decide: (id, chosen, reason) =>
      run(() => send("post", "/api/v1/projects/{project_id}/dataroom/decisions/{decision_id}", { ...params, decision_id: id },
                     { chosen, reason }), afterDecision),
    settle: async (decision, take, path, seen, value) => {
      const got = await run(() => send("post", "/api/v1/projects/{project_id}/dataroom/settle", params, { decision, take, path, seen, value }), afterDecision);
      // the item changed since it was shown (or was settled since to another value than this click asks for): read the
      // room again, so the list shows what is true now
      if (got.problem) await client.invalidateQueries({ queryKey: [ROOM, params] });
      return { problem: got.problem };
    },
    enter: (key, label, value, unit, reason) =>
      run(() => send("post", "/api/v1/projects/{project_id}/dataroom/entered", params, { key, label, value, unit, reason }), after),
    withdraw: (key, reason) =>
      run(() => send("post", "/api/v1/projects/{project_id}/dataroom/entered/withdraw", params, { key, reason }), after),
    exclude: (study, subject, period, reason, source) =>
      run(() => send("post", "/api/v1/projects/{project_id}/dataroom/studies/{study_id}/exclusions",
                     { ...params, study_id: study }, { subject, period, reason, source }), after),
    request: (id, change) =>
      run(() => send("patch", "/api/v1/projects/{project_id}/dataroom/requests/{request_id}", { ...params, request_id: id },
                     { wording: change.wording ?? null, status: change.status ?? null }), after),
  };
}

export const ActsContext = createContext<Acts | null>(null);
/** The room's changes (none on paper: the report changes nothing). */
export const useRoomActs = () => useContext(ActsContext);
