"""The one logger: the level order, what a record looks like, the per-level/day files plus server.log, both prunes, and the
behaviour when the settings table cannot be read. Nothing here needs the network; the folder is the temporary one `quiet_logger`
installs in conftest, so no log file ever lands in the repository."""
import threading
from datetime import date, timedelta

import pytest

from backend.common.constants.BALogConstants import BALogConstants
from backend.common.constants.BASettingKeyConstants import BASettingKeyConstants as K
from backend.common.literals.BALogLiterals import BALogLiterals
from backend.common.logger import BALogger, BALogLevel, logger
from backend.entity import BY_KEY
from backend.repository import BASettingsRepository as settings_repo

RECORDS = (BALogLevel.ERROR, BALogLevel.WARNING, BALogLevel.INFO, BALogLevel.DEBUG)


def sink(): return BALogger.directory                        # the temporary folder of this test, set by conftest


def server(): return (sink() / "server.log").read_text().splitlines()


def message_of(line): return line.rsplit(" | ", 1)[1]


# ---- levels
def test_levels_are_ordered_by_detail_and_none_is_zero():
    assert [int(level) for level in BALogLevel] == [0, 1, 2, 3, 4]
    assert BALogLevel.choices() == ("none", "error", "warning", "info", "debug")
    assert BY_KEY[K.LOG_LEVEL].choices == BALogLevel.choices()          # the setting offers exactly the enum


@pytest.mark.parametrize("configured,written", [
    ("debug", ("ERROR", "WARNING", "INFO", "DEBUG")),
    ("info", ("ERROR", "WARNING", "INFO")),
    ("warning", ("ERROR", "WARNING")),
    ("error", ("ERROR",)),
    ("none", ()),
])
def test_the_configured_level_selects_records(configured, written):
    level = BALogLevel[configured.upper()]
    assert tuple(record.name for record in RECORDS if level.allows(record)) == written


def test_the_three_settings_are_registered():
    for key, kind, default in ((K.LOG_ENABLED, "bool", True), (K.LOG_LEVEL, "choice", "info"), (K.LOG_RETAIN_DAYS, "int", 7)):
        setting = BY_KEY[key]
        assert (setting.type, setting.default, setting.group, setting.label, setting.help) and setting.type == kind
        assert setting.default == default and setting.group == "Logging"


# ---- a record
def test_a_record_carries_timestamp_level_caller_thread_and_message():
    BALogger("BAMonitoringScheduler").info("scheduler: %s markets queued, %s deferred", 12, 3)
    stamp, level, caller, thread, message = server()[-1].split(" | ", 4)
    assert len(stamp.split(" ")[0].split("-")) == 3 and stamp[4] == "-" and "." in stamp and stamp[-5] in "+-"
    assert level == BALogLevel.INFO.name.ljust(BALogLiterals.LEVEL_PAD)
    assert (caller, thread, message) == ("BAMonitoringScheduler", threading.current_thread().name, "scheduler: 12 markets queued, 3 deferred")


def test_a_traceback_is_indented_under_its_record():
    try: 1 / 0
    except ZeroDivisionError as error: BALogger("BAProbe").error("cycle failed", error=error)
    lines = server()
    assert message_of(lines[0]) == "cycle failed"
    assert all(line.startswith(" " * BALogLiterals.TRACEBACK_INDENT) for line in lines[1:])
    assert lines[-1].strip().startswith("ZeroDivisionError")


def test_every_level_gets_its_file_and_server_log_holds_them_all():
    log = BALogger("BAProbe")
    log.info("i"); log.warning("w"); log.error("e")
    today = date.today().strftime("%Y_%m_%d")
    assert sorted(p.name for p in sink().iterdir()) == sorted(
        [f"basis_info_{today}.log", f"basis_warning_{today}.log", f"basis_error_{today}.log", "server.log"])
    assert [message_of(line) for line in server()] == ["i", "w", "e"]


def test_the_day_is_part_of_the_file_name():
    assert BALogger._level_file(BALogLevel.INFO, date(2026, 12, 11)).name == "basis_info_2026_12_11.log"
    assert BALogger._file_day("basis_info_2026_12_11.log") == date(2026, 12, 11)
    assert BALogger._file_day("server.log") is None and BALogger._file_day("basis_nope_2026_12_11.log") is None


