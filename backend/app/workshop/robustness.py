from collections import OrderedDict, deque
from hashlib import sha256
import hmac
from threading import BoundedSemaphore, Lock
from time import monotonic

from flask import current_app, g, request
from flask_limiter import Limiter

from .database import now, record

LIMITS = {"login": "6/minute", "chat": "20/minute", "proposal": "12/minute", "accept": "12/minute"}


def scope():
    actor = getattr(g, "llmp3_actor", None)
    if actor:
        return f"account:{actor}"
    digest = hmac.new(current_app.secret_key.encode(), (request.remote_addr or "local").encode(), sha256)
    return "anonymous:" + digest.hexdigest()[:24]


class RejectionEvidence:
    def __init__(self, engine):
        self.engine = engine
        self.lock = Lock()
        self.recent = OrderedDict()
        self.write_slot = BoundedSemaphore(1)

    def _threshold(self, actor):
        at = monotonic()
        with self.lock:
            entries = self.recent.pop(actor, deque(maxlen=5))
            while entries and at - entries[0] >= 60:
                entries.popleft()
            entries.append(at)
            if len(entries) == 5:
                entries.clear()
                signal = True
            else:
                signal = False
            self.recent[actor] = entries
            if len(self.recent) > 1024:
                self.recent.popitem(last=False)
            return signal

    def after_response(self, response):
        if request.blueprint != "workshop" or response.status_code not in {401, 403, 404, 409, 429}:
            return response
        actor = scope()
        signal = self._threshold(actor)
        if signal:
            current_app.logger.warning("Fem relevante afvisninger for samme scope inden for 60 sekunder.")
        if self.write_slot.acquire(blocking=False):
            try:
                at = now()
                with self.engine.begin() as conn:
                    record(conn, actor, "rejection", at, outcome="denied")
                    if signal:
                        record(conn, actor, "rejection_signal", at, outcome="signal")
            except Exception:
                current_app.logger.warning("Afvisningen kunne ikke registreres.")
            finally:
                self.write_slot.release()
        else:
            current_app.logger.warning("Registrering af afvisninger er midlertidigt optaget.")
        return response


def enable_limits(app, engine):
    limiter = Limiter(scope, app=app, storage_uri="memory://")
    app.after_request(RejectionEvidence(engine).after_response)
    return limiter
