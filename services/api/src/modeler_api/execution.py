"""The API's one seam to the orchestrator (docs/ARCHITECTURE_BOUNDARIES.md, rule B4; `[seams]` in boundaries.toml).

Routers ask for a `CampaignRunner` (`runner: RunnerDep`) and never import the orchestrator; tests override
`get_campaign_runner`. The orchestrator is imported on first use, so importing the API stays light.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends

from modeler_contracts.ports import CampaignRunner


def get_campaign_runner() -> CampaignRunner:
    from modeler_orchestrator.campaign_runner import LocalCampaignRunner

    return LocalCampaignRunner()


RunnerDep = Annotated[CampaignRunner, Depends(get_campaign_runner)]


def development_engine_command() -> str:
    """The engine a development checkout runs when MODELER_ENGINE_COMMAND is unset (its stub engine, a software
    fixture): the orchestrator's own answer, asked through this seam (System status, R-N08)."""
    from modeler_orchestrator.local_runner import development_engine

    return development_engine()


def interrupt_orphaned_campaigns(read_root: str) -> int:
    """At the API's start: campaigns a stopped API left QUEUED or RUNNING are marked FAILED with the next action."""
    from modeler_orchestrator.local_runner import interrupt_orphaned_campaigns as _interrupt

    return _interrupt(read_root)
