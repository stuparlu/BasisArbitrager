"""Notification handlers: the abstract class, the e-mail service over a fake smtplib and the registry."""
import smtplib

import pytest

from backend.common.constants.BAEmailConstants import BAEmailConstants
from backend.common.constants.BAErrorsConstants import BAErrorsConstants
from backend.common.constants.BAFieldConstants import BAFieldConstants
from backend.common.constants.BANotifyTextConstants import BANotifyTextConstants
from backend.common.constants.BAVocabularyConstants import BAVocabularyConstants
from backend.common.dependencies.errors import BABadRequestError, BAUpstreamError
from backend.entity import Notifier
from backend.engine import notifier
from backend.engine.notifier.BAEmailNotificationHandler import BAEmailNotificationHandler
from backend.engine.notifier.BANotificationHandler import BANotificationHandler


class FakeSMTP:
    """Recorder fake of smtplib.SMTP (and its context manager)."""
    instances = []

    def __init__(self, host, port, timeout=None):
        self.args, self.timeout, self.calls, self.messages = (host, port), timeout, [], []
        FakeSMTP.instances.append(self)

    def __enter__(self): self.calls.append("enter"); return self

    def __exit__(self, *args): self.calls.append("exit"); return False

    def starttls(self): self.calls.append("starttls")

    def login(self, username, password): self.calls.append(("login", username, password))

    def send_message(self, mail): self.calls.append("send"); self.messages.append(mail)

    def noop(self): self.calls.append("noop")


class FakeSMTPSSL(FakeSMTP):
    """The SSL variant of the recorder fake."""


class BoomSMTP(FakeSMTP):
    """Fails on send."""

    def send_message(self, mail): raise smtplib.SMTPException("smtp down")


def _notifier(**config):
    return Notifier(id=1, name="Mail", service=BAVocabularyConstants.SERVICE_EMAIL, enabled=True, created_at=1, config=config)


def _config(**over):
    base = {BAFieldConstants.HOST: "smtp.example.com", BAFieldConstants.PORT: "465", BAFieldConstants.SECURITY: BAVocabularyConstants.EMAIL_SECURITY_SSL,
            BAFieldConstants.USERNAME: "user", BAFieldConstants.PASSWORD: "pw", BAFieldConstants.FROM: "from@example.com"}
    base.update(over)
    return base


def _message():
    return {BAFieldConstants.SUBJECT: "BasisArbitrager: BTC/USDT", BAFieldConstants.BODY: "new events"}


def test_the_registry_answers_the_email_service():
    assert isinstance(notifier.get(BAVocabularyConstants.SERVICE_EMAIL), BAEmailNotificationHandler)
    assert notifier.get("nope") is None
    assert set(notifier.HANDLERS) == {BAVocabularyConstants.SERVICE_EMAIL}


def test_the_email_service_declares_its_fields():
    h = BAEmailNotificationHandler()
    assert h.fields == (BAFieldConstants.HOST, BAFieldConstants.PORT, BAFieldConstants.SECURITY, BAFieldConstants.USERNAME, BAFieldConstants.PASSWORD, BAFieldConstants.FROM)
    assert h.secrets == (BAFieldConstants.PASSWORD,) and BAFieldConstants.ADDRESS not in h.fields            # the recipient is the user's entry, never the config
    assert set(h.required) <= set(h.fields) and set(h.choices) <= set(h.fields)
    assert all(v in (BAVocabularyConstants.EMAIL_SECURITY_NONE, BAVocabularyConstants.EMAIL_SECURITY_STARTTLS, BAVocabularyConstants.EMAIL_SECURITY_SSL)
               for values in h.choices.values() for v in values)


def test_clean_address_lowercases_and_accepts_a_mail():
    assert BAEmailNotificationHandler().clean_address(" Me@Example.COM ") == "me@example.com"


@pytest.mark.parametrize("bad", ["", "nope", "a@b", "a@.b", "a b@c.io", "a@b@c.io", "a@b."])
def test_clean_address_rejects_a_bad_mail(bad):
    with pytest.raises(BABadRequestError) as e: BAEmailNotificationHandler().clean_address(bad)
    assert e.value.key == BAErrorsConstants.errors.notifiers.badAddress.key and bad in str(e.value)


