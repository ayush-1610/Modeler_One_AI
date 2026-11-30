"""The agents' public sources go through the platform's cache of their answers (plan 2026-11-28 phase 3; D4, R8):
PubChem, openFDA and ChEMBL for the compound's values, Europe PMC and the web search for A2's literature."""

from __future__ import annotations

import pytest

from modeler_api import agent_jobs

# the API tests answer the sources offline (conftest replaces `structured_clients`); the function itself is read here
STRUCTURED_CLIENTS = agent_jobs.structured_clients

pytestmark = pytest.mark.req("T-22")


def test_the_sources_go_through_the_platforms_cache_under_the_read_root(tmp_path, api_settings):
    from modeler_agents.public_cache import CachedTransport

    api_settings(read_root=str(tmp_path))
    pubchem, openfda, chembl = STRUCTURED_CLIENTS()
    for client, source in ((pubchem, "pubchem"), (openfda, "openfda"), (chembl, "chembl")):
        transport = client._transport
        assert isinstance(transport, CachedTransport) and transport.source == source
        assert transport.root == tmp_path / "_platform" / "public_cache"
    assert agent_jobs.public_transport("europe_pmc").source == "europe_pmc"
    assert agent_jobs.public_transport("web_search").source == "web_search"


def test_with_no_read_root_the_sources_are_asked_directly_as_before(api_settings):
    api_settings(read_root="")
    assert agent_jobs.public_transport("pubchem") is None
    assert all(c._transport is None for c in STRUCTURED_CLIENTS())
