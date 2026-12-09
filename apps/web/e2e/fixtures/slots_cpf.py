"""The gap view's flow (task T10): `uv run python slots_cpf.py <read root> <project id>` commits a CPF that holds a
molecular weight and an assumed fraction unbound, nothing else, and a study catalog of one oral study (T51: the gate reads
the project's routes), so oral absorption's intestinal permeability is an empty required slot. Software test data (a
made-up compound), never client data."""

from __future__ import annotations

import sys
from pathlib import Path

from modeler_project import ArtifactKind, FileProjectStore, Workspace
from pbpk_domain.cpf.models import CPF, ParameterRecord, ParameterStatus, Provenance

root, project_id = Path(sys.argv[1]), sys.argv[2]
tenant = next(t.name for t in root.iterdir() if (t / "projects" / project_id).is_dir())
cpf = CPF(compound="Exampleamide", version=1, parameters=(
    ParameterRecord(id="phys.mw", value=300.0, unit="g/mol", status=ParameterStatus.FIXED,
                    provenance=Provenance(source_type="measured", reference="label")),
    ParameterRecord(id="bind.fu", value=0.1, unit="fraction", status=ParameterStatus.FIXED,
                    provenance=Provenance(source_type="assumed", reference="team assumption")),))
ws = Workspace(FileProjectStore(root), tenant, project_id)
ws.commit(ArtifactKind.STUDY_CATALOG, "main", {"studies": [{"study_id": "po-100", "route": "oral", "dose_mg": 100}], "notes": []},
          actor="e2e-fixture", reason="gap view test")
ws.commit(
    ArtifactKind.CPF, "main", {"cpf": cpf.model_dump(mode="json", exclude={"created_at"}), "assembly": {"problems": []}},
    actor="e2e-fixture", reason="gap view test")
print("{}")
