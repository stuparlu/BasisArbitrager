# Logger plan — `BALogger` (backend)

One plan for this feature; the layer plan links here (`docs/backend/plan.md` §4.4).

## 1. Decisions (your words, binding)

1. ONE class does all logging: `backend/common/logger/BALogger.py`. Nothing else in the backend writes a log file.
2. Levels are an enum ordered by DETAIL, and filtering is one comparison with the threshold on the left
   (`configured >= record`): `DEBUG = 4`, `INFO = 3`, `WARNING = 2`, `ERROR = 1`, `NONE = 0` (DEBUG highest = most detailed,
   NONE lowest = nothing written). `NONE` then needs no special case: every record is above 0.
3. `BALogger` has an `enabled` property. Switch, level and retention live in the `settings` table (registry lines only —
   settings need no migration, `entity/BASettingEntity.py` builds them from `SETTINGS`).
4. Writes: one file per level per day, `basis_<level>_YYYY_MM_DD.log` (e.g. `basis_info_2026_12_11.log`, lower case), plus `server.log`
   (every level, one running file), into `<backend>/logs`.
5. The directory is **derived, never configured**: no env var, no setting. The app sits at the same path inside the container,
   so the logger resolves `logs/` from its own module location — `/app/backend/logs` in the image, exactly where the volume
   lands. Tests assign the class attribute; nothing else overrides it.
6. On the host the directory belongs to the DOCKER repo and is mounted like every other volume: real stack
   `${DOCKER_DIR:-${PWD}}/logs` (the `db`/`dbsock` bind-volume shape), test clone `docker/test/logs` (`./logs`, the shape that
   file already uses for `./config/nginx/conf`).
7. `server.log` gets a timestamp and is pruned of records older than `log.retain_days`; day files older than that are deleted.
8. `NONE` is selectable in the level dropdown (your answer) **and** `log.enabled` stays. Precedence: nothing is written when
   `enabled` is false OR the level is `none`; the help text of `log.enabled` says so, so the UI explains it itself.
9. Time is **Europe/Belgrade** (`TZ` on the backend service, in both compose files); a record carries milliseconds and offset.
10. uvicorn's own records (access + startup) are bridged into `server.log` — those lines are where the missing timestamp was.
11. The level is edited as a **dropdown**, not a number field (question 4 read as "go with your recommendation"; say so if
    you meant something else).
12. Every string lives in `backend/common/constants/BA<Type>Constants.py`, every fixed number in
    `backend/common/literals/BA<Type>Literals.py` — one class per file, class named after the file, no literal at a call site.
13. **No other class gets a log call until you say so** (held items: §5.4, §5.8).

## 2. What exists today (verified)

- `backend/common/logger/` — created by you, empty.
- `backend/logs/server.log` — 143 lines, last written **2 Dec**, all `INFO:` lines with no timestamp: a leftover from the
  deleted `start.sh` (`uvicorn … >> logs/server.log`). Uvicorn prints to the container's stdout now, so the file is dead and
  the whole `app/backend/logs/` folder goes away in step 2 (nothing will write there once the mount is `docker/logs`).
- Four `logging.getLogger(...)` call sites: `repository/BABootstrapRepository.py`, `database/BADatabaseMigration.py`
  (`basicConfig` + applied/edited), `engine/notifier/BAWebSocketsNotifier.py`,
  `engine/notifier/BAWebSocketsNotifierClient.py` — all on `uvicorn.error`, so today they surface only in `docker logs`.
- Settings: `Setting(key, group, label, type, default, min, max, unit, help)` with `type` = `int|float|bool` only; cached in
  `repository/BASettingsRepository.py`, refreshed on every write. Admin > Settings renders one card per `group` by itself;
  `components/display/settings-card.js` knows bool → checkbox, int/float → `NumberField` (no choice/dropdown yet, though
  `Dropdown`/`SelectField` exist elsewhere).
- Docker: the backend Dockerfile **deletes** `app/backend/logs` at build; `/app` is root-owned; the stack runs as uid 1000,
  your uid on the host, so a bind mount is writable without chown. `docker/.gitignore` has no `logs/` rule yet (the
  `database/*/*` + `!…/.gitkeep` pattern is the one to copy). `app/.gitignore` already ignores `backend/logs/` and `*.log`;
  `docker/logs` and `docker/test/logs` exist and are empty.

