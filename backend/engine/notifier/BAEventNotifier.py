"""Turns the events a collector cycle just opened into notification messages: one digest per user, sent to every entry
(notifier + address) the user added, through that notifier's service handler on a worker thread — the collector cycle
never waits on the service. Never raises."""
import queue
import threading
import time

from ...common.constants.BAFieldConstants import BAFieldConstants
from ...common.constants.BALogConstants import BALogConstants
from ...common.constants.BANotifyTextConstants import BANotifyTextConstants
from ...common.constants.BAPatternConstants import BAPatternConstants
from ...common.literals.BAEngineLiterals import BAEngineLiterals
from ...common.logger import BALogger
from ...repository import BANotifiersRepository as repo

log = BALogger(__name__.rsplit(BAPatternConstants.DOT, 1)[-1])          # the caller column: this module's name


class BAEventNotifier:
    """Turns the events a collector cycle just opened into notification messages: one digest per user, sent to every entry
    (notifier + address) the user added, through that notifier's service handler on a worker thread — the collector cycle
    never waits on the service. Never raises."""

    def __init__(self):
        self._queue = queue.Queue(maxsize=BAEngineLiterals.NOTIFY_QUEUE_MAX)
        self._worker = None
        self._lock = threading.Lock()

    def notify(self, events):
        """`events`: the list BAEventsRepository.sync returned for this cycle's rising edges. Never raises."""
        if not events: return
        try:
            by_user = {}
            for e in events: by_user.setdefault(e[BAFieldConstants.USER_ID], []).append(e)
            for user_id, rows in by_user.items():
                pairs = repo.for_user(user_id)
                if not pairs:
                    log.debug(BALogConstants.log.notify.noNotifiers, user_id)
                    continue
                message = self._message(rows)
                self._start()
                for notifier, address in pairs:
                    try: self._queue.put_nowait((notifier, address, message))
                    except queue.Full: log.warning(BALogConstants.log.notify.queueFull)
        except Exception as e:
            log.error(BALogConstants.log.notify.dispatchFailed, error=e)

    def deliver(self, item):
        """One queue item: (notifier, address, message) — handed to the notifier's service handler."""
        notifier, address, message = item
        from . import get                                    # late import: this package's __init__ imports this module
        handler = get(notifier.service)
        if handler is None:
            log.warning(BALogConstants.log.notify.unknownService, notifier.service)
            return
        handler.send(notifier, address, message)
        log.debug(BALogConstants.log.notify.sent, notifier.name, address)

    def flush(self, timeout=BAEngineLiterals.NOTIFY_FLUSH_S):
        """True when the queue drained inside the timeout, False otherwise (never blocks forever)."""
        end = time.monotonic() + timeout
        with self._queue.all_tasks_done:
            while self._queue.unfinished_tasks:
                remaining = end - time.monotonic()
                if remaining <= 0: return False
                self._queue.all_tasks_done.wait(remaining)
        return True

    def reset(self):
        """Drop everything still queued (the tests' clean_db): a task_done per dropped item keeps the counter consistent."""
        while True:
            try: self._queue.get_nowait()
            except queue.Empty: return
            self._queue.task_done()

    def _start(self):
        """The one daemon worker thread, created lazily on the first enqueue."""
        with self._lock:
            if self._worker is None or not self._worker.is_alive():
                self._worker = threading.Thread(name=BAFieldConstants.NOTIFIER, target=self._work, daemon=True)
                self._worker.start()

    def _work(self):
        while True:
            item = self._queue.get()
            try: self.deliver(item)
            except Exception as e: log.error(BALogConstants.log.notify.failed, item[0].name, error=e)
            finally: self._queue.task_done()

    def _message(self, events):
        """The digest of one user's new events: {subject, body}."""
        subject = (BANotifyTextConstants.notify.subject.one.fill(label=events[0][BAFieldConstants.LABEL]) if len(events) == 1
                   else BANotifyTextConstants.notify.subject.many.fill(count=len(events)))
        lines = [BANotifyTextConstants.notify.body.heading] + [self._line(e) for e in events]
        return {BAFieldConstants.SUBJECT: subject, BAFieldConstants.BODY: BAPatternConstants.NEWLINE.join(lines)}

    @staticmethod
    def _line(e):
        """One event line: the size variant when the event carries a size, the plain one otherwise."""
        net_bps = f"{float(e[BAFieldConstants.NET_BPS_START]):.2f}"
        when = time.strftime(str(BANotifyTextConstants.notify.body.timeFormat), time.localtime(e[BAFieldConstants.STARTED_AT] / 1000))
        size = e.get(BAFieldConstants.SIZE)
        if size is None:
            return BANotifyTextConstants.notify.body.eventNoSize.fill(type=e[BAFieldConstants.TYPE], label=e[BAFieldConstants.LABEL], net_bps=net_bps, time=when)
        return BANotifyTextConstants.notify.body.event.fill(type=e[BAFieldConstants.TYPE], label=e[BAFieldConstants.LABEL], net_bps=net_bps,
                                                             size=f"{float(size):g}", asset=e.get(BAFieldConstants.SIZE_ASSET) or BAPatternConstants.EMPTY, time=when)


event_notifier = BAEventNotifier()
