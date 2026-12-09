"""Raise an open brief question on a field, as intake agent A1 would (`brief.add_question`, saved through `save_brief`):
software test data for the browser flows, which run with no LLM provider.

    uv run python agent_question.py <read root> <project id> <field> <question>
"""

from __future__ import annotations

import sys
from pathlib import Path

from modeler_project import ArtifactKind, FileProjectStore, Workspace
from modeler_project.brief import ProjectBrief, add_question
from modeler_project.brief_ops import BRIEF_ID, save_brief

root, project_id, field, question = Path(sys.argv[1]), sys.argv[2], sys.argv[3], sys.argv[4]
tenant = next(t.name for t in root.iterdir() if (t / "projects" / project_id).is_dir())
ws = Workspace(FileProjectStore(root), tenant, project_id)
brief = ProjectBrief.from_content(ws.latest(ArtifactKind.BRIEF, BRIEF_ID).content)
save_brief(ws, add_question(brief, field, question, raised_by="agent:e2e-fixture"), actor="agent:e2e-fixture",
           reason="test fixture: a question the intake agent raised")
