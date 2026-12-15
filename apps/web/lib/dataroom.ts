// The Data room's words and small helpers (plan 2026-11-21 v2 §6, §10): the status words and their tones, how a source
// chip names its place, numbers as a person reads them, and the products' series colours. The room itself is the API's
// generated model (`DataRoomView`); nothing here computes a science number.

import type { Schema } from "@/lib/api";
import { whenText } from "@/lib/words";

export type Room = Schema<"DataRoomView">;
export type Value = Schema<"Value">;
export type Chip = Schema<"Chip">;
export type Status = Value["status"];
export type Section = Schema<"Section">;
export type Study = Schema<"RoomStudy">;
export type Dissolution = Schema<"DissolutionView">;
export type Decision = Schema<"RoomDecision">;
export type DataRequest = Schema<"DataRequest">;
export type InputRow = Schema<"InputRow">;
export type FileView = Schema<"FileView">;
export type Problem = Schema<"Problem">;
export type Run = Schema<"RoomRun">;
export type Requirements = Schema<"Requirements">;
export type RequirementItem = Schema<"RequirementItem">;
export type Publication = Schema<"RoomPublication">;
export type LayoutGroup = Schema<"LayoutGroup">;
export type LayoutSection = Schema<"LayoutSection">;
export type BeResult = Schema<"BeResult">;
export type DoseCard = Schema<"DoseCard">;
export type NeedItem = Schema<"NeedItem">;
/** The question card with every field filled (the contract leaves a field with a default optional). */
export type QuestionCard = Required<Schema<"QuestionCard">>;

/** What a run paused for want of a working model (`no_model`) waits for, by the failure's kind the pause carries
 *  (`pause.kind`; the review of plan 2026-11-28-one-journey P21): a refused key at Admin → Keys, a spent account at its
 *  provider, the model (one not served, a request refused as it is set up) at Admin → Models. */
export function setupWaitsFor(kind: string | null | undefined): string {
  if (kind === "key") return "Continues once its key is fixed (Admin → Keys), or when you resume it.";
  if (kind === "quota") {
    // raised in the provider's own console, which this server does not hear of: a person resumes it then
    return "Resume it once its provider's spend limit is raised or credit added, or choose another model (Admin → "
      + "Models).";
  }
  return "Continues once its model is set up (Admin → Models), or when you resume it.";
}

export function fullCard(card: Schema<"QuestionCard">): QuestionCard {
  return { question: card.question, regulator: card.regulator ?? "", approach: card.approach ?? "",
           context_of_use: card.context_of_use ?? "", products: card.products ?? [], checklist: card.checklist ?? [],
           quotes: card.quotes ?? [] };
}

/** The status words of plan §6, each with its tone (a class) and its meaning (a hover title). */
export const STATUS: Record<Status, { word: string; means: string }> = {
  verified: { word: "Verified", means: "two independent sources agree, or our recomputation reproduces the client's number" },
  sponsor: { word: "Sponsor data", means: "from the client's own reports or data, one source" },
  literature: { word: "Literature", means: "from a publication, a label or a database" },
  calculated: { word: "Calculated", means: "computed by the platform from verified inputs; the rule is shown" },
  entered: { word: "Entered", means: "entered by a person, with a reason" },
  conflict: { word: "Conflict", means: "sources disagree beyond tolerance; both are shown" },
  missing: { word: "Missing", means: "needed and not found; a data request exists" },
};

// the four status words of Inputs where they fit (decision G1-1: Inputs' rules apply to both pages; the console
// redesign, slice 4a): a section in order is Done, one with something to check is To confirm, one that lacks data is
// Missing; a section with nothing delivered yet keeps its own words, as it is no task yet
export const SECTION_STATE: Record<Section["status"], string> = {
  ok: "Done", attention: "To confirm", missing: "Missing", empty: "Nothing yet",
};

/** The sections of the read-everything room that no PK-Sim input takes (UX-03, the owner's approval of 2026-12-10;
 *  slot-first decision 2: facts no slot takes stay in the pool, as context for the MAP, with no screen of their own):
 *  Formulation Differences (Q1/Q2), Solid-State and Particle Characterization, Study Conduct and Deviations (its "who is
 *  out" is Clinical Study Design's subject flow), Other Delivered Facts, and Label and Literature PK (its values are the
 *  slot map's ADME rows). Every file stays read, kept and cited in Source Records. */
export const POOL_ONLY = new Set(["supporting/formulation_differences", "supporting/solid_state", "supporting/conduct",
                                  "supporting/literature", "supporting/other_context"]);

