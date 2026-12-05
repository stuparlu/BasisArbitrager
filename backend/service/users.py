from .. import security
from ..engine import hub
from ..repository import auth as auth_repo, users as repo
from . import auth, validation as v


def list_users(): return repo.list_all()


def add_user(username, email=None, password=None, is_admin=False):
    """Admin creates an account. With a password the user can log in (and must change it at the first login); without one they cannot yet."""
    username = v.text(username, "username")
    pw = security.hash_password(auth.check_password(password)) if password is not None else None
    return repo.add(username, auth.email(email), pw, bool(is_admin), must_change=pw is not None)


def rename_user(uid, username):
    username = v.text(username, "username"); repo.rename(uid, username)
    return {"id": uid, "username": username}


def update_user(uid, username=None, email=..., is_admin=None, is_active=None):
    repo.update(uid, v.text(username, "username") if username is not None else None, auth.email(email) if email is not ... else ..., is_admin, is_active)
    if is_active is False: hub.drop_user(uid)
    return repo.get(uid)


def set_password(uid, new_password):
    """Admin sets a new password: the user must change it at the next login and all their sessions end."""
    if not repo.get(uid): raise LookupError(f"user {uid} not found")
    auth_repo.set_password(uid, security.hash_password(auth.check_password(new_password)), True)
    hub.drop_user(uid)
    return {"id": uid}


def delete_user(uid):
    repo.delete(uid); hub.drop_user(uid)
    return {"deleted": uid}
