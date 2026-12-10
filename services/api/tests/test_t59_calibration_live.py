"""T59: the calibration run that sets the slot stage's per-file and per-lookup figures (`slot_calibration.json`).

Live, on a real model: skipped unless MODELER_T59_ROOT names a directory that outlives the process (the run goes in
parts: `MODELER_T59_PART=prep` reads, sorts, extracts and checks the delivery, `MODELER_T59_PART=slots` then runs the slot
stage with the model's calls counted, and writes the record to MODELER_T59_OUT). The provider (MODELER_T59_PROVIDER) and its key are the
environment's, and the test company must have the provider in its data permissions (`data_permissions`: an administrator's
record of the client's permission; this test records the owner's instruction for its throwaway test company, in plain words, and never skips the check). Not part of `make test`'s result: no model is asked there."""

from __future__ import annotations

import datetime as dt
import os
import time
from pathlib import Path

import pytest

from modeler_agents.dataroom import slot_calibration
from modeler_agents.dataroom.stages import _used_files
from modeler_api import agent_jobs
from modeler_project.dataroom import DataRoomStore

from . import test_delivery_api
from .test_delivery_api import _auth

project = test_delivery_api.project
WAIT_S = float(os.environ.get("MODELER_T59_WAIT_S", "1500"))      # a part ends before the background limit; a rerun resumes


def _run(p, body):
    """Start the room's run and wait for it (the room's helper waits 30 s; a real model takes minutes)."""
    started = p.client.post(f"{p.api}/dataroom/run", headers=H, json=body)
    assert started.status_code == 202, started.text
    end = time.monotonic() + WAIT_S
    while time.monotonic() < end:
        run = p.client.get(f"{p.api}/dataroom/run", headers=H).json()["data"]
        if run["state"] != "running":
            return run
        time.sleep(5)
    pytest.skip(f"the run was still going after {WAIT_S:.0f} s: run this part again to resume it")

H = _auth("t")
ROOT = os.environ.get("MODELER_T59_ROOT")
DELIVERY = Path(__file__).resolve().parents[3] / "validation/projects/01-metformin-vbe/upload/HGL-MET-101 data package.zip"
pytestmark = pytest.mark.skipif(not ROOT, reason="live calibration run: needs MODELER_T59_ROOT and a model with its key")


@pytest.fixture
def tmp_path():
    """A directory that outlives the process, so the run can go in parts."""
    path = Path(ROOT)
    path.mkdir(parents=True, exist_ok=True)
    return path


def test_calibrate_the_slot_stage_on_the_validation_delivery(project, monkeypatch):
    part = os.environ.get("MODELER_T59_PART", "prep")
    p = project()
    monkeypatch.setenv("MODELER_LLM_PROVIDER", os.environ["MODELER_T59_PROVIDER"])      # the fixture clears it: agents off
    # the test company is a throwaway store: record, through the product's own register and in plain words, the owner's
    # instruction for this run (the made-up validation delivery, no client's file) so the permission gate is satisfied honestly
    from modeler_project.data_permissions import DataPermissions

    DataPermissions.of(p.ws).set(
        in_house_only=False, by="t59-calibration",
        services={os.environ["MODELER_T59_PROVIDER"]: {
            "basis": "the owner's instruction for the T59 calibration run", "reference": "T59 session, 2026-12-10: the owner "
            "directed this run; the delivery is the made-up HGL-MET-101 validation set, not a client's file"}},
        reason="T59 calibration run on the made-up validation delivery, in a throwaway test company")
    room = DataRoomStore(p.ws)
    if part == "prep" and not room.uploads():
        up = p.client.post(f"{p.api}/dataroom/uploads", headers=H,
                           files=[("files", (DELIVERY.name, DELIVERY.read_bytes(), "application/zip"))])
        assert up.status_code == 201, up.text
    if part == "prep":
        run = _run(p, {"stages": ["read", "question", "triage", "extract", "check"]})
        assert run["state"] == "done", run
        return
    agents, lookups = slot_calibration.Recorder(None), slot_calibration.Recorder(None)
    real = agent_jobs.project_model

    def wrapped(agent, ws):
        model, problem = real(agent, ws)
        if model is None:
            return model, problem
        which = {"A8": agents, "A2": lookups}.get(agent)
        if which is None:
            return model, problem
        return slot_calibration.Recorder(model, into=which), problem

    monkeypatch.setattr(agent_jobs, "project_model", wrapped)
    started = time.monotonic()
    run = _run(p, {"stages": ["slots"], "redo": ["slots"]})
    elapsed = time.monotonic() - started
    assert run["state"] == "done", run
    room = DataRoomStore(p.ws)
    pool = {path: got for path, got in _used_files(room).items() if got[0].sha256 not in agent_jobs.withheld_files(room)}
    verdicts = [v for block in ("compound", "adme") for v in ((room.slot_verdicts(block) or {}).get("verdicts") or [])]
    looked = [v for v in verdicts if v.get("outcome") not in ("not_checked",)]
    pending = [v["slot_id"] for v in verdicts if v.get("outcome") == "pending"]
    characters = sum(len(line) for _path, (_f, doc) in pool.items() for _part, lines in __import__(
        "modeler_intake.room", fromlist=["document_text"]).document_text(doc) for line in lines)
    record = slot_calibration.measure(
        date=dt.datetime.now(dt.UTC).date().isoformat(), model=os.environ["MODELER_T59_MODEL"],
        delivery="HGL-MET-101 data package", files=len(pool), characters=characters, agents=agents, lookups=lookups,
        lookup_count=len(looked), pending=pending,
        note=f"stage wall time {elapsed / 60:.1f} min; {len(verdicts)} verdicts, {len(looked)} looked up")
    out = Path(os.environ["MODELER_T59_OUT"])
    slot_calibration.write(record, out)
    print(record)