class PlainHandler(BANotificationHandler):
    """A subclass that does not override clean_address: the ABC default applies."""
    service = "plain"

    def send(self, notifier, address, message): pass


def test_the_abstract_default_clean_address_accepts_a_trimmed_text():
    h = PlainHandler()
    assert h.clean_address("  abc  ") == "abc"
    for bad in ("", "   ", "x" * 201):
        with pytest.raises(BABadRequestError): h.clean_address(bad)
    assert h.check(_notifier()) == (False, str(BANotifyTextConstants.notify.check.none))


def test_send_uses_the_configured_server(monkeypatch):
    monkeypatch.setattr(smtplib, "SMTP_SSL", FakeSMTPSSL); monkeypatch.setattr(smtplib, "SMTP", FakeSMTP)
    FakeSMTP.instances.clear()
    BAEmailNotificationHandler().send(_notifier(**_config()), "to@example.com", _message())
    smtp = FakeSMTP.instances[0]
    assert isinstance(smtp, FakeSMTPSSL) and smtp.args == ("smtp.example.com", 465)
    assert smtp.calls == ["enter", ("login", "user", "pw"), "send", "exit"]                  # ssl: no starttls
    mail = smtp.messages[0]
    assert mail[BAEmailConstants.HEADER_FROM] == "from@example.com" and mail[BAEmailConstants.HEADER_TO] == "to@example.com"
    assert mail[BAEmailConstants.HEADER_SUBJECT] == "BasisArbitrager: BTC/USDT" and "new events" in mail.get_content()


def test_send_falls_back_to_the_default_port_and_starttls(monkeypatch):
    monkeypatch.setattr(smtplib, "SMTP_SSL", FakeSMTPSSL); monkeypatch.setattr(smtplib, "SMTP", FakeSMTP)
    FakeSMTP.instances.clear()
    BAEmailNotificationHandler().send(_notifier(**_config(**{BAFieldConstants.PORT: "", BAFieldConstants.SECURITY: "", BAFieldConstants.USERNAME: ""})), "to@example.com", _message())
    smtp = FakeSMTP.instances[0]
    assert type(smtp) is FakeSMTP and smtp.args == ("smtp.example.com", 587) and smtp.timeout == 15
    assert smtp.calls == ["starttls", "enter", "send", "exit"]                                  # starttls on connect, no login without a username


def test_an_unconfigured_notifier_raises_notConfigured():
    for empty in (BAFieldConstants.HOST, BAFieldConstants.FROM):
        n = _notifier(**_config(**{empty: ""}))
        with pytest.raises(BAUpstreamError) as e: BAEmailNotificationHandler().send(n, "to@example.com", _message())
        assert e.value.key == BAErrorsConstants.errors.notifiers.notConfigured.key and e.value.params["field"] == empty


def test_an_smtp_failure_raises_sendFailed(monkeypatch):
    monkeypatch.setattr(smtplib, "SMTP_SSL", BoomSMTP)
    with pytest.raises(BAUpstreamError) as e: BAEmailNotificationHandler().send(_notifier(**_config()), "to@example.com", _message())
    assert e.value.key == BAErrorsConstants.errors.notifiers.sendFailed.key and e.value.params["to"] == "to@example.com" and "smtp down" in str(e.value)


def test_check_reports_ok_and_failure(monkeypatch):
    monkeypatch.setattr(smtplib, "SMTP_SSL", FakeSMTPSSL); monkeypatch.setattr(smtplib, "SMTP", FakeSMTP)
    FakeSMTP.instances.clear()
    n = _notifier(**_config())
    assert BAEmailNotificationHandler().check(n) == (True, str(BANotifyTextConstants.notify.check.ok))
    smtp = FakeSMTP.instances[0]
    assert smtp.calls == ["enter", "noop", "exit"] and smtp.messages == []                   # nothing is sent by check

    class RefusingSMTP(FakeSMTPSSL):
        def noop(self): raise smtplib.SMTPException("refused")

    monkeypatch.setattr(smtplib, "SMTP_SSL", RefusingSMTP)
    ok, detail = BAEmailNotificationHandler().check(n)
    assert ok is False and detail == BANotifyTextConstants.notify.check.failed.fill(detail="refused")


