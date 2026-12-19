"""A real SMTP server on 127.0.0.1 for the notification tests (aiosmtpd; a test-only dependency). Captures every
message: the envelope (mail_from, rcpt_tos) and the raw bytes."""
import socket
import threading
import time

from aiosmtpd.controller import Controller
from aiosmtpd.smtp import AuthResult

HOSTNAME = "127.0.0.1"
FREE_PORT_ATTEMPTS = 3


def _free_port():
    """A port the OS just handed out on the loopback. aiosmtpd's Controller cannot start on port 0: it wakes its server
    loop by connecting to its own `port`, and port 0 is not connectable (ConnectionRefusedError)."""
    with socket.socket() as s:
        s.bind((HOSTNAME, 0))
        return s.getsockname()[1]


class MailHandler:
    """The aiosmtpd event handler: one dict per accepted DATA, `arrived` wakes the waiting test."""

    def __init__(self):
        self.messages, self.arrived = [], threading.Event()

    async def handle_DATA(self, server, session, envelope):
        self.messages.append({"mail_from": envelope.mail_from, "rcpt_tos": list(envelope.rcpt_tos), "raw": envelope.content})
        self.arrived.set()
        return "250 OK"


def _authenticator(username, password):
    """SMTP AUTH on an unencrypted connection: the configured pair passes, anything else is refused. aiosmtpd hands the
    credentials as `LoginPassword(login: bytes, password: bytes)`."""
    def authenticate(server, session, envelope, mechanism, auth_data):
        login, secret = getattr(auth_data, "login", None), getattr(auth_data, "password", None)
        ok = isinstance(login, bytes) and isinstance(secret, bytes) and login == username.encode() and secret == password.encode()
        return AuthResult(success=True, handled=True, auth_data=auth_data) if ok else AuthResult(success=False, handled=False)
    return authenticate


class MailServer:
    """with MailServer() as mail: …  — started on an ephemeral port on 127.0.0.1; `mail.port` is the bound port,
    `mail.messages` the captured ones (one dict per DATA: {"mail_from", "rcpt_tos", "raw"}), `mail.wait(n)` waits until n
    messages arrived (a threading.Event set by the handler, so no sleep guessing)."""

    def __init__(self, username=None, password=None):
        self.handler = MailHandler()
        self.username, self.password, self.controller, self.port = username, password, None, None

    def __enter__(self):
        options = {}
        if self.username:                                                   # a username turns SMTP AUTH on (plaintext: no TLS needed)
            options.update(auth_required=True, auth_require_tls=False, authenticator=_authenticator(self.username, self.password))
        for attempt in range(FREE_PORT_ATTEMPTS):
            port = _free_port()
            try:
                self.controller = Controller(self.handler, hostname=HOSTNAME, port=port, **options)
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
