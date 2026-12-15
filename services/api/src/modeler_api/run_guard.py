"""What a campaign start checks before anything runs (run integrity, 2026-10-18).

The MAP is the signed contract the campaign follows (MS-01; ICH M15). A pilot or production deployment starts a
campaign only on a MAP a person signed for that project: the MAP document itself (Approve and Sign in the model plan,
P5), or an approval signature recorded on its exact bytes (`campaign:prepare` followed by a `map_approval` signature;
every signature is an audit event, `modeler_api.part11.record_signature`). Either signature must be recorded under the
project the campaign starts in (T65): another project's signature on the same MAP does not count. A development
deployment (tests, the reference runs in CI) may start an unsigned one: its DEV verifier signs nothing that counts.

The signed MAP also fixes each stage's time: MS-01's share of the campaign budget the person set in the plan. Outside
development a start cannot override it stage by stage (the owner's decision, 2026-10-18); a campaign that needs more
time gets a larger budget in the plan, signed again.

And the campaign runs on the parameters its MAP signed (D-36, 2026-10-19): the CPF handed to the run has the values,
units, fit stages, bounds and plausibility ranges the MAP's parameter table records. Outside development a CPF that
departs from it is refused; a development run records the differences at S0.

One campaign of a project runs at a time (PD-01, 2026-12-15), in every deployment: a campaign that is queued, running, or
stopped for a person's decision or signature holds the next start back until it ends. The check and the new campaign's
first record are one step (`one_campaign_at_a_time`), so two presses together start one.
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING
from urllib.parse import unquote, urlparse

from fastapi import HTTPException

from modeler_contracts.runtime import runtime_env

if TYPE_CHECKING:
    from modeler_api.config import Settings


def _map_bytes(map_uri: str) -> bytes | None:
    return _file_bytes(map_uri)


def _file_bytes(uri: str) -> bytes | None:
    parsed = urlparse(uri)
    if parsed.scheme != "file":
        return None
    path = Path(unquote(parsed.path))
    return path.read_bytes() if path.is_file() else None


def prep_folder(project_id: str, name: str) -> str:
    """Where a project stages a campaign's inputs (`campaign:prepare`, `plan:sign`), under the tenant's root. The
    project is in the path, so two projects' staged MAPs never share a folder and a MAP's approval can be checked
    against the bytes its own project staged (T65)."""
    return f"prep/{project_id}/{name}"


def staged_map(settings: Settings, tenant_id: str, project_id: str, sha256: str) -> bool:
    """Whether the project staged a MAP whose bytes hash to `sha256` (`prep/{project_id}/*/map.json`)."""
    if not settings.read_root:
        return False
    folder = Path(settings.read_root) / tenant_id / prep_folder(project_id, "")
    return any(hashlib.sha256(path.read_bytes()).hexdigest() == sha256 for path in folder.glob("*/map.json")
               if path.is_file())


def _staged_map_file(settings: Settings, tenant_id: str, uri: str) -> bool:
    """Whether `uri` is a MAP the server staged: a `map.json` under the tenant's `prep/`, where only `campaign:prepare`
    and `plan:sign` write. A MAP the start reads from anywhere else (an uploaded copy marked SIGNED) is never a signed
    MAP. Which project it belongs to is the signature's to say (`map_signed`), so a model-plan MAP signed before T65,
    staged in the old shared `prep/plan-v{n}/`, still starts in its own project and in no other."""
    parsed = urlparse(uri)
    if parsed.scheme != "file":
        return False
    path = Path(unquote(parsed.path)).resolve()
    return path.name == "map.json" and path.is_relative_to((Path(settings.read_root) / tenant_id / "prep").resolve())


def map_signed(settings: Settings, tenant_id: str, project_id: str, map_uri: str) -> bool:
    """Whether a person signed the MAP at `map_uri` for this project: the MAP is one the server staged (under
    `prep/`), and the audit trail holds a signature recorded
    under the project (its record id starts with "{project_id}/") either on the document's signed content (Approve
    and Sign in the model plan: `map` or `map-deviation`, the signature the document names) or on the file's SHA-256
    (`map_approval`, after `campaign:prepare`). A signature another project gave never counts (T65)."""
    if not map_uri or not settings.read_root or not _staged_map_file(settings, tenant_id, map_uri):
        return False
    data = _map_bytes(map_uri)
    if data is None:
        return False
    from pbpk_domain.campaign.map import MapDocument, MapStatus

    try:
        doc = MapDocument.model_validate_json(data)
    except ValueError:
        return False
    from modeler_project import FileProjectStore

    prefix = f"{project_id}/"
    signature = doc.signature if doc.status is MapStatus.SIGNED else None
    content_sha = doc.content_sha256() if signature is not None else None
    file_sha = hashlib.sha256(data).hexdigest()
    for record in FileProjectStore(settings.read_root).audit(tenant_id).records():
        event = record.event
        if event.action != "signature.create" or not event.resource_id.startswith(prefix):
            continue
        after = event.after or {}
        if event.resource_type == "map_approval" and after.get("record_sha256") == file_sha:
            return True
        if (signature is not None and event.resource_type in ("map", "map-deviation")
                and after.get("record_sha256") == content_sha == signature.content_sha256
                and after.get("signature_id") == signature.signature_id):
            return True
    return False


def require_signed_map(settings: Settings, tenant_id: str, project_id: str, map_uri: str) -> None:
    """409 unless the MAP is signed for this project, on a pilot or production deployment."""
    if runtime_env().deployment_kind == "development":
        return
    if not map_signed(settings, tenant_id, project_id, map_uri):
        raise HTTPException(status_code=409, detail="This campaign's MAP is not signed. Approve and sign it in the model "
                                                    "plan before the campaign can start.")


def require_signed_limits(stage_budgets_seconds: dict[str, int]) -> None:
    """422 when a pilot or production start overrides the signed MAP's stage budgets."""
    if stage_budgets_seconds and runtime_env().deployment_kind != "development":
        raise HTTPException(status_code=422, detail="Each stage's time is its MS-01 share of the budget in the signed MAP, "
                                                    "and a start cannot change it. To give the campaign more time, raise "
                                                    "its budget in the model plan and sign again.")


