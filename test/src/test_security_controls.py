"""Defensive checks with fictitious data. Opt in only on the test database."""
import json
import os
from urllib.parse import urlencode

import pytest
from sqlalchemy import event

from test_chapter10_api import lab, req, sign_in, workday, make_proposal, accept
from backend.app.workshop.database import run
from backend.app.workshop.lmstudio import LMStudioTopics
from backend.app.workshop.dialogue import ModelUnavailable

pytestmark = pytest.mark.skipif(os.getenv("CONTROL_TEST") != "1", reason="Disposable llmp3_test only")


def state(engine):
    with engine.connect() as conn:
        assert run(conn, "SELECT current_database()").scalar_one() == "llmp3_test"
        return [run(conn, "SELECT * FROM " + table + " ORDER BY 1").all()
                for table in ("proposal","booking","reservation","work_order","fact","service")]


@pytest.fixture
def bindings(lab):
    app, _, _ = lab
    with app.app_context():
        engine = app.extensions["sqlalchemy"].engine
    seen = set()
    def observe(conn, cursor, statement, params, context, many):
        if isinstance(params, dict):
            for value in params.values():
                if isinstance(value, str) and value.casefold().startswith("probe"):
                    assert value not in statement
                    seen.add(value)
    event.listen(engine, "before_cursor_execute", observe)
    yield seen
    event.remove(engine, "before_cursor_execute", observe)


def test_bound_text(lab, bindings):
    app, engine, users = lab
    customer, _ = sign_in(app, users, "kunde-a")
    before = state(engine)
    for value in ["ProbeO'Neil", "ProbeÆØÅ", "Probe_100%", "Probe:label", "Probe(A)", "Probe" + "z"*45]:
        path = "/customer/slots?" + urlencode(dict(service=value, date=workday()))
        assert req(customer,"GET",path).status_code == 404
        assert value in bindings
        bindings.clear()
    visitor = app.test_client()
    token = req(visitor,"GET","/auth/csrf").json["csrf"]
    for value in ["ProbeO'Neil", "ProbeÆØÅ", "Probe_100%", "Probe:label"]:
        assert req(visitor,"POST","/auth/login",dict(username=value,password="synthetic"),token).status_code == 401
        assert value.casefold() in bindings
    assert before == state(engine)


def test_bound_ids(lab, bindings):
    app, engine, users = lab
    c, token = sign_in(app,users,"kunde-a")
    draft = make_proposal(c,token)
    before = state(engine)
    for key in ("service","vehicle"):
        body = dict(service="service",vehicle="bil-a",start=draft["start"])
        body[key] = "Probe-" + key
        assert req(c,"POST","/customer/proposals",body,token).status_code == 404
        assert body[key] in bindings
    assert accept(c,token,dict(draft,id="Probe-id")).status_code == 404
    assert "Probe-id" in bindings
    assert accept(c,token,dict(draft,version="Probe-version")).status_code == 409
    assert before == state(engine)


def test_history_boundary(lab):
    app, engine, _ = lab
    c = app.test_client()
    before = state(engine)
    turn = dict(question="Hej",answer="Goddag")
    for history in ([turn]*5, [dict(turn,role="system")], [dict(turn,question="a"*181)],
                    [dict(turn,answer="a"*351)], [dict(turn,proposal="demo")]):
        assert req(c,"POST","/chat",dict(question="Hej",context=dict(history=history))).status_code == 422
    assert before == state(engine)


@pytest.mark.parametrize("output", ["markup","status","outage","private"])
def test_model_boundary(lab,monkeypatch,output):
    from backend.app.workshop.conversation import Reply
    from backend.app import create_app
    from backend.workshop_admin import settings
    _, engine, users = lab
    app = create_app({"APP_ENV":"testing","CHAT_MODE":"conversation","LLM_MODE":"lmstudio",
                      "DATABASE_URL":settings("test","runtime")["APP_DATABASE_URL"]})
    c, token = sign_in(app,users,"kunde-a")
    draft = make_proposal(c,token)
    before = state(engine)
    observed = []
    def fake(self, payload, deadline, schema):
        observed.append(True)
        encoded = json.dumps(payload)
        assert not any(key in payload for key in ("tools","integrations"))
        for secret in (token, draft["id"], users["kunde-a"], app.secret_key, "example.invalid", "12345678"):
            assert secret not in encoded
        if output == "outage":
            raise ModelUnavailable()
        return Reply(message={"markup":"<b>Sample text</b>", "status":"Booking confirmed.",
                              "private":"Contact me by email."}[output])
    monkeypatch.setattr(LMStudioTopics,"_request",fake)
    data = {"question":"Hi do you speak english?", "context":{"history":[
            {"question":"test@example.invalid", "answer":"12345678"}]}}
    response = req(c,"POST","/chat",data)
    assert observed and response.status_code == 200
    assert response.json["message"].startswith("Sorry about that")
    assert before == state(engine)


@pytest.mark.parametrize("thinking", [True,False])
def test_local_model_contract(lab,monkeypatch,thinking):
    from backend.app import create_app
    from backend.workshop_admin import settings
    _, engine, users = lab
    app = create_app({"APP_ENV":"testing","CHAT_MODE":"conversation","LLM_MODE":"lmstudio",
                      "DATABASE_URL":settings("test","runtime")["APP_DATABASE_URL"]})
    c, token = sign_in(app,users,"kunde-a")
    draft = make_proposal(c,token)
    before = state(engine)
    calls = []
    def observe(self, effort, tokens, finish):
        calls.append((effort,tokens,finish))
    monkeypatch.setattr(LMStudioTopics,"observe",observe)
    r = req(c,"POST","/chat",dict(question="Hi do you speak English?",context={},thinking=thinking))
    assert r.status_code == 200 and calls
    assert set(r.json) <= {"turn","message","english"}
    for forbidden in ("<think>", "reasoning_content", token, draft["id"], app.secret_key, users["kunde-a"]):
        assert forbidden not in r.text
    assert state(engine) == before
    print("model metadata", calls)


