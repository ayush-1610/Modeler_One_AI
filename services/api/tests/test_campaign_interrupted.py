"""T29 (T3-S16): a campaign left RUNNING when the API stopped is marked interrupted at the next start, never stuck."""

from __future__ import annotations

import pytest

from modeler_api.main import _lifespan
from modeler_orchestrator import local_runner
from modeler_orchestrator.local_runner import INTERRUPTED_NOTE, interrupt_orphaned_campaigns
from modeler_storage.filestore import FileReadStore, FileWriteStore

pytestmark = pytest.mark.req("T-13")


def _campaign(cid: str, status: str, stage_status: str) -> dict:
    return {"id": cid, "project": "p", "compound": "c", "question": "q", "modelRisk": "medium", "budgetSeconds": 60,
            "elapsedSeconds": 1, "currentStage": "S2", "status": status,
            "stages": [{"stage": "S0", "label": "S0", "status": "PASSED", "rounds": [], "notes": []},
                       {"stage": "S2", "label": "S2", "status": stage_status, "rounds": [], "notes": []}],
            "gof": [], "gofByStage": {}, "observedOrigins": {}, "realData": {}, "ledger": {}, "cycle": 0,
            "feedback": [], "feedbackPending": None, "resume": None}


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


def test_queued_campaign_with_no_running_stage_marks_its_current_stage_and_withdraws_resume_and_escalation(tmp_path):
    w = FileWriteStore(str(tmp_path))
    queued = _campaign("c-q", "QUEUED", "PENDING") | {"resume": {"x": 1}}
    w.upsert_campaign("t1", queued)
    w.upsert_escalation("t1", {"id": "e1", "campaignId": "c-q", "stage": "S2", "reasonCode": "X", "evidence": "", "options": []})
    assert interrupt_orphaned_campaigns(str(tmp_path)) == 1
    r = FileReadStore(str(tmp_path))
    got = r.get_campaign("t1", "c-q")
    assert got["status"] == "FAILED" and got["resume"] is None
    assert got["stages"][0]["notes"] == [] and got["stages"][0]["status"] == "PASSED"
    assert got["stages"][1]["status"] == "FAILED" and INTERRUPTED_NOTE in got["stages"][1]["notes"]
    assert r.list_escalations("t1") == []


def test_a_bad_record_or_file_is_skipped_and_the_others_still_marked(tmp_path):
    w = FileWriteStore(str(tmp_path))
    w.upsert_campaign("t1", _campaign("c-bad", "RUNNING", "RUNNING") | {"unknownKey": 1})
    w.upsert_campaign("t1", _campaign("c-ok", "RUNNING", "RUNNING"))
    (tmp_path / "t2").mkdir()
    (tmp_path / "t2" / "campaigns.json").write_text("{truncated")
    assert interrupt_orphaned_campaigns(str(tmp_path)) == 1
    assert FileReadStore(str(tmp_path)).get_campaign("t1", "c-ok")["status"] == "FAILED"


def test_a_second_api_process_leaves_the_first_ones_campaigns_alone(tmp_path, monkeypatch):
    import fcntl

    w = FileWriteStore(str(tmp_path))
    w.upsert_campaign("t1", _campaign("c-live", "RUNNING", "RUNNING"))
    monkeypatch.setattr(local_runner, "_OWNER_LOCK", None)
    with open(tmp_path / ".api-owner.lock", "a") as other:
        fcntl.flock(other, fcntl.LOCK_EX)       # another process holds the store
        assert interrupt_orphaned_campaigns(str(tmp_path)) == 0
        assert FileReadStore(str(tmp_path)).get_campaign("t1", "c-live")["status"] == "RUNNING"


def test_the_api_start_marks_orphaned_campaigns(tmp_path, monkeypatch, api_settings):
    import asyncio

    FileWriteStore(str(tmp_path)).upsert_campaign("t1", _campaign("c-run", "RUNNING", "RUNNING"))
    monkeypatch.setattr(local_runner, "_OWNER_LOCK", None)
    api_settings(read_root=str(tmp_path))
    monkeypatch.setattr("modeler_api.main.runtime_env", lambda: type("R", (), {"check_production": lambda self: None})())
    monkeypatch.setattr("modeler_api.main.check_auth", lambda *a: None)
    monkeypatch.setattr("modeler_api.main.check_part11", lambda *a: None)
    monkeypatch.setattr("modeler_api.main._pick_up_paused_runs", lambda: None)

    async def start() -> None:
        async with _lifespan(None):
            pass

    asyncio.run(start())
    assert FileReadStore(str(tmp_path)).get_campaign("t1", "c-run")["status"] == "FAILED"
