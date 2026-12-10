import type { Campaign } from "@/lib/types";

// What produced a campaign's numbers, said beside its verdicts and in the campaign lists (UX-05, R22): a campaign the
// orchestrator recorded as run on a software fixture (`deploy/dev/stub_engine.py` or `analytical_engine.py`, the engine
// kind "software-fixture") checks the software path only, so none of its numbers is a PK-Sim result (CLAUDE.md). A
// campaign that records no engine, or PK-Sim, shows nothing here; its page's banner covers an unidentified engine.
export function FixtureChip({ engine }: { engine?: Campaign["engine"] }) {
  if (engine?.kind !== "software-fixture") return null;
  return (
    <span className="chip high" data-testid="fixture-chip" title={`Ran on ${engine.command}: synthetic curves, not PBPK evidence`}>
      software fixture, not a PK-Sim result
    </span>
  );
}
