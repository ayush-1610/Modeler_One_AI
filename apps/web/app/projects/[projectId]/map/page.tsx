import { StepWaiting } from "@/components/kit/StepWaiting";
import { PlanCanvas } from "@/components/plan/PlanCanvas";

/** Step 2 of 3 · the MAP (T92 screen 2; today's Review & sign, `/plan`, which shows this page until its redirect): the
 *  model analysis plan the MIDD lead signs before anything runs. The signature with what is signed and its meaning; the
 *  plan, the inputs used, the estimation and validation plans, the applications, credibility and model risk, and the
 *  changes since signing, one tab at a time. The campaign starts on Run. */
export default async function MapPage({ params }: { params: Promise<{ projectId: string }> }) {
  const { projectId } = await params;
  return (
    <main className="wide">
      <PlanCanvas projectId={projectId} steps={<StepWaiting projectId={projectId} current="review" />} />
    </main>
  );
}
