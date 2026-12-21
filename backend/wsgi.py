import logging

from waitress.channel import HTTPChannel
from waitress.parser import HTTPRequestParser
from waitress.server import create_server
from waitress.utilities import RequestEntityTooLarge

if __package__:
    from .app import create_app
    from .app.config import ConfigurationError
else:
    from app import create_app
    from app.config import ConfigurationError


class WaitressLogFilter(logging.Filter):
    def filter(self, record):
        # Waitress can include request data or tracebacks in its own log records.
        record.msg = "Waitress reported a server event."
        record.args = ()
        record.exc_info = record.exc_text = record.stack_info = None
        return True


class PayloadLimitedParser(HTTPRequestParser):
    def received(self, data):
        if not self.chunked or self.completed:
            return super().received(data)

        receiver = self.body_rcv
        consumed = receiver.received(data)
        self.body_bytes_received += consumed
        payload_size = len(receiver)
        framing_size = self.body_bytes_received - payload_size

        # Waitress 3.0.2 counts chunk framing as body bytes. Bound the decoded
        # payload and apply the existing header budget separately to framing.
        if (payload_size >= self.adj.max_request_body_size
                or framing_size >= self.adj.max_request_header_size):
            self.error = RequestEntityTooLarge("Request exceeds the configured size limit.")
        elif receiver.error:
            self.error = receiver.error

        if self.error is not None:
            self.completed = True
            return len(data)
        if receiver.completed:
            self.headers["CONTENT_LENGTH"] = str(payload_size)
            self.completed = True
        return consumed


class PayloadLimitedChannel(HTTPChannel):
    parser_class = PayloadLimitedParser


try:
    app = create_app()
except ConfigurationError as error:
    if __name__ == "__main__":
        raise SystemExit(error.args[0]) from None
    raise


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    for name in ("waitress", "waitress.queue"):
        server_logger = logging.getLogger(name)
        server_logger.setLevel(logging.WARNING)
        server_logger.addFilter(WaitressLogFilter())
    logging.getLogger("flask_cors").setLevel(logging.WARNING)

    try:
        server = create_server(
            app,
            host="127.0.0.1",
            port=8000,
            threads=8,
            expose_tracebacks=False,
            # Waitress rejects sizes greater than or equal to its threshold.
            max_request_body_size=app.config["MAX_CONTENT_LENGTH"] + 1,
            trusted_proxy="127.0.0.1",
            trusted_proxy_count=1,
            trusted_proxy_headers={"x-forwarded-proto"},
            clear_untrusted_proxy_headers=True,
            log_untrusted_proxy_headers=False,
        )
        server.channel_class = PayloadLimitedChannel
        server.run()
    except OSError:
        raise SystemExit("Waitress kunne ikke starte eller fortsætte.") from None
