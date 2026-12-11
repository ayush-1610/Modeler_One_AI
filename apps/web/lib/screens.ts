// The product's three screens (T92, owner 2026-12-11; OJ6(a)): the Data room, the MAP and the Run. The API keeps its four
// steps (`GET /steps`: start, inputs, review, run); the web shows three, Start and the data being one screen, the Data room
// (Start retired into the room, T18c; Inputs into the room's "Sent to PK-Sim" record, T92 option (a)). No step id is
// renamed in the API or in stored records ("relates to" keeps its four keys): this file only maps them to screens.

import type { StepId, StepRow } from "@/lib/pipeline";

export type ScreenId = "dataroom" | "map" | "run";
export const SCREENS: readonly ScreenId[] = ["dataroom", "map", "run"];
export const SCREEN_LABEL: Record<ScreenId, string> = { dataroom: "Data room", map: "MAP", run: "Run" };

/** The screen where each API step is worked on. */
export const SCREEN_OF_STEP: Record<StepId, ScreenId> = { start: "dataroom", inputs: "dataroom", review: "map", run: "run" };
/** The API steps a screen holds, in order. */
export const STEPS_OF_SCREEN: Record<ScreenId, StepId[]> = { dataroom: ["start", "inputs"], map: ["review"], run: ["run"] };

/** "Step 1 of 3 · Data room": a screen's place in the three, for its header. */
export const screenEyebrow = (s: ScreenId) => `Step ${SCREENS.indexOf(s) + 1} of ${SCREENS.length} · ${SCREEN_LABEL[s]}`;

/** A screen's address in a project (the project id as given: encode it before, as `STEP_ROUTES` callers do). */
export function screenHref(projectId: string, s: ScreenId): string {
  return `/projects/${projectId}/${s}`;
}

type State = StepRow["state"];
// a screen holding two steps reads as the one that most asks for attention: a person waits before something runs, a
// running step before one not begun, and a screen is done only when both are
const RANK: Record<State, number> = { needs_you: 0, running: 1, not_started: 2, done: 3 };

export type ScreenRow = { screen: ScreenId; state: State; reasons: string[]; steps: StepRow[] };

/** The three screens with where each stands, from the API's four steps (a step the API did not answer is left out). */
export function screenRows(steps: readonly StepRow[]): ScreenRow[] {
  return SCREENS.map((screen) => {
    const held = STEPS_OF_SCREEN[screen].map((id) => steps.find((s) => s.step === id)).filter((s): s is StepRow => s !== undefined);
    // the Data room is not "done" while Start is done and the data is not begun: the worse of its steps
    const state = held.reduce<State>((worst, s) => (RANK[s.state] < RANK[worst] ? s.state : worst), held.length ? "done" : "not_started");
    return { screen, state, reasons: held.flatMap((s) => s.reasons), steps: held };
  });
}

/** The screen a project page belongs to, from its path below `/projects/{id}` (null: a project utility page). */
export function screenAt(rest: string): ScreenId | null {
  if (rest.startsWith("/dataroom") || rest.startsWith("/inputs") || rest.startsWith("/start") || rest.startsWith("/data-plan")) return "dataroom";
  if (rest.startsWith("/map") || rest.startsWith("/plan")) return "map";
  if (rest.startsWith("/run") || rest.startsWith("/campaigns")) return "run";
  return null;
}
