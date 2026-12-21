from concurrent.futures import ThreadPoolExecutor, TimeoutError
from threading import Lock
from time import monotonic
from typing import Literal, Protocol
import re

from pydantic import ValidationError

from ..security.validation import StrictModel
from .catalog import fact_card

FALLBACK = "Jeg kan ikke give et sikkert svar på det her. Vælg en ydelse i bookingformularen, eller kontakt værkstedet for afklaring."
DIALOGUE_TIMEOUT = 4.0
FALLBACK_RESERVE = 0.6


class TopicChoice(StrictModel):
    topic: Literal["service", "daek", "diagnose", "aabent", "vilkaar"] | None


class TopicAdapter(Protocol):
    def select(self, words: frozenset[str], deadline: float) -> object: ...


class QuestionAdapter(Protocol):
    def select(self, question: str, deadline: float) -> TopicChoice: ...


class ModelUnavailable(RuntimeError):
    pass


class LocalTopics:
    def select(self, words, deadline):
        tokens = (
            ("aabent", {"åben", "åbent", "åbningstider", "lukker", "åbner"}),
            ("vilkaar", {"vilkår", "annullere", "booking", "afbestille"}),
            ("daek", {"dæk", "hjul", "hjulskifte", "dækskifte", "vinterdæk"}),
            ("service", {"service", "serviceeftersyn", "olieskift"}),
            ("diagnose", {"fejl", "fejlsøgning", "advarselslampe", "diagnose"}),
        )
        for topic, accepted in tokens:
            if monotonic() >= deadline:
                break
            if words & accepted:
                return {"topic": topic}
        return {"topic": None}


class Dialogue:
    def __init__(self, adapter: TopicAdapter, public_lookup, *, model: QuestionAdapter | None = None, mode="classic"):
        self.mode = mode
        self.adapter = adapter
        self.model = model
        self.public_lookup = public_lookup
        self.running = set()
        self.lock = Lock()
        self.pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="llmp3-dialogue")

    def answer(self, text, scope, context=None, thinking=None):
        if self.mode == "conversation" and (context is not None or thinking is not None):
            from .conversation import Context
            from .natural import should_think
            context = context or Context()
            thinking = should_think(text) if thinking is None else thinking
        else:
            thinking = False
        deadline = monotonic() + (60 if thinking else DIALOGUE_TIMEOUT)
        with self.lock:
            if len(self.running) >= 2 or scope in self.running:
                return {"message": FALLBACK}
            self.running.add(scope)
        try:
            job = self.pool.submit(self._resolve, text, deadline, context, thinking)
        except RuntimeError:
            self._release(scope)
            return {"message": FALLBACK}
        job.add_done_callback(lambda _: self._release(scope))
        try:
            return job.result(timeout=max(0, deadline - monotonic()))
        except TimeoutError:
            job.cancel()
            return {"message": FALLBACK}

    def _release(self, scope):
        with self.lock:
            self.running.discard(scope)

    def _resolve(self, text, deadline, context, thinking):
        try:
            if context is not None:
                if self.mode == "conversation":
                    from .natural import converse
                    return converse(self, text, context, deadline - FALLBACK_RESERVE, thinking)
                from .conversation import respond
                return respond(self, text, context, deadline - FALLBACK_RESERVE)
            choice = self._choose(text, deadline)
            if choice.topic and monotonic() < deadline:
                card = self.public_lookup(choice.topic)
                if card and monotonic() < deadline:
                    return {"fact": card}
        except ValidationError:
            pass
        except Exception:
            # Adapter or lookup failure never makes customer text part of a log entry.
            pass
        return {"message": FALLBACK}

    def _choose(self, text, deadline):
        if self.model is not None:
            model_deadline = deadline - FALLBACK_RESERVE
            try:
                choice = self.model.select(text, model_deadline)
                if monotonic() < model_deadline:
                    return choice
            except ModelUnavailable:
                pass
        words = frozenset(re.findall(r"[^\W\d_]+", text.casefold()))
        return TopicChoice.model_validate(self.adapter.select(words, deadline))


def lookup_with(engine):
    def lookup(topic):
        with engine.connect() as conn:
            return fact_card(conn, topic)
    return lookup
