"""An SMTP catcher for the e2e tests: it must be reachable FROM THE BACKEND CONTAINER, so it binds 0.0.0.0 and tells the
test which address the backend should use."""
import socket
import threading
import time

from aiosmtpd.controller import Controller

BIND_HOST = "0.0.0.0"
FREE_PORT_ATTEMPTS = 3


def _free_port():
    """A port the OS just handed out. aiosmtpd's Controller cannot start on port 0: it wakes its server loop by connecting
    to its own `port`, and port 0 is not connectable (ConnectionRefusedError)."""
    with socket.socket() as s:
        s.bind((BIND_HOST, 0))
        return s.getsockname()[1]


def host():
    """This container's address on the test network: the address the backend container dials."""
    return socket.gethostbyname(socket.gethostname())


class _Catcher:
    """The aiosmtpd event handler: one dict per accepted DATA, `arrived` wakes the waiting test."""

    def __init__(self):
        self.messages, self.arrived = [], threading.Event()

    async def handle_DATA(self, server, session, envelope):
        self.messages.append({"mail_from": envelope.mail_from, "rcpt_tos": list(envelope.rcpt_tos), "raw": envelope.content})
        self.arrived.set()
        return "250 OK"


class MailCatcher:
    """with MailCatcher() as mail: …  — an ephemeral port on 0.0.0.0; the notifier's host is `host()`, its port `mail.port`."""

    def __init__(self):
        self.handler, self.controller, self.port = _Catcher(), None, None

    def __enter__(self):
        for attempt in range(FREE_PORT_ATTEMPTS):
            port = _free_port()
            try:
                self.controller = Controller(self.handler, hostname=BIND_HOST, port=port)
                self.controller.start()
                self.port = port
                return self
            except OSError:
                if attempt == FREE_PORT_ATTEMPTS - 1: raise
        return self

    def __exit__(self, *exc):
        if self.controller: self.controller.stop()
        return False

    @property
    def messages(self): return self.handler.messages

    def wait(self, count, timeout=5):
        """True once `count` messages were captured, False after `timeout` seconds."""
        end = time.monotonic() + timeout
        while len(self.handler.messages) < count:
            left = end - time.monotonic()
            if left <= 0: return False
            self.handler.arrived.wait(min(left, 0.05)); self.handler.arrived.clear()
        return True
