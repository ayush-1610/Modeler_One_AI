// Before a run on a paid model (UX-08, R07): what the Data room's Run asks. With an estimate in dollars it says the cost
// and asks; with none (its read failed, or it carried no amount) it asks whether to start with the cost unknown. It never
// starts without asking: a failed estimate read once started the run with no question (B_api_ui API-17). Pure, for
// `components/dataroom/Intake.tsx`; the paid models' limits themselves are the API's and stay as they are.

export type EstimateGate = "ask-known" | "ask-unknown";

/** What to ask before a paid run: "ask-known" when the estimate was read and gives an amount in dollars, else
 *  "ask-unknown" ("The cost could not be estimated: start anyway?"). */
export function estimateGate(e: { usd?: number } | null, failed: boolean): EstimateGate {
  if (failed || !e) return "ask-unknown";
  return typeof e.usd === "number" && Number.isFinite(e.usd) ? "ask-known" : "ask-unknown";
}