# ---- the dispatcher (BAEventNotifier): opened events -> one digest per user -> every entry
import re                                                                         # noqa: E402
import threading                                                                  # noqa: E402
from pathlib import Path                                                          # noqa: E402

from backend.common.constants.BALogConstants import BALogConstants                 # noqa: E402
from backend.common.logger import BALogger                                         # noqa: E402
from backend.engine.notifier.BAEventNotifier import BAEventNotifier, event_notifier  # noqa: E402
from backend.repository import BANotifiersRepository as notifiers_repo             # noqa: E402
from backend.repository import BAUsersRepository as users_repo                     # noqa: E402
from backend.service import BANotifiersService as notifiers_service                # noqa: E402
from . import helpers as H                                                         # noqa: E402
from .test_events import cycle, put_board, world                                   # noqa: E402

SERVICE = BAVocabularyConstants.SERVICE_EMAIL


class FakeHandler(BANotificationHandler):
    """Records what the dispatcher sends instead of talking to a server; `fail` makes send raise."""
    service = SERVICE
    fields = BAEmailNotificationHandler.fields
    secrets = BAEmailNotificationHandler.secrets
    choices = BAEmailNotificationHandler.choices
    required = BAEmailNotificationHandler.required

    def __init__(self):
        self.sent, self.fail = [], None
        self.started, self.release = threading.Event(), threading.Event()

    def send(self, notifier, address, message):
        self.started.set(); self.release.wait(5)
        if self.fail: raise self.fail
        self.sent.append((notifier, address, message))


def _set_up(addresses=("a@example.com",), **config):
    n = notifiers_service.add_notifier("Admin mailbox", SERVICE, dict(_config(), **config))
    for a in addresses: notifiers_service.add_entry(1, n[BAFieldConstants.ID], a)
    return n[BAFieldConstants.ID]


def _log_lines():
    return Path(BALogger.directory, "server.log").read_text().splitlines()


def test_a_rising_edge_notifies_every_entry(client, monkeypatch):
    w = world(client); nid = _set_up()
    fake = FakeHandler(); fake.release.set()
    monkeypatch.setitem(notifier.HANDLERS, SERVICE, fake)
    ts = H.now_ms(); put_board(w, ts, True); cycle(ts)
    assert event_notifier.flush() is True and len(fake.sent) == 1
    n, address, message = fake.sent[0]
    assert n.id == nid and address == "a@example.com"
    subject, body = message[BAFieldConstants.SUBJECT], message[BAFieldConstants.BODY]
    assert "2 new opportunities" in subject
    assert "bybit BTCUSDT → binance BTCUSDT" in body and "USDT → BTC → ETH → USDT" in body
    assert len(re.findall(r"net \d+\.\d{2} bps", body)) == 2 and body.startswith(str(BANotifyTextConstants.notify.body.heading))


def test_two_email_addresses_both_receive_the_digest(client, monkeypatch):
    w = world(client); _set_up(("a@example.com", "b@example.com"))
    fake = FakeHandler(); fake.release.set()
    monkeypatch.setitem(notifier.HANDLERS, SERVICE, fake)
    ts = H.now_ms(); put_board(w, ts, True); cycle(ts)
    assert event_notifier.flush() is True
    assert sorted(a for _, a, _ in fake.sent) == ["a@example.com", "b@example.com"]
    assert len({m[BAFieldConstants.BODY] for _, _, m in fake.sent}) == 1                 # one digest, sent to each of them


