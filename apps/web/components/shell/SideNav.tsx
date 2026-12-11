"use client";

// The console's sidebar (design-review/PRODUCT_SITEMAP.md §1–§4; the Graphite layout, design-review/DECISIONS.md D-I4
// choice 3): fixed and always open on a desktop, a menu below 1024 px, never opened by hover. On top, always: the
// product's mark to Home, Start from proposal, Search (⌘K) and the main links with Your work's count. Under them, from
// the address: the portfolio's, a project's (its four steps with where each stands, its records, Add data; a
// campaign's page shows its project's, R18) or the platform administration's. Help, then the person, at the foot.
//
// Links only the pages that exist (docs/plans/2026-11-23-console-redesign-implementation.md): Home, Your work, Projects,
// Campaigns and Help since slice 2; the project Overview, Compounds and Members since slice 3 (Settings came with the
// sign-in work, 2026-11-24); Agent activity since slice 7.

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState } from "react";
import { createPortal } from "react-dom";

import { Logo } from "@/components/Nav";
import { RiskBadge } from "@/components/kit/Badge";
import { Icon, type IconName } from "@/components/kit/icons";
import { AddData, stepOf } from "@/components/library/AddData";
import { useWorkCount } from "@/components/portfolio/useWork";
import { Account } from "@/components/shell/Account";
import { useCampaignProject } from "@/components/shell/Breadcrumbs";
import { Search } from "@/components/shell/Search";
import { useResource } from "@/lib/hooks";
import { STEP_ROUTES, type StepRow } from "@/lib/pipeline";
import { plain } from "@/lib/plain";
import { listedRisk } from "@/lib/portfolio";
import { SCREEN_LABEL, SCREENS, screenAt, screenRows, type ScreenId, type ScreenRow } from "@/lib/screens";
import type { Project } from "@/lib/types";
import { stepReason } from "@/lib/words";

type Item = { href: string; label: string; icon?: IconName; active: boolean; testId?: string; sub?: boolean };

function NavItem({ it }: { it: Item }) {
  return (
    <li>
      <Link href={it.href} className={`sn-item${it.sub ? " sub" : ""}`} aria-current={it.active ? "page" : undefined} data-testid={it.testId}
            prefetch={false}>
        <span className="sn-icon" aria-hidden>{it.icon && <Icon name={it.icon} />}</span>
        <span className="sn-text">{it.label}</span>
      </Link>
    </li>
  );
}

function Group({ label, testId, children }: { label: string; testId?: string; children: React.ReactNode }) {
  return (
    <nav className="sn-group" aria-label={label} data-testid={testId}>
      <span className="sn-heading">{label}</span>
      <ul>{children}</ul>
    </nav>
  );
}

/** Always on top: Start from proposal (the product's one primary action), Search, and the main links; Your work with
 *  the count of what waits on this person (Gate 3: the count where the person looks first). */
function MainNav({ path }: { path: string }) {
  const work = useWorkCount();
  const starting = path.startsWith("/projects/start");
  return (
    <nav className="sn-group sn-main" aria-label="Main">
      <Link href="/projects/start" prefetch={false} className="sn-new" aria-current={starting ? "page" : undefined} data-testid="nav-start">
        <Icon name="plus" /><span>Start from proposal</span>
      </Link>
      <Search />
      <ul>
        <NavItem it={{ href: "/", label: "Home", icon: "home", active: path === "/", testId: "nav-home" }} />
        <li>
          <Link href="/work" className="sn-item" aria-current={path.startsWith("/work") ? "page" : undefined} data-testid="top-work" prefetch={false}
                aria-label={work ? `Your work, ${work} waiting` : "Your work"}>
            <span className="sn-icon" aria-hidden><Icon name="checkc" /></span>
            <span className="sn-text">Your work</span>
            {work !== null && work > 0 && <span className="sn-count" aria-hidden>{work}</span>}
          </Link>
        </li>
        <NavItem it={{ href: "/projects", label: "Projects", icon: "folder", active: path === "/projects", testId: "nav-projects" }} />
        <NavItem it={{ href: "/campaigns", label: "Campaigns", icon: "pipeline", active: path.startsWith("/campaigns"), testId: "nav-campaigns" }} />
      </ul>
    </nav>
  );
}

