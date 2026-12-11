"use client";

// What the signed-in person may do in a project, for the three screens (T92: "each role sees only what it may do"). The
// answers are the API's own rules, read as the pages read them (`/me`'s roles, the members read's `you_change_it`):
// - change: the project's owner with a writing role (curator or reviewer) changes it: the room, the send, the MAP's
//   edits, starting a campaign (`ownership.owner_guard`, `deps.Writer`);
// - sign: a MIDD lead (`modeler-reviewer`) signs the MAP, the owner or a reviewer the project is shared with
//   (`plan:sign`, `POST /signatures`; the step-up comes from the token);
// - blinding: the MIDD lead who owns the project turns blinding on or off (`PUT /blinding`: MiddLead and owner);
// - decide: an escalation's decision is the owner's or a shared reviewer's; each escalation also says `can_decide`.
// The page only decides what it offers; the API refuses whatever the page shows. While a read has not answered,
// "unknown" keeps the controls as they are (as `mayChange` does): nothing is hidden on a guess.

import { useMayChange } from "@/components/kit/ReadOnlyNotice";
import { useResource } from "@/lib/hooks";

export type Ability = boolean | "unknown";
export type Abilities = { change: Ability; sign: Ability; blinding: Ability; decide: Ability; ownerName: string | null };

const MIDD_LEAD = "modeler-reviewer";

export function abilities(may: "yes" | "no" | "unknown", roles: string[] | null, ownerName: string | null): Abilities {
  const reviewer: Ability = roles === null ? "unknown" : roles.includes(MIDD_LEAD);
  const change: Ability = may === "unknown" ? "unknown" : may === "yes";
  const both = (a: Ability, b: Ability): Ability => (a === false || b === false ? false : a === "unknown" || b === "unknown" ? "unknown" : true);
  const either = (a: Ability, b: Ability): Ability => (a === true || b === true ? true : a === "unknown" || b === "unknown" ? "unknown" : false);
  return { change, sign: reviewer, blinding: both(reviewer, change), decide: either(change, reviewer), ownerName };
}

export function useAbilities(projectId: string): Abilities {
  const { may, ownerName } = useMayChange(projectId);
  const me = useResource("/api/v1/me", {}, { select: (d) => d.roles });
  return abilities(may, me.problem ? null : me.data ?? null, ownerName);
}

/** Whether to draw a control: drawn unless the answer is a firm no. */
export const offered = (a: Ability) => a !== false;