/** The API's groups as the page shows them: without the pool-only sections (a group left with none goes too). */
export function shownLayout(api: readonly LayoutGroup[]): LayoutGroup[] {
  return api.map((g) => ({ ...g, sections: g.sections.filter((s) => !POOL_ONLY.has(s.ref)) })).filter((g) => g.sections.length > 0);
}

/** The room's rail, slot-first (T92, Screen 1 of the three; client-side, no API change): the question and the model risk,
 *  then what PK-Sim needs by building block with the slot map as its spine, the evidence and its sources, the send, and
 *  the record of what was sent. Every section keeps its `?section=` id and its old ids (`answers`). */
export const ROOM_GROUPS: readonly { id: string; title: string; meaning: string; sections: readonly string[] }[] = [
  { id: "question", title: "Question and model risk", meaning: "What the modelling must answer, its model risk and what the applications require",
    sections: ["question", "needs"] },
  { id: "pksim", title: "What PK-Sim needs", meaning: "Every PK-Sim input by building block: its state, value and source",
    sections: ["slots", "substance", "products", "release", "design", "observed", "settings"] },
  { id: "evidence", title: "Evidence and sources", meaning: "Supporting evidence, the client's files and the data requests",
    sections: ["other_dissolution", "other_analytes", "files", "requests"] },
  { id: "send", title: "Send to PK-Sim", meaning: "What still keeps the data from PK-Sim, and the signed send", sections: ["scenarios"] },
  { id: "sent", title: "Sent to PK-Sim", meaning: "What was sent, and every correction after the send", sections: ["sent"] },
];
/** The group a section the plan does not name goes to (a section the API adds later is never lost). */
const OTHER_GROUP = "evidence";

/** The sections of "What PK-Sim needs", titled by the building block they fill (the rail and the section's heading); the
 *  others keep the API's title. */
export const SECTION_TITLE: Record<string, string> = {
  slots: "Every input, by building block", substance: "Compound", products: "Formulation: the products",
  release: "Formulation: the release", design: "Administration, individuals and events", observed: "Observed data",
  settings: "Simulation settings", scenarios: "Scenarios and the send",
};
export const sectionTitle = (s: Pick<LayoutSection, "id" | "title">) => SECTION_TITLE[s.id] ?? s.title;

const WORST: readonly LayoutSection["status"][] = ["missing", "attention", "ok"];
/** A group's dot: the worst of its sections' (empty when every one is). */
function groupStatus(sections: readonly LayoutSection[]): LayoutGroup["status"] {
  return WORST.find((w) => sections.some((s) => s.status === w)) ?? "empty";
}

/** The rail in the room's groups: the API's sections (pool-only left out) and the page's own (`added`: the data plan, the
 *  slot map, the simulation settings, the record), placed by `ROOM_GROUPS`; "Sent to PK-Sim" only when `sent` (decision
 *  D1: Inputs is reachable today). A group with no section is not drawn. */
export function roomLayout(api: readonly LayoutGroup[], added: readonly LayoutSection[], sent: boolean): LayoutGroup[] {
  const all = [...shownLayout(api).flatMap((g) => g.sections), ...added].filter((s) => sent || s.id !== "sent")
    .map((s) => ({ ...s, title: sectionTitle(s) }));
  const placed = new Set(ROOM_GROUPS.flatMap((g) => g.sections));
  return ROOM_GROUPS.map((g) => {
    const sections = g.sections.map((id) => all.find((s) => s.id === id)).filter((s): s is LayoutSection => s !== undefined)
      .concat(g.id === OTHER_GROUP ? all.filter((s) => !placed.has(s.id)) : []);
    return { id: g.id, title: g.title, meaning: g.meaning, status: groupStatus(sections), sections };
  }).filter((g) => g.sections.length > 0);
}

/** A section the page adds to the API's (its parts drawn by the page, not placed by the room's layers map). */
export function pageSection(id: string, title: string, finding: string, status: LayoutSection["status"], count: number): LayoutSection {
  return { id, title, finding, holds: "", status, count, parts: [id], values: [], decisions: [], dissolution: [], checks: [],
           answers: [], legacy: "", ref: id };
}

export const AREA: Record<DataRequest["area"], string> = {
  A: "Formulation and manufacturing", B: "In vitro", C: "Drug substance and disposition", D: "Clinical",
};

export const BLOCK: Record<InputRow["block"], string> = {
  compound: "Compound", formulation: "Formulation", individual: "Individual and population", protocol: "Protocol",
  event: "Events", observed: "Observed data", target: "Evaluation targets",
};

export const PURPOSE: Record<string, string> = { used: "Used", context: "Context", not_needed: "Not needed" };

export const REQUEST_STATUS: Record<DataRequest["status"], string> = { open: "Open", not_needed: "Not needed", answered: "Answered" };

