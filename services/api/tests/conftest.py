"""API test fixtures. Settings are replaced through `modeler_api.config.use_settings`, never by patching a router module
(docs/ARCHITECTURE_BOUNDARIES.md, rule B5; `tests/architecture/test_config_reads.py` checks it)."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import ExitStack

import pytest

from modeler_api.auth import _configured_verifier
from modeler_api.config import Settings, reload_settings, use_settings


@pytest.fixture(autouse=True)
def _settings_from_this_tests_environment():
    """Each test reads MODELER_* afresh, so a `monkeypatch.setenv` in one test never leaks into the next; nor does the
    verifier built from them."""
    reload_settings()
    _configured_verifier.cache_clear()
    yield
    reload_settings()
    _configured_verifier.cache_clear()


@pytest.fixture(autouse=True)
def _no_job_starter_left_by_another_test():
    """`jobs.started_by` is set by the intake loops on the thread that runs them (a job's own thread in the API); a test
    that runs a loop on its own thread would leave its person set for every later test (T94: the suite in reversed
    order failed `test_a_job_knows_who_started_it_and_each_agent_run_records_it`)."""
    from modeler_api import jobs

    token = jobs.started_by.set(None)
    yield
    jobs.started_by.reset(token)


@pytest.fixture(autouse=True)
def _intake_pipeline_legacy_unless_asked(monkeypatch):
    """The suite runs the legacy intake (contracts 2026-11-12 §2): several tests script the A4 model turn by turn, and a
    second consumer of that model (the intake pipeline's table mapper) would take their turns, while a second background
    job would append audit events between their assertions. A test of the pipeline asks for it:
    `api_settings(..., intake_pipeline="both")` (init arguments win over the environment)."""
    monkeypatch.setenv("MODELER_INTAKE_PIPELINE", "legacy")
    reload_settings()


@pytest.fixture
def api_settings() -> Iterator[Callable[..., Settings]]:
    """`api_settings(read_root=..., execution_backend="local")`: the API runs with these settings for this test."""
    with ExitStack() as stack:
        yield lambda **fields: stack.enter_context(use_settings(Settings(**fields)))


@pytest.fixture(autouse=True)
def _typed_answers_are_the_handlers_answers(monkeypatch):
    """Phase 6 types the answers as they are (docs/plans/2026-10-08-phase-6-contracts.md): a response model may not drop,
    add or coerce anything the handler returned. Every JSON answer in these tests is compared with the handler's own
    return value, serialized without a model; any difference fails the test that made the request."""
    import json

    from fastapi import routing
    from fastapi.encoders import jsonable_encoder

    original = routing.serialize_response
    differences: list[str] = []

    def canonical(value) -> str:
        if isinstance(value, bytes | bytearray):
            value = json.loads(value)
        return json.dumps(value, sort_keys=True, ensure_ascii=False)

    async def checked(**kwargs):
        served = await original(**kwargs)
        if kwargs.get("field") is not None:
            returned = canonical(jsonable_encoder(kwargs["response_content"]))
            if canonical(served) != returned:
                differences.append(f"served {canonical(served)[:400]}\nreturned {returned[:400]}")
        return served

    monkeypatch.setattr(routing, "serialize_response", checked)
    yield
    assert not differences, "a response model changed the handler's answer:\n" + "\n\n".join(differences)


@pytest.fixture(autouse=True)
def _structured_sources_stay_offline(monkeypatch):
    """No test reaches PubChem, openFDA or ChEMBL (plan 2026-11-05 §3.3): each refuses the connection, unless a test
    answers from the recorded answers (`modeler_agents.evals.structured_answers`)."""
    from modeler_agents.evals import structured_answers
    from modeler_api import agent_jobs

    offline = ("pubchem.ncbi.nlm.nih.gov", "api.fda.gov", "www.ebi.ac.uk")
    monkeypatch.setattr(agent_jobs, "structured_clients", lambda: structured_answers.clients(unreachable=offline))


@pytest.fixture(autouse=True)
def offline_model_check(monkeypatch):
    """No test asks a provider whether it serves a model (plan 2026-11-28-one-journey P21): saving an agent's model with
    an active key checks it through `agent_jobs.check_model`, answered here "not checked", so the setting is saved as
    before. A test of the check asks for this fixture by name and gets the real function, its providers faked."""
    from modeler_api import agent_jobs

    real = agent_jobs.check_model
    monkeypatch.setattr(agent_jobs, "check_model",
                        lambda provider, model, fields: (None, f"{agent_jobs.NOT_CHECKED}: no provider is asked in tests"))
    return real


@pytest.fixture(autouse=True)
def _readings_start_at_once(monkeypatch):
    """The reading job waits a few seconds for the rest of a delivery sent in batches (plan 2026-11-10, R4 review);
    in tests every upload is one request, so it starts at once."""
    from modeler_api import intake_jobs

    monkeypatch.setattr(intake_jobs, "SETTLE_S", 0.0)
