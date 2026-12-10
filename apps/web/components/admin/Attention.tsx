// The overview's "Needs attention" (docs/admin-transformation/DESIGN.md): what the console's own reads say is wrong,
// most serious first, each with the page where it is put right. The engine is checked last and on its own (its command
// is started without a job, up to its timeout), so the rest of the overview never waits for it.

import Link from "next/link";
import { Suspense } from "react";

import { Panel } from "@/components/kit/Panel";
import { getSystem } from "@/lib/admin";
import { engineAttention, type Attention } from "@/lib/admin-console";

function Item({ a }: { a: Attention }) {
  return (
    <li className="attention-item" data-testid={`attention-${a.id}`}>
      <span className={`chip ${a.tone === "err" ? "high" : "medium"}`}><span className="chip-dot" />
        {a.tone === "err" ? "Fix" : "Check"}</span>
      <span className="attention-text">{a.text}</span>
      <Link href={a.href} prefetch={false} className="attention-go">{a.action} →</Link>
    </li>
  );
}

/** The engine's line, read after the rest; then whether anything at all needs attention. */
async function EngineLine({ others }: { others: number }) {
  const system = await getSystem();
  const engine = engineAttention(system.data?.engine ?? null);
  if (engine) return <Item a={engine} />;
  if (system.problem) {
    return <li className="attention-item muted" data-testid="attention-engine-unread">The engine was not checked: {system.problem}</li>;
  }
  return (
    <li className="attention-item muted" data-testid="attention-clear">
      {others ? "The engine answers and is PK-Sim." : "Nothing needs attention: the store, keys, agents and the engine are all in order."}
    </li>
  );
}

export function NeedsAttention({ items }: { items: Attention[] }) {
  return (
    <Panel title="Needs attention">
      <ul className="attention-list" data-testid="admin-attention" aria-live="polite">
        {items.map((a) => <Item key={a.id} a={a} />)}
        <Suspense fallback={<li className="attention-item muted" data-testid="attention-engine-checking">Checking the engine…</li>}>
          <EngineLine others={items.length} />
        </Suspense>
      </ul>
    </Panel>
  );
}
