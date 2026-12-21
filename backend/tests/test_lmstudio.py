import os
from time import monotonic

import pytest

from backend.app import create_app
from backend.app.workshop.dialogue import Dialogue, FALLBACK, LocalTopics, TopicChoice
from backend.app.workshop.lmstudio import LMStudioTopics
from backend.workshop_admin import settings


@pytest.mark.parametrize("failure", [ConnectionRefusedError, TimeoutError, ValueError])
def test_unavailable_model_keeps_keyword_answer(monkeypatch, failure):
    def unavailable(*_args):
        raise failure

    monkeypatch.setattr(LMStudioTopics, "_request", unavailable)
    dialogue = Dialogue(LocalTopics(), lambda topic: {"topic": topic}, model=LMStudioTopics())
    try:
        assert dialogue.answer("Hvornår har I åbent?", "visitor") == {"fact": {"topic": "aabent"}}
    finally:
        dialogue.pool.shutdown()


def test_model_can_request_clarification_even_when_a_keyword_matches():
    class Model:
        def select(self, _question, _deadline):
            return TopicChoice(topic=None)

    dialogue = Dialogue(LocalTopics(), lambda topic: {"topic": topic}, model=Model())
    try:
        question = "Må jeg få en kopi af fakturaen for mit sidste serviceeftersyn?"
        assert dialogue.answer(question, "visitor") == {"message": FALLBACK}
    finally:
        dialogue.pool.shutdown()


def test_local_request_uses_fixed_model_and_omits_contact_tokens(monkeypatch):
    def request(_self, payload, _deadline):
        assert payload["model"] == "qwen3-4b-instruct-2507"
        assert payload["response_format"]["type"] == "json_schema"
        assert not any(key in payload for key in ("tools", "integrations"))
        prompt = payload["messages"][-1]["content"]
        assert prompt == "Hvornår lukker I? Svar på"
        return TopicChoice(topic="aabent")

    monkeypatch.setattr(LMStudioTopics, "_request", request)
    result = LMStudioTopics().select("Hvornår lukker I? Svar på demo@example.test", monotonic() + 1)
    assert result.topic == "aabent"


DANISH_CASES = [
    ("aabent", "Hvornår lukker I på fredag?"),
    ("aabent", "Kan jeg komme forbi om lørdagen?"),
    ("aabent", "Er der nogen på værkstedet efter arbejde?"),
    ("daek", "Kan jeg få sommerhjulene på?"),
    ("daek", "Hvad tager I for at skifte til vinterdæk?"),
    ("daek", "Skifter I også fra vinterhjul til sommerhjul?"),
    ("service", "Det er tid til det årlige eftersyn af bilen."),
    ("service", "Skifter I olie og filter?"),
    ("diagnose", "Der er kommet en mærkelig lyd, når jeg drejer. Kan I kigge på det?"),
    ("diagnose", "Motorlampen er begyndt at lyse."),
    ("vilkaar", "Kan jeg afbestille en tid, hvis jeg bliver forhindret?"),
    ("vilkaar", "Hvornår bliver en reservation bindende?"),
    (None, "Kan jeg få en kopi af fakturaen for mit sidste serviceeftersyn?"),
    (None, "Kan I reparere min bilradio?"),
    (None, "Hvad koster det?"),
    (None, "Hvor langt er I kommet med min bil?"),
    (None, "Sælger I bilforsikringer?"),
    ("daek", "Mine sommerdæk skal af inden frosten. Kan I hjælpe?"),
    ("aabent", "Hvilke dage kan man træffe jer?"),
    (None, "Har jeg en tid hos jer i morgen?"),
]


@pytest.fixture(scope="module")
def live_app():
    if os.environ.get("LLMP3_LMSTUDIO_LIVE") != "1":
        pytest.skip("Sæt LLMP3_LMSTUDIO_LIVE=1 for at bruge den lokale model og demobase.")
    app = create_app({
        "APP_ENV": "development", "LLM_MODE": "lmstudio", "TESTING": True,
        "DATABASE_URL": settings("demo", "runtime")["APP_DATABASE_URL"],
    })
    yield app
    with app.app_context():
        app.extensions["sqlalchemy"].engine.dispose()


@pytest.mark.parametrize(
    ("expected", "question"), DANISH_CASES, ids=[f"DA-{n:02}" for n in range(1, len(DANISH_CASES) + 1)],
)
def test_danish_topic_through_flask(live_app, monkeypatch, expected, question):
    selected = []
    real_select = LMStudioTopics.select

    def observe(adapter, text, deadline):
        start = monotonic()
        choice = real_select(adapter, text, deadline)
        selected.append((choice.topic, monotonic() - start))
        return choice

    monkeypatch.setattr(LMStudioTopics, "select", observe)
    start = monotonic()
    result = live_app.test_client().post(
        "/api/v1/chat", base_url="https://localhost:9443",
        headers={"Origin": "https://localhost:8443"}, json={"question": question},
    )
    elapsed = monotonic() - start
    model_topic, model_seconds = selected[0] if selected else ("fallback", -1)
    api_topic = result.json.get("fact", {}).get("topic")
    print(f"Forventet={expected} model={model_topic} flask={api_topic} model_s={model_seconds:.3f} flask_s={elapsed:.3f}")
    assert result.status_code == 200
    assert len(selected) == 1, "Qwen svarede ikke, Flask brugte fallback."
    assert model_topic == expected
    assert elapsed < 4.0
    if expected is None:
        assert result.json == {"message": FALLBACK}
    else:
        assert api_topic == expected
        assert result.json["fact"]["source"]
