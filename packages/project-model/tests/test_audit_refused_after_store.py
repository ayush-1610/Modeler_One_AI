"""An audit append the Part 11 database refused (plan 2026-11-28-one-journey P23; its runbook,
docs/runbooks/part11-audit-mirror.md §3.3 and §4).

Most writers store their change before their audit append. When the append is refused, the change stays in place with no
event in the chain, and doing the action again does not add the missing event: an unchanged commit returns the stored
version, and a second approval is stored with its own event while the first stays without one. A few writers write
their event first, and a refused append leaves no change. The runbook tells QA to check, for every failed action,
whether its change is in place, except for the writers it names as writing their event first; each of those is checked
here, so the runbook cannot name one that does not. While a company is stopped ("already holds", "does not link"), an
action that stores first still stores each change, and the runbook says so; and it says that a database event of a
writer that writes its event first, whose append failed, records something that did not happen; and that only those
two errors stop a company, not a difference below the file chain's last event that verify reports.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from modeler_project import ArtifactKind, FileProjectStore, Workspace
from modeler_project.archive import ProjectArchive
from modeler_project.data_permissions import DataPermissions
from modeler_project.dataroom import DataRoomStore
from modeler_project.members import Memberships
from modeler_storage.part11 import RUNBOOK, Part11Error, Part11Unanswered

pytestmark = pytest.mark.req("T-05", "T-06")

ROOT = Path(__file__).resolve().parents[3]
WRITES_EVENT_FIRST = ("Memberships.add", "Memberships.set_owner", "Memberships.remove", "ProjectArchive.archive",
                      "ProjectArchive.restore")
"""The writers the runbook names as writing their audit event before their change (§3.3): for these alone, QA may
conclude from a failed audit write that the action did not happen. Each is checked below."""
STORED_FIRST_EXAMPLES = ("Workspace.commit", "Workspace.approve", "DataPermissions.set", "DataRoomStore.decide")
"""Some of the writers that store their change before their audit append, each checked below. Not the whole set: most
writers do (the runbook's §3.3)."""


def _runbook() -> str:
    return (ROOT / RUNBOOK).read_text(encoding="utf-8")


def _refusing(tmp_path: Path) -> tuple[FileProjectStore, dict[str, bool]]:
    refuse = {"on": False}

    def mirror(tenant, record, earlier):  # the Part 11 database's copy, refusing while `on`
        if refuse["on"]:
            raise Part11Unanswered(f"the Part 11 database did not answer in time (a test): {tenant} audit event "
                                   f"{record['event']['seq']} was not written ({RUNBOOK})")

    return FileProjectStore(tmp_path, audit_mirror=mirror), refuse


def test_a_refused_append_leaves_the_change_without_its_event_and_doing_it_again_does_not_add_it(tmp_path):
    store, refuse = _refusing(tmp_path)
    ws = Workspace(store, "t1", "p1")
    ws.commit(ArtifactKind.BRIEF, "main", {"dose": 50}, actor="u", reason="first")
    refuse["on"] = True
    with pytest.raises(Part11Unanswered):
        ws.commit(ArtifactKind.BRIEF, "main", {"dose": 100}, actor="u", reason="strength corrected")
    refuse["on"] = False
    again = ws.commit(ArtifactKind.BRIEF, "main", {"dose": 100}, actor="u", reason="strength corrected")
    assert again.version == 2  # stored by the commit whose append was refused; doing it again returns it
    events = ws.store.audit("t1").records()
    assert [r.event.resource_id for r in events] == ["p1/main@v1"]  # v2 has no event, and doing it again added none

    refuse["on"] = True
    with pytest.raises(Part11Unanswered):
        ws.approve(again.ref, by="u")
    refuse["on"] = False
    ws.approve(again.ref, by="u")
    approvals = [r for r in ws.store.audit("t1").records() if r.event.action == "artifact.approve"]
    assert len(ws.approvals_of(again.ref)) == 2 and len(approvals) == 1  # the first approval stays without its event


_STORED_FIRST: dict[str, tuple[Callable[[FileProjectStore], Any], Callable[[Any], Any], Callable[[Any], Any]]] = {
    "DataPermissions.set": (
        lambda store: DataPermissions(store, "t1"),
        lambda dp: dp.set(in_house_only=False, services={"groq": {"reference": "DPA-1"}}, by="u", reason="the client's DPA"),
        lambda dp: (dp.doc()["in_house_only"], sorted(dp.doc()["services"]))),
    "DataRoomStore.decide": (
        lambda store: DataRoomStore(Workspace(store, "t1", "p1")),
        lambda room: room.decide("d-1", "o-2", by="u", reason="the second reading"),
        lambda room: sorted(room.decisions())),
}


@pytest.mark.parametrize("writer", [w for w in STORED_FIRST_EXAMPLES if w in _STORED_FIRST])
def test_more_writers_that_store_their_change_first_keep_it_without_its_event_when_the_append_is_refused(tmp_path, writer):
    store, refuse = _refusing(tmp_path)
    make, act, state = _STORED_FIRST[writer]
    subject = make(store)
    before = state(subject)
    refuse["on"] = True
    with pytest.raises(Part11Unanswered):
        act(subject)
    assert state(subject) != before, writer  # the change is in place
    assert store.audit("t1").records() == [], writer  # and no event in the chain: QA has a deviation to record


def test_while_a_company_is_stopped_each_attempt_of_an_action_that_stores_first_stores_its_change(tmp_path):
    stopped = {"on": False}

    def mirror(tenant, record, earlier):  # the database holds an event the file chain lacks: every append is refused
        if stopped["on"]:
            seq = record["event"]["seq"]
            raise Part11Error(f"the database already holds {tenant} audit event {seq}, the file chain is at {seq} ({RUNBOOK})")

    ws = Workspace(FileProjectStore(tmp_path, audit_mirror=mirror), "t1", "p1")
    ws.commit(ArtifactKind.BRIEF, "main", {"dose": 50}, actor="u", reason="first")
    stopped["on"] = True
    for dose, person in [(100, "u"), (120, "v")]:  # two people act while the company is stopped
        with pytest.raises(Part11Error, match="already holds"):
            ws.commit(ArtifactKind.BRIEF, "main", {"dose": dose}, actor=person, reason="changed")
    assert [v.version for v in ws.versions(ArtifactKind.BRIEF, "main")] == [1, 2, 3]  # each attempt stored its change
    assert len(ws.store.audit("t1").records()) == 1  # with no event: the runbook must not say these stay stopped
    resumes = " ".join(_runbook().split("## 4.", 1)[1].split())
    assert "every action that writes one, stay stopped" not in resumes  # before: what QA read, and wrong
    assert "an action that stores its change before its audit event (§3.3, most of them) still stores it, then fails" in resumes
    assert "The operator tells that company's people not to act until QA has decided" in resumes
    assert "logged for that company since the stop began, not only the first" in resumes


def _members(store: FileProjectStore, *, owner_and_member: bool = False) -> Memberships:
    members = Memberships(store.root, "t1", store.audit("t1"))
    members.remember("s1", "Ana")
    members.remember("s2", "Sam")
    if owner_and_member:
        members.add("p1", "s1", by="s1", reason="created it")  # its creator, so its owner
        members.add("p1", "s2", by="s1", reason="works on it")
    return members


def _archived(store: FileProjectStore) -> ProjectArchive:
    archive = ProjectArchive(store.root, "t1", store.audit("t1"))
    archive.archive("p1", by="u", reason="the study ended")
    return archive


_EVENT_FIRST: dict[str, tuple[Callable[[FileProjectStore], Any], Callable[[Any], Any], Callable[[Any], Any]]] = {
    "Memberships.add": (
        _members,
        lambda m: m.add("p1", "s2", by="s1", reason="works on it"),
        lambda m: [x.subject for x in m.members("p1")]),
    "Memberships.set_owner": (
        lambda store: _members(store, owner_and_member=True),
        lambda m: m.set_owner("p1", "s2", by="admin", reason="Ana moved to another team"),
        lambda m: m.owner("p1")),
    "Memberships.remove": (
        lambda store: _members(store, owner_and_member=True),
        lambda m: m.remove("p1", "s2", by="s1", reason="left the project"),
        lambda m: [x.subject for x in m.members("p1")]),
    "ProjectArchive.archive": (
        lambda store: ProjectArchive(store.root, "t1", store.audit("t1")),
        lambda a: a.archive("p1", by="u", reason="the study ended"),
        lambda a: sorted(a.archived())),
    "ProjectArchive.restore": (
        _archived,
        lambda a: a.restore("p1", by="u", reason="the study resumed"),
        lambda a: sorted(a.archived())),
}


@pytest.mark.parametrize("writer", WRITES_EVENT_FIRST)
def test_a_writer_the_runbook_names_as_writing_its_event_first_leaves_no_change_when_the_append_is_refused(tmp_path, writer):
    store, refuse = _refusing(tmp_path)
    make, act, state = _EVENT_FIRST[writer]
    subject = make(store)
    before, events = state(subject), len(store.audit("t1").records())
    refuse["on"] = True
    with pytest.raises(Part11Unanswered):
        act(subject)
    assert state(subject) == before and len(store.audit("t1").records()) == events, writer  # nothing happened
    refuse["on"] = False
    act(subject)  # done again, it happens, with its event
    assert state(subject) != before and len(store.audit("t1").records()) == events + 1, writer


def test_the_runbook_tells_qa_to_check_every_failed_action_but_the_writers_that_write_their_event_first():
    runbook = _runbook()
    checks = runbook.split("## 3.", 1)[1].split("## 4.", 1)[0]
    listed = checks.split("Five writers are tested to write their audit event before their change", 1)[1].split("\n\n", 1)[0]
    assert tuple(re.findall(r"^\s+- `([^`]+)`", listed, re.MULTILINE)) == WRITES_EVENT_FIRST  # each checked above
    words = " ".join(checks.split())
    assert "Most actions write their audit event before their change" not in words  # before: the reverse, and wrong
    assert "most store their change before their audit event" in words and "not the whole list" in words
    assert all(f"`{w}`" in runbook for w in STORED_FIRST_EXAMPLES)
    resumes = " ".join(runbook.split("## 4.", 1)[1].split())
    assert "for every other action, QA checks whether its change is in place" in resumes
    assert "may have left its change in place with no event" in resumes and "does not add the missing event" in resumes
    holds = resumes.split("**The database holds an event the file chain lacks, at or past its last event**", 1)[1]
    holds = holds.split("- **", 1)[0]
    # a writer that writes its event first stopped at its failed append: the database's event is of nothing that happened
    assert "its write failed after the database took the event" in holds
    assert "for one of the five that write their event first (§3.3), for `settings_rewrite` and for a signature, the " \
           "action stopped" in holds
    assert "the database event records something that did not happen" in holds
    assert "its last lines removed after both chains held them: the write went through" in holds  # not a failed write
    assert "it must never copy an event that records something that did not happen" in holds  # OJ17 (b)


def test_the_runbook_says_only_already_holds_and_does_not_link_stop_a_companys_writes():
    """A difference below the file chain's last event (a line removed within it, a line edited) is reported by verify
    and stops no write (services/api/tests/test_part11_postgres.py checks it on PostgreSQL); the runbook must not
    tell the operator to stop that company's people, nor QA that its event records something that did not happen."""
    resumes = " ".join(_runbook().split("## 4.", 1)[1].split())
    assert 'stop only when they fail with "already holds" or "does not link"' in resumes.split("- **", 1)[0]
    holds = resumes.split("**The database holds an event the file chain lacks, at or past its last event**", 1)[1]
    assert holds.startswith(' (every write of the company fails with "already holds", or verify reports a database '
                            "event N above the file chain's last event)")  # before: any event verify reports
    links = resumes.split("**The file chain does not link to the database's chain**", 1)[1]
    assert links.startswith(' (every write of the company fails with "does not link")')  # before: or verify's "differs"
    nothing = resumes.split("**A difference that stops nothing**", 1)[1].split("- **", 1)[0]
    assert "with N below the file chain's last event, or `<company>: file audit event K differs" in nothing
    assert "The company's writes go on" in nothing and "stay stopped" not in nothing
    assert "its action happened as that event says" in nothing


def test_the_runbook_sends_qa_to_the_commands_log_and_names_the_rewrite_as_writing_its_events_first():
    """The two commands run on the server that write audit events (keycloak.sh connect, settings_rewrite) keep the
    store's lines in commands.log (services/api/tests/test_api_log.py), not api.log: QA searches it too, and a command
    run before it was kept leaves no line to find. The rewrite writes its events before its change (services/api/tests/
    test_admin_platform.py): a database event of it whose write failed records a rewrite that did not happen."""
    runbook = _runbook()
    errors = " ".join(runbook.split("## 2.", 1)[1].split("## 3.", 1)[0].split())
    assert "`keycloak.sh connect` and `python -m modeler_api.settings_rewrite`, show them on the operator's terminal " \
           "and append them to `$MODELER_LOGS/commands.log`" in errors  # before: "a command's own output", kept nowhere
    assert "QA reads the API's logs from the newest one named before the failure on, and `commands.log`" in errors
    assert "Nothing renames or empties a log, so every line is in the log of the API that wrote it" in errors
    checks = " ".join(runbook.split("## 3.", 1)[1].split("## 4.", 1)[0].split())
    found = checks.split("is not in the file chain: see", 1)[1].split("an audit write may still be in flight", 1)[0]
    assert "in the API's logs and `commands.log` (§2): if one has the same N" in found
    assert "or the output of a command that writes audit events (`keycloak.sh connect`, `settings_rewrite`) run " \
           "before its lines were kept in `commands.log`" in found  # before: no line meant a lost line or a change
    assert "(`python -m modeler_api.settings_rewrite`, action `admin.agent.rewrite`) writes all its events before it " \
           "rewrites any setting" in checks and "those events, too, record a rewrite that did not happen" in checks
    resumes = " ".join(runbook.split("## 4.", 1)[1].split())
    assert "an action of the five that write their audit event first (§3.3), or `settings_rewrite`, did not happen" in resumes
    assert "in the API's logs from the stop on and `commands.log` (§2): they all name the same N" in resumes