def require_cpf_matches_map(cpf_uri: str, map_uri: str) -> None:
    """409 when a pilot or production campaign's CPF departs from its signed MAP's parameter table (D-36), or cannot be
    read to check it."""
    if runtime_env().deployment_kind == "development":
        return
    from pbpk_domain.campaign.map import MapDocument, cpf_differences
    from pbpk_domain.cpf import CPF

    cpf_bytes, map_bytes = _file_bytes(cpf_uri), _file_bytes(map_uri) if map_uri else None
    if cpf_bytes is None or map_bytes is None:
        raise HTTPException(status_code=409, detail="The campaign's CPF or MAP could not be read to check that the run uses "
                                                    "the parameters the MAP signed.")
    try:
        differences = cpf_differences(MapDocument.model_validate_json(map_bytes), CPF.model_validate_json(cpf_bytes))
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=f"The campaign's CPF or MAP does not read: {exc}") from exc
    if differences:
        shown = "; ".join(differences[:5]) + (f"; and {len(differences) - 5} more" if len(differences) > 5 else "")
        raise HTTPException(status_code=409, detail="The campaign's CPF is not the one its MAP signed: " + shown + ". Bring "
                                                    "the plan up to date and sign it again, or start the campaign from the "
                                                    "signed MAP's own CPF.")


# a campaign that has not ended, and what it does; `lib/run-plan.ts` says the same before the press
UNDER_WAY = {"QUEUED": "is queued", "RUNNING": "is running",
             "ESCALATED": "waits on a decision: decide it first (a signed abort ends it)",
             "AWAITING_SIGNATURE": "waits on a signature: sign or abort it first"}


@contextmanager
def one_campaign_at_a_time(settings: Settings, tenant_id: str, project_id: str) -> Iterator[None]:
    """Hold the tenant's campaign starts for the block and refuse (409) while a campaign of the project has not ended.
    The block writes the new campaign's first record, so a start waiting for the lock finds it."""
    from modeler_storage.filestore import FileReadStore
    from pbpk_domain.atomic_io import file_lock

    store = FileReadStore(settings.read_root)
    with file_lock(store.root / tenant_id / "campaign-start"):
        for campaign in store.list_campaigns(tenant_id):
            if not isinstance(campaign, dict) or campaign.get("project") != project_id:
                continue
            if why := UNDER_WAY.get(str(campaign.get("status"))):
                raise HTTPException(status_code=409, detail=f"campaign {campaign.get('id')} {why}; one campaign of a "
                                                            "project runs at a time")
        yield
