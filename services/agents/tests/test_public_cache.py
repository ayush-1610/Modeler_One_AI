"""The platform's cache of the public sources' answers (plan 2026-11-28 phase 3; D4, R8): a question already answered is
answered from the cache while it is fresh, each source is asked no faster than its limit, nothing but public answers
is kept, and neither the question's text nor a key is written down. No network: the sending is a stand-in."""

from __future__ import annotations

import gzip
import json
from datetime import UTC, datetime, timedelta

import httpx
import pytest

from modeler_agents.public_cache import NOT_FOUND_TTL, POLICIES, CachedTransport, request_key
from modeler_agents.sources import EuropePMC, SourceError
from modeler_agents.structured_sources import PubChem

pytestmark = pytest.mark.req("T-22")
T0 = datetime(2026, 11, 29, 12, 0, tzinfo=UTC)


class Service:
    """Answers each request with a status and a body, and counts what reached it."""

    def __init__(self, status: int = 200, body: bytes = b'{"ok": true}', content_type: str = "application/json"):
        self.status, self.body, self.content_type, self.sent = status, body, content_type, []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.sent.append(request)
        return httpx.Response(self.status, headers={"content-type": self.content_type}, content=self.body,
                              request=request)


class Clock:
    def __init__(self) -> None:
        self.now, self.t, self.slept = T0, 1000.0, []

    def sleep(self, seconds: float) -> None:
        self.slept.append(round(seconds, 3))
        self.t += seconds


def _transport(tmp_path, source: str, service: Service, clock: Clock) -> CachedTransport:
    return CachedTransport(source, tmp_path / "public_cache", send=service, now=lambda: clock.now, sleep=clock.sleep,
                           clock=lambda: clock.t)


def _get(transport: CachedTransport, url: str, **kw) -> httpx.Response:
    with httpx.Client(transport=transport) as client:
        return client.get(url, **kw)


def test_a_question_already_answered_is_answered_from_the_cache_until_its_time_to_live(tmp_path):
    service, clock = Service(), Clock()
    t = _transport(tmp_path, "pubchem", service, clock)
    url = "https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/name/exampleamide/property/MolecularWeight/JSON"
    first, again = _get(t, url), _get(t, url)
    assert len(service.sent) == 1 and first.json() == again.json() == {"ok": True}
    assert again.headers["content-type"] == "application/json"
    clock.now = T0 + POLICIES["pubchem"].ttl + timedelta(seconds=1)       # older than PubChem's 30 days: asked again
    _get(t, url)
    assert len(service.sent) == 2
    _get(t, url, params={"x": "1"})                                       # another question: asked
    assert len(service.sent) == 3


def test_a_search_is_kept_a_day_and_a_full_text_a_month(tmp_path):
    service, clock = Service(body=b"<article/>", content_type="application/xml"), Clock()
    t = _transport(tmp_path, "europe_pmc", service, clock)
    search = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"
    text = "https://www.ebi.ac.uk/europepmc/webservices/rest/PMC123/fullTextXML"
    _get(t, search, params={"query": "exampleamide"})
    _get(t, text)
    clock.now = T0 + timedelta(days=2)
    _get(t, search, params={"query": "exampleamide"})
    _get(t, text)
    assert [str(r.url.path) for r in service.sent] == ["/europepmc/webservices/rest/search",
                                                       "/europepmc/webservices/rest/PMC123/fullTextXML",
                                                       "/europepmc/webservices/rest/search"]


