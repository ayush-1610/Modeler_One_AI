// Help for the person reading it (audit R08, approved 2026-12-10): the user guide, docs/USING_THE_TOOL.md, marks the
// sections only an administrator acts on (the AI model keys, people and companies, the server) with a line
// `<!-- admin -->` right under their heading. Everyone else reads the guide without them; the server's own steps are
// in docs/runbooks/RUNNING_THE_SERVER.md, which only the administrators' sections link to.

export const ADMIN_MARK = "<!-- admin -->";
const ADMIN_ROLE = "modeler-admin";
const QA_ROLE = "modeler-qa";
const CHANGERS = ["modeler-curator", "modeler-reviewer"];

/** What each Modeler One role lets a person do, in the API's own rules (`modeler_api.ownership`, `memberships`): the
 * account page and the no-access page say the same. */
export const ROLES: Record<string, { name: string; can: string }> = {
  "modeler-viewer": { name: "Viewer", can: "reads the projects shared with you" },
  "modeler-curator": { name: "Curator", can: "creates projects and changes your own" },
  "modeler-reviewer": { name: "Reviewer",
                        can: "creates projects and changes your own, and signs the projects shared with you (MAP, records, escalation decisions)" },
  [QA_ROLE]: { name: "QA", can: "reads every project of your company, and changes or signs none" },
  [ADMIN_ROLE]: { name: "Administrator", can: "the admin console (people, companies, keys, models, limits)" },
};

/** One role in words, for a person holding `roles`. QA opens the company's projects only to a person who changes none:
 * with the curator or reviewer role it adds nothing (`memberships.reads_only`), and the words say so. */
export function roleWords(role: string, roles: readonly string[]): string {
  const known = ROLES[role];
  if (!known) return role;
  if (role === QA_ROLE && roles.some((r) => CHANGERS.includes(r))) {
    return "QA: adds nothing with the curator or reviewer role; you read the projects shared with you";
  }
  return `${known.name}: ${known.can}`;
}

const HEADING = /^(#{1,6})\s+\S/;
const FENCE = /^\s*```/;

/** The guide for these roles: an administrator reads all of it; anyone else reads it without the sections marked
 * `<!-- admin -->` (a marked section runs to the next heading of the same or a higher level, its subsections with it).
 * The mark itself is never shown. Headings inside code blocks are not headings. */
export function helpSections(markdown: string, roles: readonly string[]): string {
  const admin = roles.includes(ADMIN_ROLE);
  const lines = markdown.replace(/\r/g, "").split("\n");
  const out: string[] = [];
  let fenced = false;
  let dropping = 0;                                   // the level of the marked heading being left out; 0: none
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i]!;
    const heading = fenced ? null : line.match(HEADING);
    if (FENCE.test(line)) fenced = !fenced;
    if (heading) {
      const level = heading[1]!.length;
      if (dropping && level > dropping) continue;     // a subsection of the section being left out
      dropping = 0;
      if (!admin && marked(lines, i)) {
        dropping = level;
        continue;
      }
    }
    if (dropping) continue;
    if (!fenced && line.trim() === ADMIN_MARK) continue;
    out.push(line);
  }
  return out.join("\n");
}

/** Whether the heading at `at` is marked: the first line after it that is not blank is the mark. */
function marked(lines: readonly string[], at: number): boolean {
  for (let j = at + 1; j < lines.length; j++) {
    const text = lines[j]!.trim();
    if (text !== "") return text === ADMIN_MARK;
  }
  return false;
}