def test_no_entry_another_users_entry_or_a_disabled_notifier_sends_nothing(client, monkeypatch):
    w = world(client)
    nid = notifiers_service.add_notifier("Admin mailbox", SERVICE, _config())[BAFieldConstants.ID]
    fake = FakeHandler(); fake.release.set()
    monkeypatch.setitem(notifier.HANDLERS, SERVICE, fake)
    ts = H.now_ms(); put_board(w, ts, True); cycle(ts)
    assert event_notifier.flush() is True and fake.sent == []                          # no entry at all

    bob = users_repo.add("bob"); notifiers_repo.add_entry(bob.id, nid, "bob@example.com")
    ts2 = ts + 10_000; put_board(w, ts2, False); cycle(ts2)
    ts3 = ts2 + 10_000; put_board(w, ts3, True); cycle(ts3)
    assert event_notifier.flush() is True and fake.sent == []                          # only another user's entry exists

    notifiers_service.add_entry(1, nid, "a@example.com"); notifiers_service.patch_notifier(nid, enabled=False)
    ts4 = ts3 + 10_000; put_board(w, ts4, False); cycle(ts4)
    ts5 = ts4 + 10_000; put_board(w, ts5, True); cycle(ts5)
    assert event_notifier.flush() is True and fake.sent == []                          # a disabled notifier is skipped


def test_only_a_rising_edge_sends(client, monkeypatch):
    w = world(client); _set_up()
    fake = FakeHandler(); fake.release.set()
    monkeypatch.setitem(notifier.HANDLERS, SERVICE, fake)
    ts = H.now_ms(); put_board(w, ts, True); cycle(ts)
    assert event_notifier.flush() is True and len(fake.sent) == 1
    ts2 = ts + 10_000; put_board(w, ts2, True); cycle(ts2)                             # same hits: the open rows are touched only
    assert event_notifier.flush() is True and len(fake.sent) == 1
    ts3 = ts2 + 10_000; put_board(w, ts3, False); cycle(ts3)                           # the close cycle sends nothing
    assert event_notifier.flush() is True and len(fake.sent) == 1


def test_a_failing_handler_does_not_break_the_cycle(client, monkeypatch):
    w = world(client); _set_up()
    fake = FakeHandler(); fake.release.set(); fake.fail = RuntimeError("smtp exploded")
    monkeypatch.setitem(notifier.HANDLERS, SERVICE, fake)
    ts = H.now_ms(); put_board(w, ts, True); cycle(ts)
    assert event_notifier.flush() is True
    s, d = client.get("/api/events?user_id=1")
    assert s == 200 and len(d["events"]) == 2
    lines = _log_lines()
    assert any("notification failed for notifier Admin mailbox" in line for line in lines)
    assert any(line.strip().startswith("RuntimeError: smtp exploded") for line in lines)


def test_an_unknown_service_is_logged(client, monkeypatch):
    w = world(client)
    n = notifiers_repo.add("Strange", "nope", {})
    notifiers_repo.add_entry(1, n.id, "any-target")
    ts = H.now_ms(); put_board(w, ts, True); cycle(ts)
    assert event_notifier.flush() is True
    assert any("unknown notification service 'nope'" in line for line in _log_lines())
    assert client.get("/api/events?user_id=1")[0] == 200


def _event(**over):
    e = {BAFieldConstants.USER_ID: 1, BAFieldConstants.TYPE: "cross", BAFieldConstants.LABEL: "bybit BTCUSDT → binance BTCUSDT",
         BAFieldConstants.NET_BPS_START: 12.345, BAFieldConstants.SIZE: None, BAFieldConstants.SIZE_ASSET: None, BAFieldConstants.STARTED_AT: 1_700_000_000_000}
    e.update(over)
    return e


def test_an_empty_event_list_starts_no_worker():
    local = BAEventNotifier()
    local.notify([])
    assert local.flush() is True and local._worker is None                     # nothing to send: no thread, no queue item


def test_the_digest_of_one_event_uses_the_single_subject_and_omits_a_missing_size():
    msg = BAEventNotifier()._message([_event()])
    assert msg[BAFieldConstants.SUBJECT] == BANotifyTextConstants.notify.subject.one.fill(label="bybit BTCUSDT → binance BTCUSDT")
    body = msg[BAFieldConstants.BODY]
    assert body.startswith(str(BANotifyTextConstants.notify.body.heading) + "\n")
    assert "[cross] bybit BTCUSDT → binance BTCUSDT — net 12.35 bps, started " in body and "size" not in body


