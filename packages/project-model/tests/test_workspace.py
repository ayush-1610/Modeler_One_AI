"""T-40: versioned artifacts, staleness, impact preview, approvals, phases and the audit chain."""

from __future__ import annotations

import json
import subprocess
import sys
import threading

import pytest

from modeler_project import ArtifactKind, ArtifactStatus, FileProjectStore, ImmutableVersionError, Workspace
from modeler_project.artifacts import ArtifactVersion

pytestmark = pytest.mark.req("T-40")

K = ArtifactKind


@pytest.fixture
def ws(tmp_path) -> Workspace:
    return Workspace(FileProjectStore(tmp_path), "t1", "p1")


def _chain(ws: Workspace):
    """document → brief → requirements → model_plan → map, each derived from the one before."""
    doc = ws.commit(K.DOCUMENT, "doc-1", {"name": "proposal.pdf"}, actor="u", reason="upload")
    brief = ws.commit(K.BRIEF, "main", {"dose": 50}, derived_from=[doc.ref], actor="agent:a1", reason="extracted")
    req = ws.commit(K.REQUIREMENTS, "main", {"items": ["fu"]}, derived_from=[brief.ref], actor="system", reason="derived")
    plan = ws.commit(K.MODEL_PLAN, "main", {"roles": {}}, derived_from=[req.ref], actor="u", reason="planned")
    map_ = ws.commit(K.MAP, "main", {"version": 1}, derived_from=[plan.ref], actor="system", reason="generated")
    return doc, brief, req, plan, map_


def test_versions_are_immutable_and_numbered(ws, tmp_path):
    v1 = ws.commit(K.BRIEF, "main", {"dose": 50}, actor="u", reason="first")
    v2 = ws.commit(K.BRIEF, "main", {"dose": 100}, actor="u", reason="strength corrected")
    assert (v1.version, v2.version) == (1, 2)
    assert ws.get(v1.ref).content == {"dose": 50}
    with pytest.raises(ImmutableVersionError):
        FileProjectStore(tmp_path).put("t1", "p1", ArtifactVersion.create(kind=K.BRIEF, id="main", version=1, content={}))


def test_identical_recommit_is_a_no_op_and_a_change_needs_a_reason(ws):
    v1 = ws.commit(K.BRIEF, "main", {"dose": 50}, actor="u", reason="first")
    assert ws.commit(K.BRIEF, "main", {"dose": 50}, actor="u", reason="again") == v1
    with pytest.raises(ValueError, match="needs a reason"):
        ws.commit(K.BRIEF, "main", {"dose": 75}, actor="u", reason="  ")


def test_an_edit_makes_every_descendant_stale_and_nothing_else(ws):
    doc, brief, _req, _plan, _map = _chain(ws)
    unrelated = ws.commit(K.EVIDENCE, "ev-1", {"v": 1}, derived_from=[doc.ref], actor="u", reason="x")
    assert ws.stale() == []

    ws.commit(K.BRIEF, "main", {"dose": 100}, derived_from=[doc.ref], actor="u", reason="client changed the strength")
    stale = {item.ref.key: item.reasons for item in ws.stale()}
    assert set(stale) == {(K.REQUIREMENTS, "main"), (K.MODEL_PLAN, "main"), (K.MAP, "main")}
    assert "client changed the strength" in stale[(K.REQUIREMENTS, "main")][0]
    assert stale[(K.MODEL_PLAN, "main")] == ("requirements/main@v1 is itself stale",)
    assert ws.status(ws.latest(K.EVIDENCE, "ev-1")) is ArtifactStatus.DRAFT
    assert ws.status(unrelated) is ArtifactStatus.DRAFT
    assert ws.status(brief) is ArtifactStatus.SUPERSEDED