/** The portfolio's own part: the platform's console, for its owner alone. */
function PortfolioNav({ admin }: { admin: boolean }) {
  if (!admin) return null;
  return (
    <Group label="Platform" testId="nav-platform">
      <NavItem it={{ href: "/admin", label: "Admin console", icon: "shield", active: false, testId: "nav-admin" }} />
    </Group>
  );
}

const STATE_ICON: Record<StepRow["state"], IconName> = { done: "checkc", needs_you: "alert", running: "half", not_started: "dotc" };
const STATE_WORD: Record<StepRow["state"], string> = { done: "done", needs_you: "needs you", running: "running", not_started: "not started" };
const label = (s: ScreenId) => `${SCREENS.indexOf(s) + 1} · ${SCREEN_LABEL[s]}`;
/** A step's reasons as a person reads them: a check by its words, with no internal reference (UX-03 ST-36; lib/plain.ts). */
const said = (s: StepRow) => s.reasons.map((r) => plain(stepReason(r, s.formulation)));
/** Where a screen is worked on today (T92: the MAP and Run screens keep their old addresses until their redirects switch). */
const screenLink = (base: string, projectId: string, s: ScreenId) =>
  s === "dataroom" ? `${base}/dataroom` : STEP_ROUTES[s === "map" ? "review" : "run"](encodeURIComponent(projectId));

/** The project's three screens (T92, OJ6(a)): Data room, MAP, Run, each with where it stands from the API's four steps
 *  (`GET /steps`; the Data room holds Start and the data, `lib/screens.ts`). Until Start is done, a screen after the room
 *  that has not begun cannot be opened from here (page review 1), and says why on hover. */
function StepsNav({ projectId, path }: { projectId: string; path: string }) {
  const base = `/projects/${encodeURIComponent(projectId)}`;
  const steps = useResource("/api/v1/projects/{project_id}/steps", { project_id: projectId }, { select: (d) => d.steps });
  const known = steps.data !== null;
  const rows: ScreenRow[] = known ? screenRows(steps.data!) : SCREENS.map((screen) => ({ screen, state: "not_started", reasons: [], steps: [] }));
  const current = screenAt(path.slice(base.length));
  const start = steps.data?.find((s) => s.step === "start");
  const locked = known && start !== undefined && start.state !== "done";
  return (
    <nav className="sn-group" aria-label="Project steps" data-testid="stepper">
      <span className="sn-heading">Workflow</span>
      <ol>
        {rows.map((r) => {
          // Start's lock is on sending to the model (D4; plan 2026-11-27-one-way-in step 5): the Data room is open before
          // Start is done; the MAP and Run wait for it
          const shut = locked && r.screen !== "dataroom" && r.state === "not_started" && current !== r.screen;
          const title = r.steps.some((s) => s.reasons.length) ? r.steps.flatMap(said).join("\n") : `${label(r.screen)}: ${STATE_WORD[r.state]}`;
          const icon = known ? <span className={`sn-icon state-${r.state}`} role="img" aria-label={STATE_WORD[r.state]}><Icon name={STATE_ICON[r.state]} /></span>
            : <span className="sn-icon" aria-hidden />;
          return (
            <li key={r.screen} className={`sn-step ${r.state}`}>
              {/* the screen's own row carries its id and state (as the step bar's did) */}
              <div data-testid={`step-${r.screen}`} data-state={known ? r.state : undefined}>
              {shut ? (
                <span className="sn-item locked" aria-disabled="true" data-testid={`step-${r.screen}-locked`} title={`Finish the question first: ${said(start!).join("; ")}`}>
                  <span className="sn-icon" aria-hidden><Icon name="lock" /></span>
                  <span className="sn-text">{label(r.screen)}<span className="sn-state">after the question</span></span>
                </span>
              ) : (
                <Link href={screenLink(base, projectId, r.screen)} prefetch={false} className="sn-item" title={title} data-testid={`nav-${r.screen}`}
                      aria-current={current === r.screen && !path.startsWith(`${base}/inputs`) ? "page" : undefined}>
                  {icon}<span className="sn-text">{label(r.screen)}</span>
                </Link>
              )}
              </div>
              {/* Inputs is the Data room's "Sent to PK-Sim" record (T92 option (a)); its own page stays until that record
                  holds it, under the room */}
              {r.screen === "dataroom" && (
                <ul>
                  <NavItem it={{ href: `${base}/inputs`, label: "Inputs", active: path.startsWith(`${base}/inputs`), testId: "nav-inputs", sub: true }} />
                </ul>
              )}
            </li>
          );
        })}
      </ol>
    </nav>
  );
}