def test_a_sized_event_line_formats_the_size_without_trailing_zeros():
    msg = BAEventNotifier()._message([_event(**{BAFieldConstants.SIZE: 1250.0, BAFieldConstants.SIZE_ASSET: "USDT", BAFieldConstants.NET_BPS_START: 80})])
    body = msg[BAFieldConstants.BODY]
    assert "net 80.00 bps, size 1250 USDT, started " in body
    no_asset = BAEventNotifier()._message([_event(**{BAFieldConstants.SIZE: 2.5})])[BAFieldConstants.BODY]
    assert "size 2.5 , started " in no_asset                                     # a missing asset leaves the gap empty, not 'None'


def test_a_full_queue_drops_the_extra_message_and_logs(client):
    import queue
    _set_up(("a@example.com", "b@example.com"))
    local = BAEventNotifier(); local._queue = queue.Queue(maxsize=1); local._start = lambda: None   # no worker drains it
    local.notify([_event()])
    assert local._queue.qsize() == 1 and local._queue.unfinished_tasks == 1      # the second entry's message was dropped
    assert any("notification queue is full: message dropped" in line for line in _log_lines())
    local.reset()
    assert local._queue.qsize() == 0 and local._queue.unfinished_tasks == 0      # reset keeps the unfinished counter consistent


def test_a_dispatch_failure_is_logged_and_never_raised(client, monkeypatch):
    def boom(user_id): raise RuntimeError("db gone")
    monkeypatch.setattr(notifiers_repo, "for_user", boom)
    BAEventNotifier().notify([_event()])                                         # no exception escapes notify
    lines = _log_lines()
    assert any("event notification dispatch failed" in line for line in lines)
    assert any(line.strip().startswith("RuntimeError: db gone") for line in lines)


def test_reset_drops_the_queue(client, monkeypatch):
    w = world(client); _set_up(("a@example.com", "b@example.com"))
    fake = FakeHandler()
    monkeypatch.setitem(notifier.HANDLERS, SERVICE, fake)
    ts = H.now_ms(); put_board(w, ts, True); cycle(ts)
    assert fake.started.wait(5)                                                        # the worker is busy inside the slow send
    event_notifier.reset()                                                             # the second queued item is dropped
    fake.release.set()
    assert event_notifier.flush() is True
    assert len(fake.sent) == 1                                                         # only the message already being sent
    assert isinstance(BAEventNotifier()._queue.maxsize, int) and BAEventNotifier()._queue.maxsize == 100


# ---- the REAL email handler against a REAL SMTP server (aiosmtpd on a loopback socket): no smtplib fake, no HANDLERS swap
import socket                                                                         # noqa: E402
from email import message_from_bytes, policy                                          # noqa: E402

from backend.common.constants.BASettingKeyConstants import BASettingKeyConstants      # noqa: E402
from backend.repository import BASettingsRepository as settings_repo                  # noqa: E402
from .mail_server import MailServer                                                   # noqa: E402

FROM_ADDRESS = "basis@example.test"


def notifier_row(port, **overrides):
    """The notifier row the handler takes: the local test server's port, no TLS, a from address."""
    config = {BAFieldConstants.HOST: "127.0.0.1", BAFieldConstants.PORT: str(port), BAFieldConstants.SECURITY: BAVocabularyConstants.EMAIL_SECURITY_NONE,
              BAFieldConstants.FROM: FROM_ADDRESS}
    config.update(overrides)
    return Notifier(id=1, name="Mail", service=BAVocabularyConstants.SERVICE_EMAIL, enabled=True, created_at=1, config=config)


def _live_config(port):
    return {BAFieldConstants.HOST: "127.0.0.1", BAFieldConstants.PORT: str(port), BAFieldConstants.SECURITY: BAVocabularyConstants.EMAIL_SECURITY_NONE,
            BAFieldConstants.FROM: FROM_ADDRESS}


def _parsed(mail):
    return message_from_bytes(mail["raw"], policy=policy.default)


def _plain(mail):
    return _parsed(mail).get_body(preferencelist=("plain",)).get_content()


def _real_handler():
    return notifier.get(BAVocabularyConstants.SERVICE_EMAIL)                           # the registry's own handler: nothing replaced