def test_impact_preview_lists_descendants_without_saving(ws):
    *_, map_ = _chain(ws)
    ws.approve(map_.ref, by="lead", meaning="Approved", signature_id="sig-1")
    report = ws.impact(K.BRIEF, "main", {"dose": 100})
    assert [c.path for c in report.changes] == ["dose"]
    assert [i.ref.key for i in report.affected] == [(K.REQUIREMENTS, "main"), (K.MODEL_PLAN, "main"), (K.MAP, "main")]
    map_item = report.affected[-1]
    assert map_item.needs_signature and "must be signed" in map_item.effect
    assert ws.latest(K.BRIEF, "main").version == 1  # nothing was saved
    assert ws.impact(K.BRIEF, "main", {"dose": 50}).unchanged


def test_approval_binds_the_hash_and_refuses_stale_or_superseded_versions(ws):
    doc, brief, req, _plan, _map = _chain(ws)
    ws.approve(brief.ref, by="lead", meaning="Reviewed")
    assert ws.status(brief) is ArtifactStatus.APPROVED
    ws.commit(K.BRIEF, "main", {"dose": 100}, derived_from=[doc.ref], actor="u", reason="edit")
    with pytest.raises(ValueError, match="superseded"):
        ws.approve(brief.ref, by="lead")
    with pytest.raises(ValueError, match="stale"):
        ws.approve(req.ref, by="lead")


def test_history_shows_changes_between_versions(ws):
    ws.commit(K.BRIEF, "main", {"dose": 50, "route": "oral"}, actor="u", reason="first")
    ws.commit(K.BRIEF, "main", {"dose": 100, "route": "oral"}, actor="u", reason="edit")
    rows = ws.history(K.BRIEF, "main")
    assert [r["status"] for r in rows] == [ArtifactStatus.SUPERSEDED, ArtifactStatus.DRAFT]
    assert [(c.path, c.before, c.after) for c in rows[1]["changes"]] == [("dose", 50, 100)]


def test_history_reads_the_versions_once_and_says_what_status_says_of_each(ws, monkeypatch):
    """The audit of 2026-11-28: the brief's history read every version once per version (12 s for 200, 96 s for 500).
    It now reads them once, and each row's status is what `status` says of that version: approved, stale, superseded."""
    _doc, brief, req, *_ = _chain(ws)
    ws.approve(req.ref, by="lead", meaning="Reviewed")
    for dose in (60, 70, 80):
        ws.commit(K.REQUIREMENTS, "main", {"items": ["fu"], "dose": dose}, derived_from=[brief.ref], actor="u", reason="edit")
    approved = ws.commit(K.REQUIREMENTS, "main", {"items": ["fu", "logp"]}, derived_from=[brief.ref], actor="u", reason="x")
    ws.approve(approved.ref, by="lead", meaning="Reviewed")
    expected = [ws.status(v) for v in ws.versions(K.REQUIREMENTS, "main")]
    reads: list[tuple] = []
    versions = ws.store.versions
    monkeypatch.setattr(ws.store, "versions", lambda *a: reads.append(a) or versions(*a))
    rows = ws.history(K.REQUIREMENTS, "main")
    assert [r["status"] for r in rows] == expected == [ArtifactStatus.SUPERSEDED] * 4 + [ArtifactStatus.APPROVED]
    assert [len(r["approvals"]) for r in rows] == [1, 0, 0, 0, 1]
    assert sum(1 for a in reads if a[2] is K.REQUIREMENTS) == 1           # this artifact's versions, read once
    # the last version goes stale when what it was derived from changes; the earlier ones stay superseded
    ws.commit(K.BRIEF, "main", {"dose": 75}, derived_from=[_doc.ref], actor="u", reason="dose corrected")
    assert ws.history(K.REQUIREMENTS, "main")[-1]["status"] == ArtifactStatus.STALE == ws.status(approved)


def test_every_commit_and_approval_is_on_a_verifiable_audit_chain(ws):
    _doc, brief, *_ = _chain(ws)
    ws.approve(brief.ref, by="lead", meaning="Reviewed", note="checked against the PDF")
    log = ws.store.audit("t1")
    records = log.records()
    assert [r.event.action for r in records][-1] == "artifact.approve"
    assert [r.event.seq for r in records] == list(range(1, len(records) + 1))
    assert log.verify() is None
    # tampering with any stored line breaks the chain from that line on
    lines = log.path.read_text().splitlines()
    row = json.loads(lines[1])
    row["event"]["actor"] = "someone-else"
    lines[1] = json.dumps(row)
    log.path.write_text("\n".join(lines) + "\n")
    assert log.verify() == 1