/** The project's owner, the model risk a person rated, and whether it is exploratory, under its name on every project
 *  page (T92: they were the retired Overview's header, OV-01..OV-03). From the project list Your work's count already
 *  reads (`?with=steps,owner`, one cached read): the owner's name, `listedRisk` (never the assumed "medium"), and
 *  `exploratory` (an exploratory project may sign TEST ONLY verdicts, UX-05). Nothing until the list answers. */
function ProjectFacts({ projectId }: { projectId: string }) {
  const p = useResource("/api/v1/projects", {}, { query: { with: "steps,owner" },
                                                  select: (d) => (d.projects as Project[]).find((x) => x.id === projectId) ?? null }).data;
  if (!p) return null;
  return (
    <span className="sn-facts" data-testid="project-facts">
      {p.owner_name && <span data-testid="project-owner">Owned by {p.owner_name}</span>}
      <span className="sn-facts-chips">
        <span data-testid="project-risk" title="ICH M15 model risk, as a person rated it"><RiskBadge rating={listedRisk(p)} /></span>
        {p.exploratory && <span className="chip medium" data-testid="project-exploratory"
                                 title="Exploratory: its S4/S5 verdicts may rest on test data and stay labelled TEST ONLY">Exploratory</span>}
      </span>
    </span>
  );
}

function ProjectNav({ projectId, path }: { projectId: string; path: string }) {
  const base = `/projects/${encodeURIComponent(projectId)}`;
  const name = useResource("/api/v1/projects/{project_id}", { project_id: projectId }, { select: (d) => d.name }).data;
  const [adding, setAdding] = useState(false);
  return (
    <div className="sn-group" data-testid="nav-project">
      <div className="sn-project"><span className="sn-heading">Project</span><strong>{name ?? projectId}</strong>
        <ProjectFacts projectId={projectId} /></div>
      {/* "Add data" opens a card over the page, at any step (the document library plan) */}
      <button type="button" className="sn-action" data-testid="nav-add-data" onClick={() => setAdding(true)}>
        <span className="sn-icon" aria-hidden><Icon name="plus" /></span><span className="sn-text">Add data</span>
      </button>
      <ul className="sn-top">
        <NavItem it={{ href: base, label: "Overview", icon: "home", active: path === base || path === `${base}/`, testId: "nav-overview" }} />
      </ul>
      <StepsNav projectId={projectId} path={path} />
      <Group label="Records">
        <NavItem it={{ href: `${base}/compounds`, label: "Compounds", icon: "box", active: path.startsWith(`${base}/compounds`), testId: "nav-compounds" }} />
        <NavItem it={{ href: `${base}/library`, label: "Documents", icon: "doc", active: path.startsWith(`${base}/library`), testId: "nav-library" }} />
        <NavItem it={{ href: `${base}/history`, label: "History", icon: "clock", active: path.startsWith(`${base}/history`), testId: "nav-history" }} />
        <NavItem it={{ href: `${base}/agent-activity`, label: "Agent activity", icon: "cpu", active: path.startsWith(`${base}/agent-activity`),
                       testId: "nav-agent-activity" }} />
      </Group>
      {/* the sitemap's PROJECT group: who owns it and who it is shared with (2026-11-24) */}
      <Group label="Project">
        <NavItem it={{ href: `${base}/members`, label: "Members", icon: "users", active: path.startsWith(`${base}/members`), testId: "nav-members" }} />
        <NavItem it={{ href: `${base}/settings`, label: "Settings", icon: "sliders", active: path.startsWith(`${base}/settings`), testId: "nav-settings" }} />
      </Group>
      {/* over the whole page, not inside the navigation (its sticky position would hold the card under the page) */}
      {adding && createPortal(<AddData key={projectId} projectId={projectId} step={stepOf(path)} onClose={() => setAdding(false)} />, document.body)}
    </div>
  );
}