def test_a_name_not_found_is_kept_a_day_without_its_body_and_a_refusal_or_an_error_never(tmp_path):
    clock = Clock()
    missing = Service(status=404, body=b"PUGREST.NotFound: exampleamide-xyz")
    t = _transport(tmp_path, "pubchem", missing, clock)
    url = "https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/name/exampleamide-xyz/cids/JSON"
    assert _get(t, url).status_code == 404 and _get(t, url).status_code == 404 and len(missing.sent) == 1
    (entry,) = (tmp_path / "public_cache" / "pubchem").rglob("*.json.gz")
    assert json.loads(gzip.decompress(entry.read_bytes()))["content"] == ""        # not even the name it echoed
    clock.now = T0 + NOT_FOUND_TTL + timedelta(seconds=1)
    _get(t, url)
    assert len(missing.sent) == 2
    for status in (429, 500, 403):
        refused = Service(status=status)
        r = _transport(tmp_path / str(status), "openfda", refused, clock)
        _get(r, "https://api.fda.gov/drug/label.json?search=x")
        _get(r, "https://api.fda.gov/drug/label.json?search=x")
        assert len(refused.sent) == 2, status


def test_neither_the_question_nor_a_key_is_written_down(tmp_path):
    service, clock = Service(body=b'{"results": []}'), Clock()
    t = _transport(tmp_path, "web_search", service, clock)
    for key in ("sk-first", "sk-second"):                    # the same question with another key: one entry
        with httpx.Client(transport=t) as client:
            client.post("https://ollama.com/api/web_search", headers={"Authorization": f"Bearer {key}"},
                        json={"query": "CLIENT-CODE-123 clearance", "max_results": 5})
    assert len(service.sent) == 1
    stored = b"".join(gzip.decompress(p.read_bytes()) for p in (tmp_path / "public_cache").rglob("*.json.gz"))
    assert b"CLIENT-CODE-123" not in stored and b"sk-first" not in stored and b"sk-second" not in stored
    names = [p.name for p in (tmp_path / "public_cache").rglob("*")]
    assert not any("CLIENT" in n for n in names)
    one = httpx.Request("POST", "https://ollama.com/api/web_search", headers={"Authorization": "Bearer a"}, content=b"q")
    other = httpx.Request("POST", "https://ollama.com/api/web_search", headers={"Authorization": "Bearer b"}, content=b"q")
    assert request_key(one) == request_key(other)


def test_each_source_is_asked_no_faster_than_its_limit(tmp_path):
    service, clock = Service(), Clock()
    t = _transport(tmp_path, "pubchem", service, clock)
    for n in range(3):
        _get(t, f"https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/cid/{n}/JSON")
    assert clock.slept == [0.2, 0.2]                          # PubChem: 5 requests a second
    _get(t, "https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/cid/0/JSON")    # from the cache: no wait
    assert clock.slept == [0.2, 0.2]
    with pytest.raises(ValueError, match="no policy"):
        CachedTransport("somewhere", tmp_path)


def test_the_sources_clients_answer_from_the_cache_as_from_the_service(tmp_path):
    clock = Clock()
    body = json.dumps({"PropertyTable": {"Properties": [{"CID": 7, "MolecularFormula": "C10H12N2O",
                                                         "MolecularWeight": "176.2", "XLogP": 1.1,
                                                         "InChIKey": "AAAA"}]}}).encode()
    service = Service(body=body)
    pubchem = PubChem(transport=_transport(tmp_path, "pubchem", service, clock))
    first, again = pubchem.properties("exampleamide"), pubchem.properties("exampleamide")
    assert first == again and len(service.sent) == 1
    gone = EuropePMC(transport=_transport(tmp_path, "europe_pmc", Service(status=404), clock))
    for _ in range(2):
        with pytest.raises(SourceError, match="not found"):
            gone.full_text("PMC000")


def test_a2s_web_search_asks_once_for_the_same_question(tmp_path):
    from modeler_agents.web_search import web_search

    service = Service(body=json.dumps({"results": [{"title": "Label", "url": "https://x", "content": "t1/2 6 h"}]}).encode())
    t = _transport(tmp_path, "web_search", service, Clock())
    env = {"OLLAMA_API_KEY": "sk-not-a-key"}
    first = web_search("exampleamide half-life", 3, env=env, transport=t)
    again = web_search("exampleamide half-life", 3, env=env, transport=t)
    assert first == again == [{"title": "Label", "url": "https://x", "content": "t1/2 6 h"}] and len(service.sent) == 1
