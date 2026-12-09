"""Modeler One API (v1): the app, its middleware and its routers.

The system routes (health, snapshot preview F-101, M15 validation F-401, run submission F-102) are in
``modeler_api.system_api``.
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from modeler_api import agent_jobs, dataroom_runs
from modeler_api.admin_api import router as admin_router
from modeler_api.archive_api import router as archive_router
from modeler_api.brief_api import router as brief_router
from modeler_api.campaign_api import router as campaign_router
from modeler_api.client_api import router as client_router
from modeler_api.config import check_auth, check_part11, get_settings
from modeler_api.dataroom_api import router as dataroom_router
from modeler_api.deps import get_project_store
from modeler_api.escalations import router as escalations_router
from modeler_api.evidence_api import router as evidence_router
from modeler_api.inputs_api import router as inputs_router
from modeler_api.members_api import router as members_router
from modeler_api.ownership import owner_guard
from modeler_api.plan_api import router as plan_router
from modeler_api.project_api import router as project_router
from modeler_api.read_api import router as read_router
from modeler_api.requirements_api import router as requirements_router
from modeler_api.results_api import router as results_router
from modeler_api.signatures_api import router as signatures_router
from modeler_api.slots_api import router as slots_router
from modeler_api.system_api import router as system_router
from modeler_api.write_api import router as write_router
from modeler_contracts.runtime import runtime_env

_log = logging.getLogger(__name__)


@asynccontextmanager
async def _lifespan(_app: FastAPI) -> AsyncIterator[None]:
    # A pilot or production deployment refuses to start without its engine settings: no default engine, no placeholder
    # digest, an explicit object store (modeler_contracts.runtime); production also refuses the DEV verifier.
    runtime = runtime_env()
    runtime.check_production()
    check_auth(get_settings(), runtime)
    check_part11(get_settings(), runtime)
    # why the agents are off, by the setting to change, in the server's log (a project's pages say it in words)
    agent_jobs.log_agents_status()
    # the Data room's paused runs resume by themselves after a restart too: a timer for each (plan 2026-11-24 §4)
    _pick_up_paused_runs()
    _interrupt_orphaned_campaigns()
    yield


def _pick_up_paused_runs() -> None:
    settings = get_settings()
    if not settings.read_root:
        return
    try:
        found = dataroom_runs.pick_up(get_project_store(settings))
    except OSError as exc:          # the store unreadable at the start: the API still starts, and says why
        _log.warning("the Data room's paused runs were not picked up: %s", exc)
        return
    if found:
        _log.info("%d paused Data room runs will resume by themselves", found)


def _interrupt_orphaned_campaigns() -> None:
    """A campaign left RUNNING by a stopped API has no thread: it is marked FAILED, with the next action, never stuck."""
    from modeler_api.execution import interrupt_orphaned_campaigns

    settings = get_settings()
    if not settings.read_root:
        return
    try:
        marked = interrupt_orphaned_campaigns(settings.read_root)
    except Exception as exc:  # noqa: BLE001 - this check never stops the API from starting
        _log.warning("campaigns left running were not checked: %s", exc)
        return
    if marked:
        _log.warning("%d campaigns were running when the API stopped: marked FAILED (interrupted)", marked)


app = FastAPI(title="Modeler One API", version="0.1.0", lifespan=_lifespan)

# The web app calls the API directly from the browser for client-side writes (a separate origin), so CORS is
# part of the single-node stack. Explicit origins in production; any localhost origin under dev auth. Read once, when
# uvicorn imports `modeler_api.main:app` (the one read outside a request; it goes through the same seam).
_cors = get_settings()
_origins = [o.strip() for o in _cors.cors_origins.split(",") if o.strip()]
if _origins:
    app.add_middleware(CORSMiddleware, allow_origins=_origins, allow_methods=["*"], allow_headers=["*"])
elif _cors.dev_auth:
    # dev only: any origin (localhost, 127.0.0.1, a LAN/Tailscale IP). Safe because auth is bearer-token, not
    # cookie-based, so allow_credentials stays false. Set MODELER_CORS_ORIGINS explicitly outside dev.
    app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

# The routers whose routes act on a project: only its owner changes it, a reviewer may sign it (`ownership`).
OWNER_ONLY_WRITES = [Depends(owner_guard)]

app.include_router(escalations_router)
app.include_router(signatures_router, dependencies=OWNER_ONLY_WRITES)
app.include_router(campaign_router, dependencies=OWNER_ONLY_WRITES)
app.include_router(results_router)
app.include_router(read_router)
app.include_router(write_router, dependencies=OWNER_ONLY_WRITES)
app.include_router(project_router, dependencies=OWNER_ONLY_WRITES)
app.include_router(brief_router, dependencies=OWNER_ONLY_WRITES)
app.include_router(requirements_router, dependencies=OWNER_ONLY_WRITES)
app.include_router(evidence_router, dependencies=OWNER_ONLY_WRITES)
app.include_router(client_router, dependencies=OWNER_ONLY_WRITES)
app.include_router(inputs_router, dependencies=OWNER_ONLY_WRITES)
app.include_router(dataroom_router, dependencies=OWNER_ONLY_WRITES)
app.include_router(plan_router, dependencies=OWNER_ONLY_WRITES)
app.include_router(slots_router, dependencies=OWNER_ONLY_WRITES)
app.include_router(system_router)
app.include_router(members_router, dependencies=OWNER_ONLY_WRITES)
app.include_router(archive_router, dependencies=OWNER_ONLY_WRITES)
app.include_router(admin_router)
