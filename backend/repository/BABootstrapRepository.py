"""First-start seed: the single user 'admin' and its login. Nothing else is seeded (no exchanges, pairs, watchlist); the init/ folder
(not in version control) or the UI fills the rest. Idempotent; never overwrites an existing password."""
import os

from ..common.constants.BALogConstants import BALogConstants

from ..common.security.BAPasswordHasher import BAPasswordHasher
from ..database import tx
from .BARepositoryUtil import now
from ..common.constants.BAEnvironmentConstants import BAEnvironmentConstants
from ..common.constants.BAPatternConstants import BAPatternConstants
from ..common.constants.BASqlConstants import BASqlConstants
from ..common.logger import BALogger

log = BALogger(__name__.rsplit(BAPatternConstants.DOT, 1)[-1])          # the caller column: this module (= the class) name


def seed_defaults():
    """Creates 'admin' when the users table is empty, gives every user a user_auth row, and makes sure some administrator can log in:
    when no active administrator has a password, the first one gets env ADMIN_PASSWORD, or a random password written ONCE to the log
    (must_change_password=1 either way). Returns the generated password (so a database reset can show it) or None."""
    with tx() as c:
        c.execute(BASqlConstants.INSERT_USERS_FILTERED_EXISTS, (now(),))
        c.execute(BASqlConstants.INSERT_USER_AUTH_BY_USER)
        if not c.execute(BASqlConstants.SELECT_USER_AUTH_FILTERED_2).fetchone():             # e.g. a loaded database without auth rows
            c.execute(BASqlConstants.UPDATE_USER_AUTH_BY_USER_3)
        if c.execute(BASqlConstants.SELECT_USER_AUTH_FILTERED).fetchone(): return None
        r = c.execute(BASqlConstants.SELECT_USER_AUTH_BY_USER).fetchone()
        given = os.environ.get(BAEnvironmentConstants.ADMIN_PASSWORD, BAPatternConstants.EMPTY)
        password = given or BAPasswordHasher.random_password()
        c.execute(BASqlConstants.UPDATE_USER_AUTH_BY_USER_7, (BAPasswordHasher.hash_password(password), now(), r[0]))
    if given: log.warning(BALogConstants.log.bootstrap.passwordFromEnv, r[1])
    else: log.warning(BALogConstants.log.bootstrap.firstStart, r[1], password)
    return None if given else password