export const METRIC: Record<string, string> = { cmax: "Cmax", tmax: "Tmax", auc_t: "AUC0–t", auc_inf: "AUC0–∞" };
export const STATISTIC: Record<string, string> = {
  geometric_mean: "geometric mean", arithmetic_mean: "arithmetic mean", median: "median",
};

// a fact's field as the room's tables name it (the engine keeps the agents' vocabulary, which describes rather than names)
const PROPERTY: Record<string, string> = {
  "substance.mw": "Molecular weight", "substance.salt": "Salt form", "substance.dose_basis": "Dose basis", "substance.pka": "pKa",
  "substance.logp": "log P", "substance.logd": "log D", "substance.solubility": "Solubility", "substance.particle_size": "Particle size",
  "substance.solid_form": "Solid form", "substance.melting_point": "Melting point", "substance.permeability": "Permeability",
  "substance.bcs": "BCS class", "adme.fu": "Protein binding", "adme.bp_ratio": "Blood-to-plasma ratio",
  "adme.vd": "Volume of distribution", "adme.cl": "Clearance", "adme.bioavailability": "Absolute bioavailability",
  "adme.tmax": "Tmax", "adme.half_life": "Half-life", "adme.metabolism": "Metabolism", "adme.excretion": "Excretion",
  "adme.food_effect": "Food effect", "adme.ddi": "Interactions", "adme.transporters": "Transporters",
  "product.name": "Product", "product.role": "Role", "product.strength": "Strength", "product.dosage_form": "Dosage form",
  "product.release": "Release", "product.manufacturer": "Manufacturer", "product.batch": "Batch", "product.coating": "Coating",
  "product.core_weight": "Core weight", "product.composition_change": "What changed", "batch.use": "Batch use",
  "batch.api_batch": "Drug-substance batch", "study.id": "Study", "study.title": "Title", "study.design": "Design",
  "study.blinding": "Blinding", "study.n_planned": "Subjects planned", "study.n_dosed": "Subjects dosed",
  "study.n_completed": "Subjects completed", "study.completed_subjects": "Completed (as listed)",
  "study.statistical_set": "Statistical set (as listed)", "study.excluded_subjects": "Withdrawn or excluded",
  "study.population": "Population", "study.sex": "Sex", "study.ethnicity": "Ethnicity", "study.age": "Age", "study.weight": "Weight",
  "study.height": "Height", "study.bmi": "BMI", "study.dose": "Dose", "study.route": "Route", "study.regimen": "Regimen",
  "study.fasting": "Fasting", "study.fed": "Fed", "study.meal_times": "Meals after the dose", "study.meal_composition": "Meal",
  "study.water": "Water with the dose", "study.comedication": "Co-medication", "study.washout": "Washout",
  "study.sampling_times": "Sampling times", "study.analyte": "Analyte", "study.matrix": "Matrix", "study.lloq": "LLOQ",
  "study.bioanalytical_method": "Bioanalysis", "study.be_result": "Bioequivalence result", "study.dates": "Dosing dates",
};

const capital = (text: string) => (text ? text[0].toUpperCase() + text.slice(1) : text);

/** A value's property as a table names it. */
export function propertyOf(v: Value): string {
  const field = v.key.split("[")[0];
  return PROPERTY[field] ?? capital(v.label);
}

/** The file's own name (the last part of its path in the delivery). */
export const baseName = (path: string) => path.split("/").pop() ?? path;

/** Where a chip points, short: "p. 3, line 12", "C2", "line 4". */
export function placeOf(chip: Chip): string {
  const page = /^p(\d+)$/.exec(chip.part);
  if (page) return `p. ${page[1]}, line ${chip.line}`;
  if (chip.part.startsWith("sheet:")) return chip.ref || `line ${chip.line}`;
  return `line ${chip.line}`;
}

type RoomFile = { pages: readonly { page: number }[]; parts: readonly string[] };
type RoomLine = { number: number; cells: readonly { text: string; ref: string }[] };

/** The part of a delivered file a recorded place names ("p1 line 10", "body line 3", "Summary!C4", "N3"), else the
 *  page cited, else the file's first part: a place written with no sheet is in a file that has one. */
export function partOfPlace(locator: string | null | undefined, page: number | null | undefined, file: RoomFile): string | null {
  const at = (locator ?? "").trim();
  const cited = /^p(\d+)\b/.exec(at)?.[1] ?? (page ? String(page) : null);
  if (cited && file.pages.some((p) => p.page === Number(cited))) return `p${cited}`;
  const sheet = /^(.+)![^!]+$/.exec(at)?.[1];
  if (sheet && file.parts.includes(`sheet:${sheet}`)) return `sheet:${sheet}`;
  return file.parts[0] ?? (file.pages[0] ? `p${file.pages[0].page}` : null);
}

