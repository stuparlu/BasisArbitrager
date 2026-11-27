from ..repository import users as repo
from . import validation as v


def list_users(): return repo.list_all()


def add_user(name): return repo.add(v.text(name, "name"))


def rename_user(uid, name):
    name = v.text(name, "name"); repo.rename(uid, name)
    return {"id": uid, "name": name}


def delete_user(uid): repo.delete(uid); return {"deleted": uid}
