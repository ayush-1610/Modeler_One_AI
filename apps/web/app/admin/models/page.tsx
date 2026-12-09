import { AgentModels } from "@/components/admin/AgentModels";
import { ApiProblem, Hero } from "@/components/kit";
import { getAgents, hideUnlessAdmin } from "@/lib/admin";

export const metadata = { title: "Agents and models · Modeler One" };

/** Each agent's model, chosen in the console (docs/plans/2026-11-10-admin-console.md, C). */
export default async function ModelsPage() {
  const live = await getAgents();
  hideUnlessAdmin(live.problem);
  return (
    <main>
      <Hero tone="admin" eyebrow="Admin console" title="Agents and models"
            lede="Which model each agent runs on. A change takes effect at the agent's next run, with its reason kept." />
      {live.problem && <ApiProblem problem={live.problem} />}
      {live.data && <AgentModels initial={live.data} />}
    </main>
  );
}