## 3. Design

```
backend/common/logger/
  BALogLevel.py     class BALogLevel(IntEnum): NONE, ERROR, WARNING, INFO, DEBUG
  BALogger.py       class BALogger + singleton `logger` at the bottom of its own module
  BALogHandler.py   logging.Handler that forwards uvicorn records into `logger` (step 6)
  __init__.py       the single import point (BALogger, logger, BALogLevel)
```

**One writer per process**: an instance carries only `owner`. The sink — lock, open handles, current day, last retention
value, directory — is class-level state of `BALogger`, so every `BALogger(...)` in the process appends to the same files
through the same lock and prunes once.

**API** — most of this backend is module-level functions, so the owner is passed explicitly:

```python
log = BALogger(__name__)               # module-level code: caller column = module name
log = BALogger(BAMonitoringScheduler)  # class: caller column = class name
log.info(BALogConstants.log.migration.applied, version)     # %-args, like today's getLogger calls
log.error(BALogConstants.log.hub.refreshFailed, error=exc)  # traceback appended, indented
```

**Directory**: `Path(__file__).resolve().parents[2] / BAEnvironmentConstants.LOG_DIR_NAME`, resolved once into the
class-level state.

**Emit path**, under that one `threading.Lock` (collector thread, request threads and the notifier loop hit the same files):

1. `if not (self.enabled and self._level.allows(level)): return` — `allows` is the one comparison, threshold on the left
   (`configured >= record`): `debug` passes everything, `error` only errors, `none` (0) nothing, no `NONE` special case.
2. Compose the record, append it to `basis_<level>_<day>.log` **and** `server.log` (handles cached per path, `a`, utf-8,
   flushed per record).
3. On the first record of a new day (and once at start-up): close handles, prune, reopen.

**Line format**

```
2026-12-11 14:23:51.123 +01:00 | INFO    | BAMonitoringScheduler  | collector   | scheduler: 12 markets queued, 3 deferred
```

- timestamp with milliseconds and UTC offset (a file copied off the box stays unambiguous);
- level padded to 7 so columns line up and `grep ' | ERROR'` is exact;
- caller = the class (or module) passed in, never truncated (a shortened name hides who spoke);
- thread name — the collector thread and the request pool are otherwise indistinguishable in one file;
- traceback lines follow their record, indented 4 spaces, no timestamp; the pruner drops an indented line with the record above.

**Settings** (group `Logging`; the Admin > Settings card appears by itself):

| key | type | default | range | label |
| --- | --- | --- | --- | --- |
| `log.enabled` | bool | `true` | — | Logging |
| `log.level` | choice, **derived from the enum** (`none`/`error`/`warning`/`info`/`debug`) | `info` | — | Level |
| `log.retain_days` | int | `7` | 1–365 | Keep log files |

The choice strings are `BALogLevel.<MEMBER>.name.lower()` — one source of truth, no second literal list. `Setting` gains
`type='choice'` + a `choices` tuple; `parse` validates membership (new error key `errors.setting.notAllowed` plus its frontend
text and the parity test). `settings-card.js` gains one branch: a `Dropdown` whose values are the choice strings and whose
labels pass through `title()` — display casing stays in the UI, the stored value stays `info`.

**Reading the settings**: `BALogger` reads them through `repository.BASettingsRepository.value(...)` **inside** the call —
lazy import, `try/except` → the fallback constants in `BALogLiterals` (`ENABLED_FALLBACK`, `INFO`, `RETAIN_DAYS_FALLBACK`).
Reasons: `repository/BABootstrapRepository.py` will import the logger, so a top-level repository import would be a cycle; and
the migration CLI runs before the database answers, when the defaults must hold instead of raising. One dict lookup per
record, and a change takes effect on the next record (no restart).