def test_blobs_are_content_addressed(tmp_path):
    store = FileProjectStore(tmp_path)
    sha = store.put_blob("t1", "p1", b"%PDF-1.7 proposal")
    assert store.put_blob("t1", "p1", b"%PDF-1.7 proposal") == sha
    assert store.blob_path("t1", "p1", sha).read_bytes() == b"%PDF-1.7 proposal"
    assert store.blob_path("t1", "p1", "0" * 64) is None


# --- phase 8: a second worker -------------------------------------------------------------------------------------


def test_a_version_is_written_once_even_when_two_writers_race(tmp_path):
    store = FileProjectStore(tmp_path)
    ws = Workspace(store, "t1", "p1")
    first = ws.commit(K.BRIEF, "main", {"dose": 50}, actor="u", reason="first")
    rival = ArtifactVersion.model_validate({**first.model_dump(), "content": {"dose": 75}})
    with pytest.raises(ImmutableVersionError):
        store.put("t1", "p1", rival)
    assert ws.latest(K.BRIEF, "main").content == {"dose": 50}
    folder = tmp_path / "t1" / "projects" / "p1" / "artifacts" / "brief" / "main"
    assert sorted(p.name for p in folder.iterdir()) == ["v0001.json"]  # no temporary file left behind


def test_a_reader_never_sees_a_half_written_version(tmp_path):
    store = FileProjectStore(tmp_path)
    ws = Workspace(store, "t1", "p1")
    big = {"rows": ["x" * 200] * 2000}
    done = threading.Event()
    errors: list[Exception] = []

    def read() -> None:
        while not done.is_set():
            try:
                store.versions("t1", "p1", K.BRIEF, "main")
            except ValueError as exc:  # a truncated file fails to parse (pydantic ValidationError, JSONDecodeError)
                errors.append(exc)

    reader = threading.Thread(target=read)
    reader.start()
    try:
        for n in range(15):
            ws.commit(K.BRIEF, "main", {**big, "n": n}, actor="u", reason=f"edit {n}")
    finally:
        done.set()
        reader.join()
    assert not errors
    assert len(store.versions("t1", "p1", K.BRIEF, "main")) == 15


def test_identical_blobs_written_at_once_are_one_blob(tmp_path):
    store = FileProjectStore(tmp_path)
    shas: list[str] = []
    threads = [threading.Thread(target=lambda: shas.append(store.put_blob("t1", "p1", b"same bytes" * 1000)))
               for _ in range(8)]
    for th in threads:
        th.start()
    for th in threads:
        th.join()
    assert len(set(shas)) == 1 and len(shas) == 8
    blobs = tmp_path / "t1" / "projects" / "p1" / "blobs"
    assert [p.name for p in blobs.iterdir()] == [shas[0]]
    assert store.blob_path("t1", "p1", shas[0]).read_bytes() == b"same bytes" * 1000


_APPROVE_MANY = """
import sys
from modeler_project import FileProjectStore
from modeler_project.artifacts import Approval

root, actor, n = sys.argv[1], sys.argv[2], int(sys.argv[3])
store = FileProjectStore(root)
for i in range(n):
    store.add_approval("t1", "p1", Approval.model_validate(
        {"ref": {"kind": "brief", "id": "main", "version": 1}, "record_sha256": "0" * 64, "meaning": "Reviewed",
         "by": actor, "note": f"{actor} {i}"}))
"""


def test_two_processes_appending_approvals_lose_nothing(tmp_path):
    workers = [subprocess.Popen([sys.executable, "-c", _APPROVE_MANY, str(tmp_path), actor, "150"])
               for actor in ("worker-a", "worker-b")]
    assert [w.wait(timeout=120) for w in workers] == [0, 0]
    approvals = FileProjectStore(tmp_path).approvals("t1", "p1")
    assert len(approvals) == 300
    assert {a.by for a in approvals} == {"worker-a", "worker-b"}
