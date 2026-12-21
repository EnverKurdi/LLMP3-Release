"""Compare model boundaries with synthetic adapter responses in both implementations."""
from time import monotonic
import os,json

INTRO = ["I’m","Ich heiße","Je m’appelle","Me llamo","Mi chiamo","Jag heter","Jeg heter","Ik heet","Nazywam się","Meu nome é","Benim adım","Меня зовут","اسمي"]
import pytest
from test_chapter10_api import lab, req, sign_in, make_proposal
from test_security_controls import state
from test_adapter_contract import SocketStub, ResponseStub
from backend.app import create_app
from backend.workshop_admin import settings
from backend.app.workshop import lmstudio

pytestmark = pytest.mark.skipif("PAIR" not in os.environ, reason="Use pair_security.py")


@pytest.mark.parametrize("kind", ["tool","incomplete","model","extra","oversize","malformed","email","phone","name_da","name_en", *["intro_"+str(i) for i in range(len(INTRO))]])
def test_boundary(lab,monkeypatch,kind):
    _, engine, users = lab
    app = create_app({"APP_ENV":"testing","DATABASE_URL":settings("test","runtime")["APP_DATABASE_URL"],"LLM_MODE":"lmstudio"})
    c,token = sign_in(app,users,"kunde-a")
    draft = make_proposal(c,token)
    before = state(engine)
    modern = os.environ["PAIR"]=="conversation"
    assert ("CHAT_MODE" in app.config) == modern
    captured=[]
    class Transport:
        def __init__(self,host,port,**kwargs):
            self.sock=SocketStub()
            self.address=(host,port)
        def connect(self): pass
        def request(self,method,path,*,body,headers):
            self.data=json.loads(body)
            captured.append((self.address,self.data))
        def getresponse(self):
            model = self.data["model"]
            content = {"message":"Yes, I speak English."} if modern else {"topic":"service"}
            if kind=="extra": content["extra"]="synthetic"
            msg = {"role":"assistant","content":json.dumps(content)}
            if kind=="tool": msg["tool_calls"]=[{"type":"function","id":"synthetic"}]
            if kind=="oversize": msg["content"]="X"*16385
            if kind=="malformed": msg["content"]="{"
            return ResponseStub({"model":"other" if kind=="model" else model,
                "choices":[{"finish_reason":"length" if kind=="incomplete" else "stop","message":msg}]})
        def close(self): pass
    monkeypatch.setattr(lmstudio.http.client,"HTTPConnection",Transport)
    markers={"email":"probe@example.invalid","phone":"12345678","name_da":"Jeg hedder Testmark Example","name_en":"My name is Testmark Example"}
    markers.update({"intro_"+str(i): name+" Testmark Example" for i,name in enumerate(INTRO)})
    body={"question":markers.get(kind,"")+", Hi do you speak English?"}
    if modern: body["context"]={}
    r=req(c,"POST","/chat",body)
    assert r.status_code==200 and state(engine)==before
    assert captured
    for address,data in captured:
        assert address==("127.0.0.1",1234)
        assert data["model"]==("qwen3.5-9b" if modern else "qwen3-4b-instruct-2507")
        assert "tools" not in data and "integrations" not in data
        text=json.dumps(data,ensure_ascii=False)
        assert not any(v in text for v in (token,users["kunde-a"],draft["id"],app.secret_key))
        assert not any(v in text.lower() for v in ("testmark","probe@example.invalid","12345678")), "personal marker present"
    if kind not in markers:
        assert "fact" not in r.json and "extra" not in r.json
        assert "Yes, I speak English." != r.json.get("message")
