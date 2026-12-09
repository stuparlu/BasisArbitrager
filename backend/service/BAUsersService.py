from ..common.security.BAPasswordHasher import BAPasswordHasher
from ..engine import hub
from ..repository.BAAuthenticationRepository import BAAuthenticationRepository as auth_repo
from ..repository.BAUsersRepository import BAUsersRepository as repo
from .BAAuthenticationService import BAAuthenticationService as auth
from .BAValidationService import BAValidationService as v
from ..common.constants.BAErrorsConstants import BAErrorsConstants

from ..common.dependencies.errors import BANotFoundError
from ..common.constants.BAFieldConstants import BAFieldConstants


def list_users(): return repo.list_all()


def add_user(username, email=None, password=None, is_admin=False):
    """Admin creates an account. With a password the user can log in (and must change it at the first login); without one they cannot yet."""
    username = v.text(username, BAErrorsConstants.errors.common.what.username)
    pw = BAPasswordHasher.hash_password(auth.check_password(password)) if password is not None else None
    return repo.add(username, auth.email(email), pw, bool(is_admin), must_change=pw is not None)


def update_user(uid, username=None, email=..., is_admin=None, is_active=None):
    repo.update(uid, v.text(username, BAErrorsConstants.errors.common.what.username) if username is not None else None, auth.email(email) if email is not ... else ..., is_admin, is_active)
    if is_active is False: hub.drop_user(uid)
    return repo.get(uid)


def set_password(uid, new_password):
    """Admin sets a new password: the user must change it at the next login and all their sessions end."""
    if not repo.get(uid): raise BANotFoundError(BAErrorsConstants.errors.users.notFound, id=uid)
    auth_repo.set_password(uid, BAPasswordHasher.hash_password(auth.check_password(new_password)), True)
    hub.drop_user(uid)
    return {BAFieldConstants.ID: uid}


def delete_user(uid):
    repo.delete(uid); hub.drop_user(uid)
    return {BAFieldConstants.DELETED: uid}
