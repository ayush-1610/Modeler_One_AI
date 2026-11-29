"""One project's artifacts: commit, approve, staleness, impact preview, phase status, history (plan §13).

Rules:
- A commit creates the next version of an artifact; re-committing identical content with identical upstream refs is a
  no-op (returns the current version), so deterministic re-derivation does not create empty versions.
- A version is STALE when any upstream version it names is no longer the latest of its artifact, or is itself stale.
  Staleness is computed, never stored: it cannot drift from the facts.
- Approval binds a version's content hash. A stale or superseded version cannot be approved.
- Every commit and approval is an audit event on the tenant's hash chain.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from modeler_project.artifacts import (
    PHASE_OF,
    Approval,
    ArtifactKind,
    ArtifactRef,
    ArtifactStatus,
    ArtifactVersion,
    content_sha256,
)
from modeler_project.diff import Change, diff
from modeler_project.store import ProjectStore
from pbpk_domain.atomic_io import file_lock

# What a change upstream means for each kind of dependent (plan §13.3).
_EFFECT = {
    ArtifactKind.BRIEF: "re-review the brief",
    ArtifactKind.REQUIREMENTS: "the data checklist is re-derived (automatic)",
    ArtifactKind.FEASIBILITY: "re-run the feasibility check (automatic)",
    ArtifactKind.EVIDENCE: "re-review the evidence",
    ArtifactKind.ACCESS_REQUEST: "none (a request for a paper)",
    ArtifactKind.DATASET: "re-review the dataset",
    ArtifactKind.CLIENT_SUBMISSION: "re-review the client data and its reconciliation",
    ArtifactKind.DISSOLUTION: "re-fit the release model (automatic), then re-review",
    ArtifactKind.CPF: "re-assemble the CPF (automatic, new version)",
    ArtifactKind.STUDY_CATALOG: "re-assemble the study catalog (automatic)",
    ArtifactKind.READINESS: "re-run the S0 readiness check",
    ArtifactKind.MODEL_PLAN: "review on the canvas",
    ArtifactKind.MAP: "regenerate the MAP from the plan",
    ArtifactKind.CAMPAIGN: "results stale: continue (re-run the affected stages) or restart",
    ArtifactKind.DOCUMENT: "none (documents are immutable)",
}


@dataclass(frozen=True)
class StaleItem:
    ref: ArtifactRef
    reasons: tuple[str, ...]


@dataclass(frozen=True)
class ImpactItem:
    ref: ArtifactRef
    status: ArtifactStatus
    effect: str
    needs_signature: bool   # an approved/signed version will be superseded and must be signed again


@dataclass(frozen=True)
class ImpactReport:
    target: ArtifactRef | None          # the version that would be replaced (None: a new artifact)
    changes: tuple[Change, ...]
    affected: tuple[ImpactItem, ...]
    notes: tuple[str, ...] = field(default_factory=tuple)

    @property
    def unchanged(self) -> bool:
        return not self.changes


class Workspace:
    """The artifacts of one project of one tenant."""

    def __init__(self, store: ProjectStore, tenant_id: str, project_id: str):
        self.store = store
        self.tenant_id = tenant_id
        self.project_id = project_id

    # --- reads ------------------------------------------------------------------------------------------------

    def versions(self, kind: ArtifactKind, artifact_id: str) -> list[ArtifactVersion]:
        return self.store.versions(self.tenant_id, self.project_id, kind, artifact_id)

    def latest(self, kind: ArtifactKind, artifact_id: str) -> ArtifactVersion | None:
        versions = self.versions(kind, artifact_id)
        return versions[-1] if versions else None

    def get(self, ref: ArtifactRef) -> ArtifactVersion | None:
        versions = self.versions(ref.kind, ref.id)
        return versions[ref.version - 1] if 0 < ref.version <= len(versions) else None

    def list(self, kind: ArtifactKind | None = None) -> list[ArtifactVersion]:
        """The latest version of every artifact (of `kind`)."""
        out = []
        for k, artifact_id in self.store.keys(self.tenant_id, self.project_id, kind):
            latest = self.latest(k, artifact_id)
            if latest is not None:
                out.append(latest)
        return out

    def approvals_of(self, ref: ArtifactRef) -> list[Approval]:
        return [a for a in self.store.approvals(self.tenant_id, self.project_id) if a.ref == ref]

    # --- commit and approve -----------------------------------------------------------------------------------

    @contextmanager
    def editing(self, kind: ArtifactKind, artifact_id: str) -> Iterator[None]:
        """One read-modify-write of an artifact at a time, across threads and workers. A change that reads the latest
        version, changes it and commits the next one holds this for the whole of it; without it two changes a moment
        apart both read one version and the later commit silently drops the other's change. A store with no file root
        (in memory) is used by one process, and is not locked. Not reentrant."""
        root = getattr(self.store, "root", None)
        if root is None:
            yield
            return
        with file_lock(Path(root) / self.tenant_id / "projects" / self.project_id / "edits" / f"{kind.value}-{artifact_id}"):
            yield


    def commit(self, kind: ArtifactKind, artifact_id: str, content: dict[str, Any], *,
               derived_from: Iterable[ArtifactRef] = (), actor: str, reason: str,
               request_id: str | None = None) -> ArtifactVersion:
        """Store `content` as the next version of the artifact (or return the current one if nothing changed)."""
        upstream = tuple(derived_from)
        latest = self.latest(kind, artifact_id)
        if latest is not None and latest.sha256 == content_sha256(content) and latest.derived_from == upstream:
            return latest
        if latest is not None and not reason.strip():
            raise ValueError(f"{kind.value}/{artifact_id}: a new version needs a reason")
        version = ArtifactVersion.create(
            kind=kind, id=artifact_id, version=(latest.version + 1) if latest else 1, content=content,
            derived_from=upstream, created_by=actor, reason=reason,
        )
        self.store.put(self.tenant_id, self.project_id, version)
        self.store.audit(self.tenant_id).append(
            actor=actor, action="artifact.revise" if latest else "artifact.create", resource_type=kind.value,
            resource_id=f"{self.project_id}/{artifact_id}@v{version.version}",
            before=latest.sha256 if latest else None, after=version.sha256, reason=reason or None, request_id=request_id,
        )
        return version

    def approve(self, ref: ArtifactRef, *, by: str, printed_name: str = "", meaning: str = "Reviewed",
                signature_id: str | None = None, note: str = "", request_id: str | None = None) -> Approval:
        version = self.get(ref)
        if version is None:
            raise KeyError(f"no such version: {ref.label()}")
        status = self.status(version)
        if status is ArtifactStatus.SUPERSEDED:
            raise ValueError(f"{ref.label()} is superseded; approve the latest version")
        if status is ArtifactStatus.STALE:
            reasons = "; ".join(self.stale_reasons(version))
            raise ValueError(f"{ref.label()} is stale ({reasons}); bring it up to date before approving")
        approval = Approval(ref=ref, record_sha256=version.sha256, meaning=meaning, by=by, printed_name=printed_name,
                            signature_id=signature_id, note=note)
        self.store.add_approval(self.tenant_id, self.project_id, approval)
        self.store.audit(self.tenant_id).append(
            actor=by, action="artifact.approve", resource_type=ref.kind.value,
            resource_id=f"{self.project_id}/{ref.id}@v{ref.version}", after=version.sha256,
            reason=f"{meaning}{f': {note}' if note else ''}", request_id=request_id,
        )
        return approval

    # --- status and staleness ---------------------------------------------------------------------------------

    def stale_reasons(self, version: ArtifactVersion, _seen: frozenset | None = None) -> list[str]:
        seen = (_seen or frozenset()) | {version.ref.key}
        reasons: list[str] = []
        for up in version.derived_from:
            latest = self.latest(up.kind, up.id)
            if latest is None:
                reasons.append(f"{up.label()} no longer exists")
            elif latest.version > up.version:
                why = f" ({latest.reason})" if latest.reason else ""
                reasons.append(f"{up.kind.value}/{up.id} changed: v{up.version} → v{latest.version}{why}")
            elif up.key not in seen and self.stale_reasons(latest, seen):
                reasons.append(f"{up.label()} is itself stale")
        return reasons

    def status(self, version: ArtifactVersion) -> ArtifactStatus:
        latest = self.latest(version.kind, version.id)
        if latest is not None and latest.version > version.version:
            return ArtifactStatus.SUPERSEDED
        if self.stale_reasons(version):
            return ArtifactStatus.STALE
        if any(a.record_sha256 == version.sha256 for a in self.approvals_of(version.ref)):
            return ArtifactStatus.APPROVED
        return ArtifactStatus.DRAFT

    def stale(self) -> list[StaleItem]:
        out = []
        for version in self.list():
            reasons = self.stale_reasons(version)
            if reasons:
                out.append(StaleItem(ref=version.ref, reasons=tuple(reasons)))
        return out

    # --- dependents and impact --------------------------------------------------------------------------------

    def dependents(self, kind: ArtifactKind, artifact_id: str) -> list[ArtifactVersion]:
        """Latest versions that name any version of (kind, id) upstream, directly."""
        return [v for v in self.list() if any(up.key == (kind, artifact_id) for up in v.derived_from)]

    def impact(self, kind: ArtifactKind, artifact_id: str, new_content: dict[str, Any]) -> ImpactReport:
        """What saving `new_content` as the next version would change, without saving it (plan §13.2)."""
        latest = self.latest(kind, artifact_id)
        changes = tuple(diff(latest.content if latest else {}, new_content))
        if latest is None:
            return ImpactReport(target=None, changes=changes, affected=(), notes=("a new artifact: nothing depends on it yet",))
        if not changes:
            return ImpactReport(target=latest.ref, changes=(), affected=(), notes=("no change",))
        return ImpactReport(target=latest.ref, changes=changes, affected=self.downstream([(kind, artifact_id)]))

    def downstream(self, keys: Iterable[tuple[ArtifactKind, str]]) -> tuple[ImpactItem, ...]:
        """Every latest version downstream of `keys` (their dependents, theirs, and so on: breadth first, each once),
        with what a change upstream means for it. The keys themselves are not listed."""
        affected: list[ImpactItem] = []
        queue = list(dict.fromkeys(keys))
        visited = set(queue)
        while queue:
            key = queue.pop(0)
            for dep in self.dependents(*key):
                if dep.ref.key in visited:
                    continue
                visited.add(dep.ref.key)
                affected.append(self.impact_item(dep))
                queue.append(dep.ref.key)
        return tuple(affected)

    def impact_item(self, version: ArtifactVersion) -> ImpactItem:
        """What a change upstream of `version` means for it: its status, the effect (plan §13.3), and whether a signed
        or approved version must be signed again."""
        status = self.status(version)
        signed = any(a.signature_id for a in self.approvals_of(version.ref) if a.record_sha256 == version.sha256)
        approved = status is ArtifactStatus.APPROVED
        effect = _EFFECT.get(version.kind, "review")
        if version.kind is ArtifactKind.MAP and approved:
            effect = "superseded when revised: the new version must be signed; campaigns bound to it are invalidated"
        return ImpactItem(ref=version.ref, status=status, effect=effect, needs_signature=signed or (
            approved and version.kind in (ArtifactKind.MAP, ArtifactKind.MODEL_PLAN)))

    def history(self, kind: ArtifactKind, artifact_id: str) -> list[dict[str, Any]]:
        """Every version with its status, approvals and the field changes from the previous version.

        The versions and the project's approvals are read once: O(V) in the versions. Every version but the last is
        superseded by it (versions are numbered without gaps, `commit`), so only the last needs its staleness worked out.
        It was O(V²): each row's `status` and `approvals_of` read every version and every approval again (the audit of
        2026-11-28 measured the brief's history at 12 s for 200 versions and 96 s for 500; each Start save adds one)."""
        versions = self.versions(kind, artifact_id)
        approvals: dict[ArtifactRef, list[Approval]] = {}
        for a in self.store.approvals(self.tenant_id, self.project_id):
            approvals.setdefault(a.ref, []).append(a)
        rows = []
        previous: dict[str, Any] = {}
        for i, version in enumerate(versions):
            approved = approvals.get(version.ref, [])
            if i < len(versions) - 1:
                status = ArtifactStatus.SUPERSEDED
            elif self.stale_reasons(version):
                status = ArtifactStatus.STALE
            elif any(a.record_sha256 == version.sha256 for a in approved):
                status = ArtifactStatus.APPROVED
            else:
                status = ArtifactStatus.DRAFT
            rows.append({
                "ref": version.ref,
                "sha256": version.sha256,
                "status": status,
                "created_at": version.created_at,
                "created_by": version.created_by,
                "reason": version.reason,
                "phase": PHASE_OF[kind],
                "approvals": approved,
                "changes": diff(previous, version.content),
            })
            previous = version.content
        return rows
