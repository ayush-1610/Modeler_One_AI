// Whether the signed-in person may change a project (UX-09, H1 plan Task 6, audit R06 / C36): only its owner changes it;
// the people it is shared with read it, and a reviewer among them still signs (the owner, 2026-11-10, answers 4 and 6;
// `modeler_api.ownership`). The answer is the API's own: the members read's `you_change_it`, and the roles of `/me` (a
// viewer, or QA alone, changes no project). It only decides what a page offers; the API refuses a change whatever the
// page shows.

/** The roles that change a project (the API's `deps.WRITE_ROLES`); any other role reads it. */
const WRITE_ROLES = ["modeler-curator", "modeler-reviewer"];

/** "yes": the page offers its changes; "no": it shows them disabled, with a read-only notice; "unknown" (a read failed or
 *  has not answered yet): the controls stay and the API decides, as Review & sign does when `/me` cannot be read. */
export type MayChange = "yes" | "no" | "unknown";

export function mayChange(members: { you_change_it?: boolean } | null, roles: string[] | null, problem: boolean): MayChange {
  // what a read that answered rules out holds even when the other read failed
  if (roles && !roles.some((r) => WRITE_ROLES.includes(r))) return "no";
  if (members && members.you_change_it === false) return "no";
  if (problem || !members || !roles) return "unknown";
  return members.you_change_it === true ? "yes" : "no";
}
