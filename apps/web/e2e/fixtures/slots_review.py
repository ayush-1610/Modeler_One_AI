"""The review queue's flow (task T17): `uv run python slots_review.py <read root> <project id>` stores the Compound slot
agent's candidates (a molecular weight and a fraction unbound) and verifies them against a scripted public source, so the
molecular weight differs (300 from the CSR, 310.4 from a public record). Software test data (a made-up compound), no AI
model, no network: the verifier runs on a scripted lookup."""

from __future__ import annotations

import sys
from pathlib import Path

from modeler_agents.slots.verify import PublicValue, verify_room
from modeler_project import FileProjectStore, Workspace
from modeler_project.dataroom.store import DataRoomStore

root, project_id = Path(sys.argv[1]), sys.argv[2]
tenant = next(t.name for t in root.iterdir() if (t / "projects" / project_id).is_dir())
room = DataRoomStore(Workspace(FileProjectStore(root), tenant, project_id))
room.put_slot_candidates("compound", [
    {"slot_id": "compound.molecular_weight", "value": 300.0, "unit": "g/mol", "quote": "molecular weight 300.0 g/mol",
     "file": "csr.pdf", "page": "3", "reason": "the CSR states it"},
    {"slot_id": "compound.fraction_unbound", "value": 1.0, "unit": "", "quote": "fraction unbound 1.0", "file": "ib.pdf",
     "page": "12", "reason": "the IB states it"},
], agent={"model": "e2e", "label": "e2e", "prompt": "fixture", "by": "e2e-fixture"})


def lookup(slot, compound):
    if slot.id == "compound.molecular_weight":
        return [PublicValue(value=310.4, unit="g/mol", source="Public record 999", url="https://example.org/record/999",
                            quote="Molecular Weight 310.4 g/mol")]
    return []


verify_room(room, lookup, compound="Exampleamide")
print("{}")
