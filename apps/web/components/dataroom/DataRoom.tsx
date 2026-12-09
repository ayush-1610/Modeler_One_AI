"use client";

// The Data room (plan 2026-11-21 v2 §5, §10; in its groups since plan 2026-11-26 §9): the delivery's way in on top,
// then a rail of the groups' sections, each with its status dot, and the section shown beside it: its one-line finding first, at most three cards, every value with its source
// chip, its data requests at the bottom. The section is kept in the address (`?section=`), so a link opens it. Only the
// PK-Sim inputs section speaks PK-Sim's own names.

import { useQueryClient } from "@tanstack/react-query";
import { usePathname, useSearchParams } from "next/navigation";
import { useEffect, useRef, useState, type ReactNode } from "react";

import { SECTION_AREA, SECTION_STATE, rulesLabel, type Chip, type LayoutGroup, type Room, type Run, type Section } from "@/lib/dataroom";
import { readAgain, useResource } from "@/lib/hooks";

import { ActsContext, PUBLICATION, ROOM, RUN, UPLOADS, useActs } from "./acts";
import { Intake } from "./Intake";
import { StatusStrip } from "./PreSend";
import { GroupedRail, LayoutBody, sectionFor, type RoomStage } from "./layout";
import { Dot, Nothing, SourceProvider } from "./kit";
import { DataNeeds, REQUIREMENTS, needsStatus } from "./DataNeeds";
import { Files, Overview } from "./overview";
import { Requirements } from "./requirements";
import { Clinical, Dissolution, Formulation, Observed, Solubility, Values } from "./science";
import { SLOTS, slotsStatus } from "./SlotMap";
import { SourceDrawer } from "./SourceDrawer";
import { Decisions, Inputs, Plan, Requests } from "./work";

export const OVERVIEW: Section = { id: "overview", title: "Overview", finding: "", status: "ok", computed: "" };

/** One section's cards (the page and the report draw the same). */
export function SectionBody({ id, room, run, projectId, go, withRequests = true, stage = "read" }: {
  id: string; room: Room; run: Run | null; projectId: string; go: (section: string) => void;
  /** The section's own data requests at its end (the report lists them once, in Data requests). */
  withRequests?: boolean;
  /** Where the delivery stands: no file yet, being read, read (slice 5c). */
  stage?: RoomStage;
}): ReactNode {
  const extractSkipped = run?.stages.find((s) => s.id === "extract")?.state === "skipped";
  const why = extractSkipped ? " The extraction step has no AI model set up yet: the admin console sets one." : "";
  const area = SECTION_AREA[id];
  const body = (() => {
    switch (id) {
      case "overview": return <Overview room={room} go={go} stage={stage} />;
      case "files": return <Files room={room} run={run} />;
      case "requirements": return <Requirements room={room} go={go} />;
      case "substance": return <Values values={room.substance} title="Drug substance" empty={`No drug-substance property was found yet.${why}`} />;
      case "adme": return <Values values={room.adme} title="Absorption, distribution, metabolism, elimination" empty={`No ADME fact was found yet.${why}`} />;
      case "formulation": return <Formulation room={room} />;
      case "solubility": return <Solubility room={room} />;
      case "dissolution": return <Dissolution room={room} />;
      case "clinical": return <Clinical room={room} />;
      case "observed": return <Observed room={room} />;
      case "decisions": return <Decisions room={room} />;
      case "requests": return <Requests room={room} />;
      case "plan": return <Plan room={room} />;
      case "inputs": return <Inputs room={room} projectId={projectId} />;
      default: return <Nothing>No such section.</Nothing>;
    }
  })();
  return <>{body}{area && withRequests && <Requests room={room} area={area} />}</>;
}

function Rail({ sections, current, go }: { sections: Section[]; current: string; go: (id: string) => void }) {
  return (
    <>
      <nav className="dr-rail" aria-label="Data room sections" data-testid="dataroom-rail">
        <ul>
          {sections.map((s) => (
            <li key={s.id}>
              <button type="button" className={current === s.id ? "on" : ""} aria-current={current === s.id ? "page" : undefined}
                      onClick={() => go(s.id)} data-testid={`rail-${s.id}`} title={s.id === "overview" ? undefined : `${s.title}: ${SECTION_STATE[s.status]}`}>
                {s.id === "overview" ? <span className="dr-dot-wrap"><span className="dr-dot home" aria-hidden /></span> : <Dot status={s.status} />}
                <span>{s.title}</span>
              </button>
            </li>
          ))}
        </ul>
      </nav>
      <label className="dr-rail-select">
        <span className="sr-only">Section</span>
        <select value={current} onChange={(e) => go(e.target.value)} data-testid="dataroom-section-select">
          {sections.map((s) => <option key={s.id} value={s.id}>{s.title}{s.id === "overview" ? "" : ` · ${SECTION_STATE[s.status]}`}</option>)}
        </select>
      </label>
    </>
  );
}