const plainText = (text: string) => text.replace(/\s+/g, " ").trim().toLowerCase();

/** The line, and the cell when one is named, a recorded place or its quote is on; null when neither is found there. */
export function lineOfPlace(locator: string | null | undefined, quote: string | null | undefined,
                            lines: readonly RoomLine[]): { line: number; cell: number | null } | null {
  const at = (locator ?? "").trim();
  const said = /\bline (\d+)$/.exec(at)?.[1];
  if (said && lines.some((l) => l.number === Number(said))) return { line: Number(said), cell: null };
  const ref = /(?:^|!)([A-Z]{1,3}\d+)$/.exec(at)?.[1];
  for (const l of ref ? lines : []) {
    const i = l.cells.findIndex((c) => c.ref === ref);
    if (i >= 0) return { line: l.number, cell: i + 1 };
  }
  const row = /!(\d+)$/.exec(at)?.[1];
  const onRow = row ? lines.find((l) => l.cells.some((c) => c.ref.replace(/^[A-Z]+/, "") === row)) : undefined;
  if (onRow) return { line: onRow.number, cell: null };
  const words = plainText(quote ?? "");
  if (!words) return null;
  const text = (l: RoomLine) => plainText(l.cells.map((c) => c.text).join(" "));
  // the whole quote on one line, else the line a longer quote starts on
  const found = lines.find((l) => text(l).includes(words)) ?? lines.find((l) => text(l).length > 12 && words.startsWith(text(l)));
  return found ? { line: found.number, cell: null } : null;
}

/** A chip as a person reads it: the file's name and the place. */
export const chipLabel = (chip: Chip) => `${baseName(chip.file)} · ${placeOf(chip)}`;

/** A chip written out in full, for paper (plan §5 step 8: chips cannot be clicked there). */
export function chipText(chip: Chip): string {
  const sheet = chip.part.startsWith("sheet:") ? ` (sheet ${chip.part.slice(6)})` : "";
  return `${baseName(chip.file)}${sheet} · ${placeOf(chip)}`;
}

/** The rules' label as a person reads it: "Data room rules 0.1 (UNVERIFIED)", with their fingerprint when `full`. */
export function rulesLabel(rules: string, full = false): string {
  const [label, sha] = rules.split(" sha256:");
  const named = label.replace(/^dataroom_rules/, "Data room rules");
  return full && sha ? `${named} · sha256 ${sha}` : named;
}

/** A number as a person reads it: four significant figures at most, no trailing zeros. */
export function num(x: number | null | undefined, digits = 4): string {
  if (x === null || x === undefined || !Number.isFinite(x)) return "—";
  if (Number.isInteger(x) && Math.abs(x) < 1e6) return String(x);
  const abs = Math.abs(x);
  const text = abs >= 1e5 || abs < 1e-3 ? x.toExponential(2) : String(Number(x.toPrecision(digits)));
  return text;
}

/** A value with its unit. */
export function valueText(value: number | string | null | undefined, unit?: string | null): string {
  if (value === null || value === undefined || value === "") return "—";
  const v = typeof value === "number" ? num(value) : value;
  return unit ? `${v} ${unit}` : v;
}

/** The series colour of a product's role (plan §10: reference indigo, test teal, reformulated magenta). */
export function roleColour(role: string | null | undefined): string {
  if (role === "reference") return "var(--series-ref)";
  if (role === "test" || role === "original") return "var(--series-test)";
  if (role === "reformulated") return "var(--series-reform)";
  return "var(--ink-dim)";
}

/** A role's colour as a hex value (for the charts, which do not read CSS variables). */
export function roleHex(role: string | null | undefined): string {
  // the console's chart colours (app/styles/tokens.css --c-chart-1..3, validated together; the Graphite look, D-I4), as
  // hex because Plotly takes no CSS variable: the reference blue, the test orange, the reformulated teal
  if (role === "reference") return "#2563EB";
  if (role === "test" || role === "original") return "#EA580C";
  if (role === "reformulated") return "#0D9488";
  return "#6B6B74";
}

/** A product's role on the question card ("" when the card does not name it). */
export function roleOf(room: Room, product: string): string {
  return room.question?.products?.find((p) => p.name === product)?.role ?? "";
}

/** A moment as every screen shows it ("22 Nov 2026, 09:14 UTC"; PD-03: the room showed the browser's own zone, unsaid). */
export const when = (iso: string | null | undefined) => whenText(iso);

/** The numbers written in a text ("4 h and 10 h" → 4, 10): where a meal is marked on a chart. */
export const numbersIn = (text: string) => (text.match(/\d+(?:\.\d+)?/g) ?? []).map(Number);