def test_send_delivers_through_a_real_smtp_server():
    with MailServer() as mail:
        _real_handler().send(notifier_row(mail.port), "me@example.com", {BAFieldConstants.SUBJECT: "s", BAFieldConstants.BODY: "b"})
        assert mail.wait(1), "the real SMTP server captured the message"
        m = mail.messages[0]
        assert m["rcpt_tos"] == ["me@example.com"] and m["mail_from"] == FROM_ADDRESS
        parsed = _parsed(m)
        assert parsed["From"] == FROM_ADDRESS and parsed["To"] == "me@example.com" and parsed["Subject"] == "s"
        assert _plain(m).strip() == "b"


def test_send_authenticates_when_a_username_is_configured():
    handler = _real_handler()
    auth = {BAFieldConstants.USERNAME: "mailer", BAFieldConstants.PASSWORD: "s3cret"}
    with MailServer("mailer", "s3cret") as mail:
        handler.send(notifier_row(mail.port, **auth), "me@example.com", _message())
        assert mail.wait(1), "a send with the right credentials is accepted"
    with MailServer("mailer", "s3cret") as mail:
        with pytest.raises(BAUpstreamError) as e:
            handler.send(notifier_row(mail.port, **dict(auth, **{BAFieldConstants.PASSWORD: "wrong"})), "me@example.com", _message())
        assert e.value.key == BAErrorsConstants.errors.notifiers.sendFailed.key and e.value.params["to"] == "me@example.com"
        assert len(mail.messages) == 0, "the server refused the wrong password and stored nothing"


def test_check_against_a_real_server():
    handler = _real_handler()
    with MailServer() as mail:
        assert handler.check(notifier_row(mail.port)) == (True, str(BANotifyTextConstants.notify.check.ok))
    unused = socket.socket(); unused.bind(("127.0.0.1", 0)); closed_port = unused.getsockname()[1]; unused.close()   # nothing listens there
    ok, detail = handler.check(notifier_row(closed_port))
    assert ok is False and detail.startswith(str(BANotifyTextConstants.notify.check.failed).split("{")[0]), f"detail: {detail}"


def test_the_whole_chain_delivers_a_real_mail(client):
    with MailServer() as mail:
        nid = notifiers_service.add_notifier("Mail", SERVICE, _live_config(mail.port))[BAFieldConstants.ID]
        notifiers_service.add_entry(1, nid, "a@example.com")
        notifiers_service.add_entry(1, nid, "b@example.com")
        w = world(client); ts = H.now_ms(); put_board(w, ts, True); cycle(ts)
        assert event_notifier.flush() is True, "the worker drained the queue"
        assert mail.wait(2), "both entries received the digest through the real smtplib client"
        assert sorted(m["rcpt_tos"][0] for m in mail.messages) == ["a@example.com", "b@example.com"]
        assert len({str(_parsed(m)["Subject"]) for m in mail.messages}) == 1, "one digest, the same subject for both"
        bodies = [_plain(m) for m in mail.messages]
        assert bodies[0] == bodies[1] and "bybit BTCUSDT → binance BTCUSDT" in bodies[0] and "USDT → BTC → ETH → USDT" in bodies[0]


def test_the_sent_record_is_debug_logged(client):
    settings_repo.set_many({BASettingKeyConstants.LOG_LEVEL: "debug"})
    with MailServer() as mail:
        nid = notifiers_service.add_notifier("Mail", SERVICE, _live_config(mail.port))[BAFieldConstants.ID]
        notifiers_service.add_entry(1, nid, "a@example.com")
        w = world(client); ts = H.now_ms(); put_board(w, ts, True); cycle(ts)
        assert event_notifier.flush() is True and mail.wait(1), "the message was really sent"
    sent = BALogConstants.log.notify.sent % ("Mail", "a@example.com")
    records = [line for line in _log_lines() if " | BAEventNotifier | " in line and line.rsplit(" | ", 1)[1] == sent]
    assert records, f"the sent record is written: {_log_lines()[-5:]}"
    assert records[-1].split(" | ")[1].strip() == "DEBUG"