export function DataRoom({ projectId }: { projectId: string }) {
  const params = { project_id: projectId };
  const client = useQueryClient();
  const here = usePathname();
  const search = useSearchParams();
  const room = useResource(ROOM, params);
  // a running run is read often; a paused one slowly, so the page sees it go on by itself (plan 2026-11-24 §4)
  const run = useResource(RUN, params, { poll: (d) => d.state === "running" || d.state === "paused",
                                         interval: (d) => (d.state === "paused" ? 30_000 : 1500) });
  const uploads = useResource(UPLOADS, params);
  const acts = useActs(projectId);
  const [chip, setChip] = useState<Chip | null>(null);
  const top = useRef<HTMLHeadingElement>(null);

  // the run's end changes the room: read it again once, when the run stops
  const was = useRef<string | null>(null);
  useEffect(() => {
    const state = run.data?.state ?? null;
    if (was.current === "running" && state !== "running") void readAgain(client, [ROOM, PUBLICATION, UPLOADS]);
    was.current = state;
  }, [run.data?.state]); // eslint-disable-line react-hooks/exhaustive-deps
  // while a run reads the delivery, the sections fill in as each file's answers land (each is written whole, by file):
  // the room is read again every 10 s (plan 2026-11-26 §9, slice 5c)
  const reading = run.data?.state === "running";
  useEffect(() => {
    if (!reading) return;
    // not while the tab is hidden: the room is 170 KB and its assembly competes with every page's reads (the audit,
    // 2026-11-28); the run's own poll stops there by itself, and its end reads the room again
    const every = window.setInterval(() => {
      if (document.visibilityState === "visible") void readAgain(client, [ROOM]);
    }, 10_000);
    return () => window.clearInterval(every);
  }, [reading]); // eslint-disable-line react-hooks/exhaustive-deps
  const stage: RoomStage = reading ? "reading" : (room.data?.files.length ?? 0) > 0 ? "read" : "empty";

  const sections = [OVERVIEW, ...(room.data?.sections ?? [])];
  // the page in its groups (plan 2026-11-26 §9, slice 5a) when the API gives its layout; an old address opens the
  // section that now holds it
  const slots = useResource(SLOTS, params);
  // "Model inputs by building block" is drawn from the slot catalog, not placed by the room's layers map: its group closes the rail
  const apiLayout = room.data?.layout ?? [];
  const needs = useResource(REQUIREMENTS, params);
  const needsRows = (needs.data?.matrix as { items?: { applies?: string; status?: string }[] } | undefined)?.items;
  const layout: LayoutGroup[] = apiLayout.length === 0 ? [] : [...apiLayout, {
    id: "needs", title: "Data plan", meaning: "What the question requires, and what is covered", status: needsStatus(needsRows),
    sections: [{ id: "needs", title: "What the applications require", finding: "Which data the project's applications require, who provides each item, and whether it is covered.",
                 holds: "", status: needsStatus(needsRows), count: needsRows?.filter((i) => i.applies !== "no").length ?? 0, parts: ["needs"], values: [],
                 decisions: [], dissolution: [], checks: [], answers: [], legacy: "", ref: "needs" }],
  }, {
    id: "slots", title: "Model inputs by building block", meaning: "Every PK-Sim input, how it is filled today", status: slotsStatus(slots.data),
    sections: [{ id: "slots", title: "Model inputs by building block", finding: "Every PK-Sim input by building block: how it is filled, from where, and what is still empty.",
                 holds: "", status: slotsStatus(slots.data), count: slots.data?.slots.length ?? 1, parts: ["slots"], values: [], decisions: [],
                 dissolution: [], checks: [], answers: [], legacy: "", ref: "slots" },
               // T18c (I8): the simulation settings and the solver per study, a `sim.*` value added here
               { id: "settings", title: "Simulation settings", finding: "PK-Sim's calculation methods and the solver for each study, and a setting you add.",
                 holds: "", status: "ok", count: 1, parts: ["settings"], values: [], decisions: [],
                 dissolution: [], checks: [], answers: [], legacy: "", ref: "settings" }],
  }];
  const grouped = layout.length > 0;
  const asked = search.get("section") ?? "overview";
  const current = grouped ? (asked === "overview" ? "overview" : sectionFor(layout, asked))
    : sections.some((s) => s.id === asked) ? asked : "overview";
  const placed = grouped ? layout.flatMap((g) => g.sections).find((s) => s.id === current) : undefined;
  const go = (asked: string) => {
    // "decision:<id>": the section that holds that decision's card, scrolled to the card (T3-S5: "Confirm the applications
    // in Decisions" opened Clinical Study Design, the old "decisions" address, where no applications card is)
    const decision = asked.startsWith("decision:") ? asked.slice("decision:".length) : null;
    const id = decision === null ? asked
      : grouped ? (layout.flatMap((g) => g.sections).find((s) => s.decisions.includes(decision))?.id ?? "overview") : "decisions";
    const q = new URLSearchParams(search.toString());
    if (id === "overview") q.delete("section"); else q.set("section", id);
    // through the history API, which Next's router follows (useSearchParams), as Inputs and the plan do: the page is the
    // same, so no server render (and its /steps read) is asked for at each click of the rail (the audit, 2026-11-28)
    window.history.replaceState(null, "", `${here}${q.size ? `?${q}` : ""}`);
    // the section is drawn after the address changes: look for the card for a few frames, else focus the section's title
    const land = (tries: number) => {
      const card = decision === null ? null : document.querySelector<HTMLElement>(`[data-testid="decision-${CSS.escape(decision)}"]`);
      if (card) {
        card.scrollIntoView({ block: "start" });
        card.querySelector<HTMLElement>("button, summary")?.focus({ preventScroll: true });
      } else if (decision !== null && tries > 0) window.requestAnimationFrame(() => land(tries - 1));
      else top.current?.focus({ preventScroll: false });
    };
    window.setTimeout(() => land(30), 0);
  };
  const section = placed ? { id: placed.id, title: placed.title, finding: placed.finding, status: placed.status, computed: "" }
    : sections.find((s) => s.id === current) ?? OVERVIEW;
  const finding = current === "overview"
    ? (reading ? "Reading the delivery: each section fills in as its files are read."
      : stage === "empty" ? (room.data?.question_confirmed ? "No file yet: drop the client's delivery above, and Run reads it."
        : room.data?.question?.question ? "No file yet. Confirm the question, then drop the client's delivery above."
          : "No file yet. Write the question below, or drop the client's delivery above: the question is drafted from it.")
        : room.data?.question?.question ? "Where the delivery stands, and what needs you first." : "Start with the question the modelling must answer.")
    : section.finding;

  return (
    <ActsContext.Provider value={acts}>
      <SourceProvider value={setChip}>
        {/* every section shown at once, never faded in as it scrolls into view (a working page, as Inputs) */}
        <div className="dr" data-testid="dataroom" data-no-reveal="">
          <Intake projectId={projectId} run={run.data} files={room.data?.files.length ?? 0} uploads={uploads.data?.uploads.length ?? 0} />
          {room.problem && <div className="banner err" role="alert">{room.problem}</div>}
          <StatusStrip projectId={projectId} />
          {room.data && (
            <div className="dr-layout">
              {grouped ? <GroupedRail layout={layout} current={current} go={go} reading={reading} />
                : <Rail sections={sections} current={current} go={go} />}
              <div className="dr-main" data-testid={`section-${current}`}>
                <header className="dr-head">
                  <h2 ref={top} tabIndex={-1} className="dr-title">{section.title}</h2>
                  {finding && <p className="dr-finding" data-testid="section-finding">{finding}</p>}
                </header>
                {placed ? <LayoutBody section={placed} room={room.data} run={run.data} projectId={projectId} go={go} stage={stage} />
                  : <SectionBody id={current} room={room.data} run={run.data} projectId={projectId} go={go} stage={stage} />}
              </div>
            </div>
          )}
          {!room.data && !room.problem && <p className="muted">Opening the Data room…</p>}
          <p className="dr-foot muted">
            {room.data?.rules && <span>{rulesLabel(room.data.rules)}</span>}
          </p>
        </div>
        {chip && <SourceDrawer projectId={projectId} chip={chip} onClose={() => setChip(null)} />}
      </SourceProvider>
    </ActsContext.Provider>
  );
}
