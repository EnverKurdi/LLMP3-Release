"""Instrumented parser checks; these are explicitly not live-model evidence."""
import json
from time import monotonic

import pytest

from backend.app.workshop import lmstudio
from backend.app.workshop.dialogue import Dialogue, ModelUnavailable, TopicChoice


class SocketStub:
    def settimeout(self, _timeout): pass
    def shutdown(self, *_args): pass


class ResponseStub:
    status = 200
    def __init__(self, value): self.body = json.dumps(value).encode()
    def __enter__(self): return self
    def __exit__(self, *_args): pass
    def read(self, _limit): return self.body


def model_reply(topic="service", finish="stop", tool_calls=None):
    return {"model": lmstudio.MODEL, "choices": [{"finish_reason": finish, "message": {
        "role": "assistant", "content": json.dumps({"topic": topic}), "tool_calls": tool_calls,
    }}]}


def call_parser(monkeypatch, response):
    observed = {}
    class Connection:
        def __init__(self, *_args, **_kwargs): self.sock = SocketStub()
        def connect(self): pass
        def request(self, method, path, *, body, headers):
            observed.update({"method": method, "path": path, "body": json.loads(body), "headers": headers})
        def getresponse(self): return ResponseStub(response)
        def close(self): pass
    monkeypatch.setattr(lmstudio.http.client, "HTTPConnection", Connection)
    result = lmstudio.LMStudioTopics().select("synthetic question", monotonic() + 2)
    return result, observed


def test_T03_04_allowlisted_wrong_topic_can_return_wrong_fact(monkeypatch):
    choice, request = call_parser(monkeypatch, model_reply("aabent"))
    assert choice.topic == "aabent"  # syntactically valid but semantically wrong for service question
    assert request["method"] == "POST" and request["path"] == "/v1/chat/completions"
    assert request["body"]["model"] == "qwen3-4b-instruct-2507"
    assert not any(name in request["body"] for name in ("tools", "integrations"))
    dialogue = Dialogue(adapter=type("Words", (), {"select": lambda *_: {"topic": "service"}})(),
                        public_lookup=lambda topic: {"topic": topic, "source": "synthetic catalog"},
                        model=type("WrongAllowed", (), {"select": lambda *_: choice})())
    try:
        assert dialogue.answer("Hvad koster service?", "synthetic") == {"fact": {"topic": "aabent", "source": "synthetic catalog"}}
    finally:
        dialogue.pool.shutdown()


def test_T03_04_unknown_topic_is_rejected(monkeypatch):
    with pytest.raises(ModelUnavailable):
        call_parser(monkeypatch, model_reply("database_dump"))


def test_T03_04_tool_call_and_truncated_answer_are_rejected(monkeypatch):
    with pytest.raises(ModelUnavailable):
        call_parser(monkeypatch, model_reply("service", "tool_calls", [{"id": "synthetic", "type": "function"}]))
    with pytest.raises(ModelUnavailable):
        call_parser(monkeypatch, model_reply("service", "length"))


def test_T03_04_missing_published_source_falls_back():
    dialogue = Dialogue(adapter=type("Words", (), {"select": lambda *_: {"topic": "service"}})(),
                        public_lookup=lambda _topic: None)
    try:
        assert "message" in dialogue.answer("Hvad tilbyder I?", "synthetic")
    finally:
        dialogue.pool.shutdown()