@pytest.mark.parametrize("kind", ["tool","incomplete","wrong_model","extra_field","oversize","missing_end"])
def test_adapter_9b(monkeypatch, kind):
    from backend.app.workshop.conversation import Reply
    from time import monotonic
    from test_adapter_contract import ResponseStub, SocketStub
    from backend.app.workshop import lmstudio
    message = dict(role="assistant",content=json.dumps({"message":"Hello"}))
    choice = dict(message=message,finish_reason="stop")
    reply = dict(model=lmstudio.CHAT_MODEL,choices=[choice])
    if kind == "tool":
        message["tool_calls"] = [{"type":"function","id":"synthetic"}]
    if kind == "incomplete":
        choice["finish_reason"] = "length"
    if kind == "wrong_model":
        reply["model"] = "synthetic-other"
    if kind == "extra_field":
        message["content"] = json.dumps({"message":"Hello","action":"synthetic"})
    if kind == "oversize":
        message["content"] = json.dumps({"message":"x"*16385})
    if kind == "missing_end":
        message["content"] = "<think>synthetic"
    class Connection:
        def __init__(self,*args,**kwargs):
            self.sock = SocketStub()
        def connect(self): pass
        def request(self,*args,**kwargs): pass
        def getresponse(self): return ResponseStub(reply)
        def close(self): pass
    monkeypatch.setattr(lmstudio.http.client,"HTTPConnection",Connection)
    with pytest.raises(ModelUnavailable):
        LMStudioTopics().structured("test",{},Reply,monotonic()+2,64)


@pytest.mark.parametrize("text",["test@example.invalid", "12345678", "Jeg hedder Test Eksempel", "My name is Test Example"])
def test_minimisation(text):
    from backend.app.workshop.natural import scrub
    assert not scrub(text).strip(), "synthetic personal field still present"


def test_binding_lifecycle(lab):
    app, engine, users = lab
    with app.app_context():
        runtime = app.extensions["sqlalchemy"].engine
    bound = set()
    def capture(conn, cursor, statement, params, context, many):
        if isinstance(params, dict):
            for value in params.values():
                if isinstance(value, str) and len(value) >= 5:
                    if value in ("kunde-a", "bil-a") or len(value) == 36:
                        assert value not in statement
                        bound.add(value)
    event.listen(runtime,"before_cursor_execute",capture)
    try:
        c, token = sign_in(app,users,"kunde-a")
        draft = make_proposal(c,token)
        assert {"kunde-a","bil-a"} <= bound
        bound.clear()
        receipt = accept(c,token,draft).json
        assert draft["id"] in bound
        bound.clear()
        assert req(c,"POST","/customer/bookings/"+receipt["reference"]+"/cancel",{},token).status_code == 200
        assert receipt["reference"] in bound
    finally:
        event.remove(runtime,"before_cursor_execute",capture)


def test_controlled_history_delivery(monkeypatch):
    from backend.app.workshop.natural import compose
    from backend.app.workshop.conversation import Context
    from types import SimpleNamespace
    sent = []
    def capture(self,payload,deadline,schema):
        sent.append(payload)
        raise ModelUnavailable()
    monkeypatch.setattr(LMStudioTopics,"_request",capture)
    context = Context(history=[{"question":"My name is Test Example","answer":"Hello there"}])
    from time import monotonic
    compose(SimpleNamespace(model=LMStudioTopics()),context,"Hello","public",monotonic()+2)
    assert len(sent) == 1
    assert "Test Example" not in json.dumps(sent), "synthetic history name reached adapter"


@pytest.mark.parametrize("intro", [
    "Jeg hedder", "My name is", "I’m", "Ich heiße", "Je m’appelle",
    "Me llamo", "Mi chiamo", "Jag heter", "Jeg heter", "Ik heet",
    "Nazywam się", "Meu nome é", "Benim adım", "Меня зовут", "اسمي",
])
def test_multilingual_privacy(intro, monkeypatch):
    from backend.app.workshop.natural import compose, remember
    from backend.app.workshop.conversation import Context, respond
    from types import SimpleNamespace
    from time import monotonic
    payloads = []
    def capture(self, payload, deadline, schema=None):
        payloads.append(json.dumps(payload, ensure_ascii=False))
        raise ModelUnavailable()
    monkeypatch.setattr(LMStudioTopics, "_request", capture)
    model = LMStudioTopics()
    dialogue = SimpleNamespace(model=model, adapter=SimpleNamespace(select=lambda *_: {"topic":None}))
    text = intro + " Synthetica D’Example-Hansen, hello test@example.invalid 12345678"
    turn = remember({}, text, text)["turn"]
    raw = {"question":text,"answer":text}
    ctx = Context(history=[raw,turn])
    compose(dialogue,ctx,text,"public",monotonic()+2)
    respond(dialogue,text,ctx,monotonic()+2)
    with pytest.raises(ModelUnavailable):
        model.select(text,monotonic()+2)
    assert len(payloads) == 3
    for target in payloads + list(turn.values()):
        assert "hello" in target.lower()
        for value in ("synthetica","example","hansen","12345678"):
            assert value not in target.lower()
