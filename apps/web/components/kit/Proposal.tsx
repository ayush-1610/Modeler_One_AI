// What an agent or the platform's rules propose, shown one way (the product audit's C21, H1 plan task 21, UX-24): who
// proposes it in plain words (never an agent's code: `agentName` in lib/words.ts gives an agent's name), the value
// proposed, why, its sources and the person's actions. Agents and rules propose; a person decides: nothing here is
// chosen until a person acts. The proposal shows what the API sends: a blinded study's values (D-15) are withheld by the
// API before they reach `value`, `why` or `sources`, and a source opens in the page's own source viewer, which refuses or
// masks a blinded file. First call site: the Data room's decisions, which its "Needs you" opens; Inputs follows later.
// Its look is the room's suggestion block (app/styles/dataroom.css `.dr-suggest`) until a second call site moves it to
// the kit's styles.

import type { ReactNode } from "react";

export function Proposal({ by, value, why, sources, actions, testId = "proposal" }: {
  /** Who proposes it, in plain words ("the plan agent", "the Data room's rules"). */
  by: string;
  /** The value or option proposed. */
  value: ReactNode;
  /** Why, in words (may be empty). */
  why?: string;
  /** Its sources, each opening where it was read (the page's source chips or peek buttons). */
  sources?: ReactNode;
  /** What the person may do with it (accept, pick another, reject with a reason). */
  actions?: ReactNode;
  testId?: string;
}) {
  return (
    <div className="proposal dr-suggest" data-testid={testId}>
      <span className="dr-suggest-label" data-testid="proposal-by">Suggested by {by}</span>
      <div className="dr-suggest-choice" data-testid="proposal-value">{value}</div>
      {why && <span className="dr-suggest-why" data-testid="proposal-why">{why}</span>}
      {sources && <span className="dr-sources" data-testid="proposal-sources">Evidence: {sources}</span>}
      {actions && <div className="dr-form-row" data-testid="proposal-actions">{actions}</div>}
    </div>
  );
}