function AdminNav({ path }: { path: string }) {
  const at = (href: string) => (href === "/admin" ? path === "/admin" : path.startsWith(href));
  // grouped by what the administrator is looking after (docs/admin-transformation/DESIGN.md)
  const groups: [string, [string, string, IconName][]][] = [
    ["Platform administration", [["/admin", "Overview", "home"]]],
    ["Companies and people", [["/admin/companies", "Companies", "box"], ["/admin/people", "People", "users"]]],
    ["AI agents", [["/admin/models", "Agents and models", "cpu"], ["/admin/keys", "Keys", "key"], ["/admin/limits", "Limits", "gauge"],
                   ["/admin/usage", "Usage and cost", "chart"]]],
    ["Operations", [["/admin/pipeline", "Intake pipeline", "pipeline"], ["/admin/system", "System status", "checkc"]]],
  ];
  return (
    <>
      {groups.map(([label, items]) => (
        <Group key={label} label={label} testId={`nav-admin-${label.split(" ")[0].toLowerCase()}`}>
          {items.map(([href, text, icon]) => <NavItem key={href} it={{ href, label: text, icon, active: at(href) }} />)}
        </Group>
      ))}
    </>
  );
}

export function SideNav({ open, user }: { open: boolean; user?: string | null }) {
  const path = usePathname();
  const match = /^\/projects\/([^/]+)/.exec(path)?.[1];
  // a campaign keeps its project (R18): on `/campaigns/{id}` the project's own navigation, its Run step the current one,
  // from the campaign read the breadcrumbs make (one read between them)
  const owner = useCampaignProject(path);
  const project = match && match !== "start" ? decodeURIComponent(match) : owner;
  const projectPath = !match && owner ? `/projects/${encodeURIComponent(owner)}/campaigns` : path;
  // the console's link only for the platform's owner (the API's own answer; it refuses everyone else in any case)
  const admin = useResource("/api/v1/me", {}, { select: (d) => d.admin }).data === true;
  return (
    <aside id="sidenav" className={`sidenav${open ? " open" : ""}`} data-testid="sidebar">
      {/* the top stays in place (Search's list opens over the page from it); the rest scrolls between it and the person */}
      <div className="sn-head">
        <Link href="/" prefetch={false} className="sn-brand" aria-label="Modeler One, home">
          <span className="sn-mark" aria-hidden><Logo size={18} light /></span><span>Modeler One</span>
        </Link>
        <MainNav path={path} />
      </div>
      <div className="sn-scroll">
        {project ? <ProjectNav projectId={project} path={projectPath} />
          // the console's own navigation only for the platform's owner: anyone else at an admin address finds the app's
          // 404 and nothing of the console (admin-console.spec.ts)
          : path.startsWith("/admin") && admin ? <AdminNav path={path} />
          : <PortfolioNav admin={admin} />}
        <nav className="sn-group sn-help" aria-label="Help">
          <ul><NavItem it={{ href: "/help", label: "Help", icon: "info", active: path.startsWith("/help"), testId: "nav-help-guide" }} /></ul>
        </nav>
      </div>
      <div className="sn-foot"><Account user={user} /></div>
    </aside>
  );
}
