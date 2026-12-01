from ..repository import users as repo
from . import validation as v


def list_users(): return repo.list_all()


def add_user(username): return repo.add(v.text(username, "username"))


def rename_user(uid, username):
    username = v.text(username, "username"); repo.rename(uid, username)
    return {"id": uid, "username": username}


def delete_user(uid): repo.delete(uid); return {"deleted": uid}