def test_records_from_several_threads_all_land_once():
    def work(n):
        log = BALogger(f"BAThread{n}")
        for i in range(50): log.info("line %s of %s", i, n)
    threads = [threading.Thread(target=work, args=(n,)) for n in range(4)]
    [t.start() for t in threads]; [t.join() for t in threads]
    lines = server()
    assert len(lines) == 200 and len(set(lines)) == 200


# ---- the settings
def test_the_level_setting_drops_the_detailed_records():
    settings_repo.set_many({K.LOG_LEVEL: "error"})
    log = BALogger("BAProbe"); log.info("dropped"); log.error("kept")
    assert [message_of(line) for line in server()] == ["kept"]
    assert [p.name for p in sink().iterdir() if "INFO" in p.name] == []


@pytest.mark.parametrize("values", [{K.LOG_LEVEL: "none"}, {K.LOG_ENABLED: False}])
def test_switched_off_writes_nothing_at_all(values):
    settings_repo.set_many(values)
    BALogger("BAProbe").error("nothing")
    assert not sink().exists()


def test_settings_that_cannot_be_read_fall_back_to_the_literals(monkeypatch):
    def unavailable(key): raise RuntimeError("the database is not up yet")
    monkeypatch.setattr(settings_repo, "value", unavailable)
    log = BALogger("BAProbe")
    assert log.enabled is BALogLiterals.ENABLED_FALLBACK and log.retain_days == BALogLiterals.RETAIN_DAYS_FALLBACK
    assert log.level is BALogLevel.INFO
    log.info("still written")
    assert [message_of(line) for line in server()] == ["still written"]


def test_an_unknown_stored_level_reads_as_info(monkeypatch):
    monkeypatch.setattr(settings_repo, "value", lambda key: "loud" if key == K.LOG_LEVEL else BY_KEY[key].default)
    assert BALogger("BAProbe").level is BALogLevel.INFO


# ---- retention
def test_day_files_older_than_the_retention_are_deleted():
    settings_repo.set_many({K.LOG_RETAIN_DAYS: 7})
    sink().mkdir(parents=True)
    old = sink() / f"basis_info_{(date.today() - timedelta(days=30)).strftime('%Y_%m_%d')}.log"; old.write_text("old\n")
    foreign = sink() / "notes.log"; foreign.write_text("not ours\n")
    BALogger("BAProbe").info("fresh")
    assert not old.exists() and foreign.exists()


def test_server_log_keeps_only_the_records_inside_the_retention():
    settings_repo.set_many({K.LOG_RETAIN_DAYS: 7})
    sink().mkdir(parents=True)
    cutoff = date.today() - timedelta(days=7)
    old_day, new_day = (cutoff - timedelta(days=1)).strftime("%Y-%m-%d"), (cutoff + timedelta(days=1)).strftime("%Y-%m-%d")
    (sink() / "server.log").write_text(
        f"{old_day} 03:04:05.000 +0100 | ERROR   | BAProbe | MainThread | ancient\n"
        f"    Traceback (most recent call last):\n"
        f"{new_day} 03:04:05.000 +0100 | INFO    | BAProbe | MainThread | recent\n")
    BALogger("BAProbe").info("today")
    assert [message_of(line) for line in server()] == ["recent", "today"]      # the old record went with its traceback line


def test_a_changed_retention_prunes_on_the_next_record():
    sink().mkdir(parents=True)
    old = sink() / f"basis_info_{(date.today() - timedelta(days=20)).strftime('%Y_%m_%d')}.log"; old.write_text("old\n")
    settings_repo.set_many({K.LOG_RETAIN_DAYS: 30})
    BALogger("BAProbe").info("first")
    assert old.exists()
    settings_repo.set_many({K.LOG_RETAIN_DAYS: 1})
    BALogger("BAProbe").info("second")
    assert not old.exists()


# ---- the failures
def test_an_unwritable_directory_sends_the_records_to_stderr(tmp_path, capsys):
    blocker = tmp_path / "blocker"; blocker.write_text("a file where the folder should be")
    BALogger._close(); BALogger.directory = blocker / "logs"; BALogger._reported = False
    BALogger("BAProbe").info("nowhere to go")
    err = capsys.readouterr().err.splitlines()
    assert err[0].startswith(BALogConstants.log.logger.dirUnavailable.split("%s")[0])
    assert message_of(err[1]) == "nowhere to go"


def test_the_singleton_is_the_application():
    assert isinstance(logger, BALogger) and logger.owner == "BasisArbitrager"
