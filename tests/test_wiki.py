import pytest
import requests

import wiki
from wiki import WikiClient, WikiError


class FakeSession:
    def __init__(self, *responses):
        self.headers = {}
        self.responses = list(responses)
        self.queries = []

    def get(self, url, params=None, timeout=None):
        self.queries.append(params)
        answer = self.responses.pop(0) if len(self.responses) > 1 else self.responses[0]
        if isinstance(answer, Exception):
            raise answer
        response = requests.Response()
        response.status_code = 200
        response.json = lambda: answer
        return response


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch):
    monkeypatch.setattr(wiki.time, "sleep", lambda seconds: None)


def client(tmp_path, *responses, **options):
    return WikiClient(cache_dir=tmp_path, session=FakeSession(*responses), **options)


def test_reads_every_page(tmp_path):
    c = client(tmp_path, {"bucket": [{"a": 1}, {"a": 2}]}, {"bucket": [{"a": 3}]}, {"bucket": []})
    assert len(c.table("items")) == 3
    assert ".offset(2)" in c.session.queries[1]["query"]


def test_an_error_part_way_through_stops_the_run(tmp_path):
    c = client(tmp_path, {"bucket": [{"a": 1}]}, {"error": "query timed out"})
    with pytest.raises(WikiError, match="query timed out"):
        c.table("items")
    assert not list(tmp_path.iterdir())  # nothing partial is cached


def test_recovers_from_a_brief_failure(tmp_path):
    c = client(tmp_path, requests.ConnectionError("reset"), {"bucket": [{"a": 1}]}, {"bucket": []})
    assert c.table("items") == [{"a": 1}]


def test_an_empty_table_is_an_error(tmp_path):
    with pytest.raises(WikiError, match="empty"):
        client(tmp_path, {"bucket": []}).table("items")


def test_fresh_cache_makes_no_requests(tmp_path):
    client(tmp_path, {"bucket": [{"a": 1}]}, {"bucket": []}).table("items")
    again = client(tmp_path, requests.ConnectionError("offline"))
    assert again.table("items") == [{"a": 1}]
    assert again.requests_made == 0
