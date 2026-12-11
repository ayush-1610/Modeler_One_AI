import { evidenceOf } from "@/lib/run-plan";
import type { Campaign } from "@/lib/types";

// What produced a campaign's numbers, said beside its verdicts and in the campaign lists (UX-05, R22): a campaign the
// orchestrator recorded as run on a software fixture (`deploy/dev/stub_engine.py` or `analytical_engine.py`, the engine
// kind "software-fixture") checks the software path only, so none of its numbers is a PK-Sim result (CLAUDE.md). An
// engine not identified as PK-Sim, and a record with no engine at all, are said too (T92: such a campaign read as real
// before). A PK-Sim campaign shows nothing here.
export function FixtureChip({ engine }: { engine?: Campaign["engine"] }) {
  const kind = evidenceOf({ engine }).engine;
  if (kind === "fixture") {
    return (
      <span className="chip high" data-testid="fixture-chip" title={`Ran on ${engine!.command}: synthetic curves, not PBPK evidence`}>
        software fixture, not a PK-Sim result
      </span>
    );
  }
  if (kind === "unidentified") {
    return (
      <span className="chip high" data-testid="engine-unidentified" title={`Ran on ${engine!.command}: treat its numbers as unverified`}>
        engine not identified as PK-Sim
      </span>
    );
  }
  if (kind === "unrecorded") {
    return (
      <span className="chip high" data-testid="engine-unrecorded" title="The campaign's record does not say what it ran on">
        engine not recorded
      </span>
    );
  }
  return null;
}

/** The engine chip and, when a stage judged data that is not real, "TEST ONLY" (UX-05, R16): beside every result. */
export function EvidenceChips({ campaign }: { campaign: Pick<Campaign, "engine" | "realData"> }) {
  const { testOnly } = evidenceOf(campaign);
  return (
    <>
      <FixtureChip engine={campaign.engine} />
      {testOnly.length > 0 && (
        <span className="chip high" data-testid="test-only-chip" title={`Judged on data that is not real: ${testOnly.join(", ")}`}>
          TEST ONLY
        </span>
      )}
    </>
  );
}
