"""Versioned migrations. Files data/migrations/postgres/NNNN_name.sql are applied in name order, each once, inside one
transaction, and recorded in the schema_migrations table (version, checksum, applied_at). Applied files must not be edited
(a changed checksum only logs a warning); schema changes go into a new numbered file.
CLI (project root): python -m backend.database.BADatabaseMigration [status|up]"""
import hashlib, re, sys

from ..common.constants.BAErrorsConstants import BAErrorsConstants
from ..common.constants.BALogConstants import BALogConstants
from ..common.constants.BAEnvironmentConstants import BAEnvironmentConstants
from ..common.constants.BAFieldConstants import BAFieldConstants
from ..common.constants.BAPatternConstants import BAPatternConstants
from ..common.constants.BAVocabularyConstants import BAVocabularyConstants
from ..common.logger import BALogger

log = BALogger(__name__.rsplit(BAPatternConstants.DOT, 1)[-1])          # the caller column: this module (= the class) name
_NAME = re.compile(BAPatternConstants.MIGRATION_NAME_PATTERN)


def files(driver):
    """[(version, path)] sorted; refuses badly named files and duplicate numbers."""
    out = []
    for path in sorted(driver.migrations.glob(BAEnvironmentConstants.MIGRATION_FILE_GLOB)):
        if not _NAME.match(path.stem): raise RuntimeError(BAErrorsConstants.errors.migrations.badName.fill(name=path.name))
        out.append((path.stem, path))
    numbers = [version[:4] for version, _ in out]
    if len(numbers) != len(set(numbers)): raise RuntimeError(BAErrorsConstants.errors.migrations.duplicateNumber.fill(folder=driver.migrations))
    return out


def checksum(text): return hashlib.sha256(text.encode()).hexdigest()


def status(driver):
    """[(version, 'applied' | 'CHANGED' | 'pending')] for every migration file."""
    done, out = driver.applied(), []
    for version, path in files(driver):
        out.append((version, BAVocabularyConstants.STATE_PENDING if version not in done else BAFieldConstants.APPLIED if done[version] == checksum(path.read_text()) else BAVocabularyConstants.MIGRATION_CHANGED))
    return out


def run(driver):
    done, todo = driver.applied(), []
    for version, path in files(driver):
        sql = path.read_text(); value = checksum(sql)
        if version in done:
            if done[version] != value: log.warning(BALogConstants.log.migration.edited, version)
        else: todo.append((version, value, sql))
    if not todo: return []
    for version, value, sql in todo:
        driver.apply(version, value, sql); log.info(BALogConstants.log.migration.applied, version)
    return [version for version, _, _ in todo]


if __name__ == BAEnvironmentConstants.MAIN_MODULE:
    from . import database
    command = sys.argv[1] if len(sys.argv) > 1 else BAFieldConstants.STATUS
    if command == BAFieldConstants.STATUS:
        for version, state in status(database): print(f"{state:8}{BAPatternConstants.SPACE}{version}")
    elif command == BAFieldConstants.UP: print(BALogConstants.log.migration.appliedList, run(database) or BALogConstants.log.migration.nothingToDo)
    else: sys.exit(BALogConstants.log.migration.usage)
