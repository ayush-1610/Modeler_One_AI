"use client";

// Where Inputs' workspace is drawn (T92, owner 2026-12-11, option (a)): on its own page (`/inputs`), or inside the Data
// room's "Sent to PK-Sim" record (`/dataroom?section=sent`), where the room holds the page frame and the record holds
// Inputs' after-send parts as they are. The components read it only where the two differ: the address the workspace
// writes (the room keeps its `?section=`), the pre-send duplicates the room already holds (one line pointing there), and
// whether the person may change the project here (the record draws no write control for a person who may not).

import { useSearchParams } from "next/navigation";
import { createContext, createElement, Fragment, useContext, type DragEvent, type ReactNode } from "react";

import { areaQuery } from "@/lib/inputsWork";
import { screenHref } from "@/lib/screens";

export type Within = "page" | "room";
export const WithinContext = createContext<Within>("page");
/** Where the workspace is drawn: its own page unless the room's record says so. */
export const useWithin = () => useContext(WithinContext);

export { areaQuery };

/** A link to another area of the workspace, relative to the page it is drawn on (`?tab=…`; in the room `?section=sent&tab=…`). */
export function useAreaHref(): (query: string) => string {
  const within = useWithin();
  const search = useSearchParams();
  return (query) => `?${areaQuery(within, search.toString(), query)}`;
}

/** A section of the project's Data room, where a pre-send part of Inputs is held now (T92: one place per function). */
export const roomHref = (projectId: string, section: string) =>
  `${screenHref(encodeURIComponent(projectId), "dataroom")}?section=${encodeURIComponent(section)}`;

/** Whether the person may change the project where the workspace is drawn. Inputs' own page draws every control and the
 *  API refuses what the person may not do (as before T92); in the room's record, a person who may not change the project
 *  (`useAbilities(…).change === false`) sees the same controls held, disabled, as the room's own (UX-09), and the API
 *  still refuses whatever is sent. */
export const WriteContext = createContext<boolean>(true);
export const useMayWrite = () => useContext(WriteContext);

// a file dropped on a held control is not taken (as `ReadOnlyControls` does)
const refuseDrag = (e: DragEvent) => { e.preventDefault(); e.stopPropagation(); e.dataTransfer.dropEffect = "none"; };

/** Write controls held for a reader in the room's record: drawn, disabled together, as the room's own read-only cue does
 *  (UX-09, the same fieldset as `ReadOnlyControls`), keyed to `useMayWrite` so Inputs' own page is unchanged. Nothing is
 *  added to the page when not held. */
export function Held({ held, children }: { held: boolean; children: ReactNode }) {
  return held ? createElement("fieldset", { disabled: true, style: { display: "contents" }, "data-read-only": "",
                                            onDragOverCapture: refuseDrag, onDropCapture: refuseDrag }, children)
    : createElement(Fragment, null, children);
}
