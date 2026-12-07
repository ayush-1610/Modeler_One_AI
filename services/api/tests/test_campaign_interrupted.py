"""T29 (T3-S16): a campaign left RUNNING when the API stopped is marked interrupted at the next start, never stuck."""

from __future__ import annotations

import pytest

from modeler_orchestrator.local_runner import INTERRUPTED_NOTE, interrupt_orphaned_campaigns
from modeler_storage.filestore import FileReadStore, FileWriteStore


def _campaign(cid: str, status: str, stage_status: str) -> dict:
    return {"id": cid, "project": "p", "compound": "c", "question": "q", "modelRisk": "medium", "budgetSeconds": 60,
            "elapsedSeconds": 1, "currentStage": "S2", "status": status,
            "stages": [{"stage": "S0", "label": "S0", "status": "PASSED", "rounds": [], "notes": []},
                       {"stage": "S2", "label": "S2", "status": stage_status, "rounds": [], "notes": []}],
            "gof": [], "gofByStage": {}, "observedOrigins": {}, "realData": {}, "ledger": {}, "cycle": 0,
            "feedback": [], "feedbackPending": None, "resume": None}


@pytest.mark.req("T-26")
def test_running_campaign_is_marked_interrupted_with_next_action(tmp_path):
    w = FileWriteStore(str(tmp_path))
    w.upsert_campaign("t1", _campaign("c-run", "RUNNING", "RUNNING"))
    w.upsert_campaign("t1", _campaign("c-done", "COMPLETED", "PASSED"))
    assert interrupt_orphaned_campaigns(str(tmp_path)) == 1
    r = FileReadStore(str(tmp_path))
    run, done = r.get_campaign("t1", "c-run"), r.get_campaign("t1", "c-done")
    assert run["status"] == "FAILED" and run["stages"][1]["status"] == "FAILED"
    assert INTERRUPTED_NOTE in run["stages"][1]["notes"] and "new campaign" in INTERRUPTED_NOTE
    assert done["status"] == "COMPLETED"
    assert interrupt_orphaned_campaigns(str(tmp_path)) == 0
