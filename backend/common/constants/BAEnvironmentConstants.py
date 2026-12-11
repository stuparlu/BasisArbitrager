"""Environment, file and logger names."""


class BAEnvironmentConstants:
    ADMIN_PASSWORD = 'ADMIN_PASSWORD'
    BACKUP_PREFIX = 'basisarbitrager-'
    BACKUP_SUFFIX = '.jsonl.gz'
    DB_CONNECT_WAIT_S = 'DB_CONNECT_WAIT_S'
    DB_NAME = 'DB_NAME'
    DB_PORT = 'DB_PORT'
    DB_SOCKET_DIR = 'DB_SOCKET_DIR'
    DB_USER = 'DB_USER'
    DEFAULT_DB_PORT = '5432'
    DEFAULT_DB_SOCKET_DIR = '/run/basisarbitrager-db'
    LOG_DIR_NAME = 'logs'
    LOGGER_MIGRATE = 'basisarbitrager.migrate'
    LOGGER_UVICORN = 'uvicorn.error'
    LOGGER_UVICORN_ACCESS = 'uvicorn.access'
    LOGGER_UVICORN_ROOT = 'uvicorn'
    MAIN_MODULE = '__main__'
    MIGRATIONS_DIR = 'BASISARBITRAGER_MIGRATIONS'
    MIGRATION_FILE_GLOB = '*.sql'
    SEED_PASSWORD = 'dummy-password'
    VERSION = 'BASISARBITRAGER_VERSION'