**Fallback**: when the directory cannot be created or written, every record goes to `sys.stderr` (the container's stdout) and
one `BALogConstants.log.logger.*` notice names the directory — logging never crashes the app, a broken mount stays visible.

**Prune** (`log.retain_days`): delete `basis*_<YYYY>_<MM>_<DD>.log` whose date is older than the cutoff; rewrite `server.log`
keeping records dated on/after the cutoff (`.tmp` + `os.replace`, under the lock). Runs at start-up, at each day change and
when `log.retain_days` changes.

**Docker** (step 7, on your order):

```yaml
# docker/docker-compose.yml — the volume shape of db/dbsock, mounted into the backend
  backend:
    environment:
      TZ: Europe/Belgrade
    volumes:
      - logs:/app/backend/logs
volumes:
  logs:
    driver: local
    driver_opts: {type: none, o: bind, device: "${DOCKER_DIR:-${PWD}}/logs"}

# docker/test/docker-compose.yml — this file's own relative-bind shape
    volumes:
      - ./logs:/app/backend/logs
```

`docker/.gitignore` gains `logs/*` + `!logs/.gitkeep` and `test/logs/*` + `!test/logs/.gitkeep` (same shape as `database/*/*`).

## 4. Suggested additions (your "what else")

| # | addition | why | cost |
| --- | --- | --- | --- |
| 1 | `thread` column | collector vs request threads in one file | free |
| 2 | milliseconds in the timestamp | cycles are 10 s, but retries/timeouts inside a cycle are sub-second | free |
| 3 | `error=` param appending a traceback | `run_cycle` swallows every fetch failure into `state.errors` and logs NOTHING — the biggest blindness in the app | ~10 lines |
| 4 | uvicorn bridge (`BALogHandler`) | the untimestamped lines were uvicorn's | ~20 lines |
| 5 | fill the silent spots: orchestrator cycle errors, deferred markets (debug), adapter failures (venue + market + type), auth lockouts, settings writes, backup/load/cleanup, ws connect/disconnect (debug) | a logger nobody calls proves nothing | per call site — **HELD** |
| 6 | a scan test that no module outside `common/logger/` imports `logging` | enforces "the only class that does logging", like `literals.test.mjs` does for `fetch` | arrives with §5.4, also **HELD** |
| 7 | Admin > Overview: a Logs card (last 200 records + download) | read the log without ssh | new endpoint — propose later |
| — | declined: `file:line` of the call site | needs a stack walk per record; the caller is passed explicitly | — |
| — | declined: per-area levels (`log.level.api`, …) | several truths for one knob; add only if you ask | — |

## 5. Steps (one concern each; you approve them one at a time)

1. **Constants + settings rows** — DONE 11 Dec: `BASettingKeyConstants.LOG_ENABLED/LOG_LEVEL/LOG_RETAIN_DAYS`;
   `BASettingsTextConstants.settings.{group,label,help}.log`; `BAPatternConstants` (file prefix, `%Y_%m_%d`, `.log`,
   `server.log`, separators, `%H:%M:%S`); `BAEnvironmentConstants.LOG_DIR_NAME`; `common/literals/BALogLiterals.py` (level pad
   7, millisecond digits, traceback indent); the three `SETTINGS` rows with `log.level` as a `choice` derived from
   `BALogLevel`; `type='choice'` in `Setting.parse` + the error key and its frontend text.
2. **`BALogLevel` + `BALogger` + `__init__`** — DONE 11 Dec: per-level/day files, `server.log`, rotation, prune, shared lock,
   lazy settings read, stderr fallback; the dead `app/backend/logs/` folder is deleted. Proved on the host without a database:
   the four thresholds (`debug` → all, `error` → errors only, `none`/`enabled=false` → nothing), a traceback indented under its
   record, old day files and old `server.log` records (with their traceback line) pruned, a fresh half kept, 8 threads × 200
   records landing exactly once in both files, and an unusable directory giving one notice plus records on stderr.
3. **Tests** — WRITTEN 11 Dec, NOT RUN (the suite waits for the last step): `tests/backend/test_logger.py` (level order and
   the five thresholds, line format incl. a message containing the separator, traceback indentation, one file per level and
   day, `_file_day`, 4 threads × 50 records, the three settings, off/`none`, the database-down fallback, an unknown stored
   level, both prunes, a changed retention, an unwritable directory, the singleton); `conftest.py`'s `quiet_logger` fixture
   points `BALogger.directory` at the test's `tmp_path` and resets the sink; `test_settings.py` now accepts the `choice` type
   and checks that a choice's default is one of its values.
4. **Repoint the four existing `getLogger` call sites** — DONE 11 Dec: `BABootstrapRepository`, `BADatabaseMigration` (its
   `basicConfig` is gone; the CLI keeps its `print`s for `status`/`applied:`), `BAWebSocketsNotifier`, `BAWebSocketsNotifierClient`
   (it never logged: the import is gone) all write through `BALogger`, `LOGGER_UVICORN`/`LOGGER_MIGRATE` are deleted, `logging`
   is imported ONLY by `common/logger/BALogHandler.py`, and `tests/backend/test_errors.py` fails if it reappears anywhere else.
4b. **No second output path** — DONE 11 Dec: the code never writes to stdout. `backend/docker/entrypoint.sh` starts
   `tail -F -n 0 /app/backend/logs/server.log` on the container's stdout and then `exec`s uvicorn, so `docker logs` shows
   exactly the file's records, and `BALogHandler` REMOVES uvicorn's own stdout handlers (verified on the clone: 7 lines, all in
   our format, 0 old-format lines). Extended calls: failed/succeeded login (name + address), collector thread started/stopped,
   websocket client connected/disconnected and sessions dropped, plus a start/stop record of the application.
   `test_auth.py` now checks the generated first password in `server.log` instead of `caplog`.
5. **Frontend** — DONE 11 Dec: the `choice` branch in `settings-card.js` (a `SelectField` whose options are the row's
   `choices`, labelled through `title()`; the Allowed column lists the values instead of a range) + jsdom coverage still
   pending with the suite. The `title` import is aliased `titleCase` because `SettingsCard({title, …})` binds that name.
6. **`BALogHandler` + lifespan** — DONE 11 Dec: the bridge is attached to `uvicorn` **and** `uvicorn.access` (uvicorn's access
   logger sets `propagate=False`, so a handler on `uvicorn` alone never sees those lines — that is exactly the timestamp that
   was missing), one handler per target, `install()` idempotent, uvicorn's stdout handlers untouched. `BAApplication.lifespan`
   installs it after the seed and writes one start-up record (version, level, folder). `BALogger.write(severity, message)` and
   `location()` were added for the bridge; `_trace` now accepts an `exc_info` tuple as well as an exception. Proved on the
   host with uvicorn's own logger shape: access line, startup line, warning and an `exception()` with its indented traceback,
   all in `server.log` and in their level files, no duplicate after a second `install()`.
7. **Docker** — DONE 11 Dec, images NOT built (yours to run): the backend Dockerfile creates and chowns `/app/backend/logs`
   (a scratch container can write without the mount); both compose files give the backend `TZ: Europe/Belgrade` and mount the
   log folder — `logs:/app/backend/logs` with a `logs` bind volume at `${DOCKER_DIR:-${PWD}}/logs` for the stack,
   `./logs:/app/backend/logs` (→ `docker/test/logs`) for the clone; `docker/.gitignore` now ignores `logs/*` and `test/logs/*`
   with their `.gitkeep`. `docker compose config` in both folders resolves the sources to `docker/logs` and `docker/test/logs`.
8. **HELD — fill the silent spots** (§4.5), collector errors first.
9. **Docs** — `docs/backend/diagrams/common/logger.mmd` + a node in `backend.mmd`, this file's step table, the skill.

## 6. Open

- Steps 1–3 are the buildable run: constants + the three settings rows, then the class, then its tests. 4–8 wait for your go.
- Still worth a word: question 4 read as "dropdown".

## 7. Rules that stay

- Server never capitalises: level names are stored lower-case, the UI `title()`s them; file names use the enum name as-is.
- No literal at a call site: formats, file patterns and every log text go to their constants file first.
- Log files are runtime state, never configuration: not in backups, never in git (the `docker/logs` folders hold a `.gitkeep`).
