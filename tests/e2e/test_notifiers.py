"""The notifier flows against the RUNNING stack: the admin API of Admin > Notifiers (its Test button dials a mail catcher
started by this test — a real connection from the backend container), the user's own entries over the API, and a foreign
user's entry staying theirs. HTTP only: no database access, every created row removed in a finally."""
import uuid

import requests

from conftest import BASE
from mail_catcher import MailCatcher, host

CHECK_OK = "the service answered"                    # backend/common/constants/BANotifyTextConstants.py: notify.check.ok


def created_name(): return "e2e-mail-" + uuid.uuid4().hex[:8]


def create(stack, name, mail_host, port, **cfg):
    """POST a live e-mail notifier pointed at the catcher; returns its id (delete it in a finally)."""
    config = {"host": mail_host, "port": str(port), "security": "none", "from": "e2e@example.test", **cfg}
    r = stack.call("post", "notifiers", json={"name": name, "service": "email", "config": config})
    assert r.status_code == 200, f"create notifier: HTTP {r.status_code} {r.text[:300]}"
    return r.json()["id"]


def drop(stack, nid):
    """Delete the notifier when it is still there (its entries cascade)."""
    if nid is not None and any(n["id"] == nid for n in stack.get("notifiers")): stack.call("delete", f"notifiers/{nid}").raise_for_status()


def test_the_admin_notifier_flow_against_the_live_clone(stack):
    name = created_name()
    with MailCatcher() as mail:
        nid = create(stack, name, host(), mail.port)
        try:
            listed = next(n for n in stack.get("notifiers") if n["id"] == nid)
            assert (listed["name"], listed["service"], listed["enabled"], listed["users_count"], listed["secrets_set"]) == (name, "email", True, 0, [])
            assert "password" not in listed["config"], "the secret never comes back"
            assert (listed["config"]["host"], listed["config"]["port"]) == (host(), str(mail.port))
            r = stack.call("post", f"notifiers/{nid}/test")
            assert r.status_code == 200, f"test route: HTTP {r.status_code} {r.text[:300]}"
            assert r.json() == {"ok": True, "detail": CHECK_OK}, "the backend dialled the catcher and got its NOOP answer"
            r = stack.call("patch", f"notifiers/{nid}", json={"enabled": False}); assert r.status_code == 200 and r.json()["enabled"] is False
            r = stack.call("patch", f"notifiers/{nid}", json={"enabled": True}); assert r.status_code == 200 and r.json()["enabled"] is True
        finally:
            drop(stack, nid)
    assert all(n["id"] != nid for n in stack.get("notifiers")), "the notifier is gone"


def test_the_user_entry_flow_over_the_api(stack):
    name = created_name()
    with MailCatcher() as mail:
        nid = create(stack, name, host(), mail.port)
    try:
        r = stack.call("post", "notifiers/mine", json={"notifier_id": nid, "address": "E2E@Example.test"})
        assert r.status_code == 200, f"add entry: HTTP {r.status_code} {r.text[:300]}"
        entry = r.json()
        assert entry["address"] == "e2e@example.test" and entry["notifier_id"] == nid, "the address is cleaned"
        mine = stack.get("notifiers/mine")
        assert {"id": nid, "name": name, "service": "email"} in mine["notifiers"] and all("config" not in n for n in mine["notifiers"])
        assert any(e["id"] == entry["id"] and e["address"] == "e2e@example.test" for e in mine["entries"])
        r = stack.call("post", "notifiers/mine", json={"notifier_id": nid, "address": "E2E@Example.test"})
        assert r.status_code == 400 and "entryExists" in r.text, f"the same address again is refused: {r.text[:200]}"
        r = stack.call("post", "notifiers/mine", json={"notifier_id": nid, "address": "nope"})
        assert r.status_code == 400 and "badAddress" in r.text, f"a bad address is refused: {r.text[:200]}"
        stack.call("patch", f"notifiers/{nid}", json={"enabled": False}).raise_for_status()
        mine = stack.get("notifiers/mine")
        assert all(n["id"] != nid for n in mine["notifiers"]) and all(e["id"] != entry["id"] for e in mine["entries"]), "a disabled notifier hides its entries"
        stack.call("patch", f"notifiers/{nid}", json={"enabled": True}).raise_for_status()
        assert any(e["id"] == entry["id"] for e in stack.get("notifiers/mine")["entries"]), "the entry is back"
        r = stack.call("delete", f"notifiers/mine/{entry['id']}")
        assert r.status_code == 200 and r.json() == {"deleted": entry["id"]}
        assert all(e["id"] != entry["id"] for e in stack.get("notifiers/mine")["entries"])
        assert next(n for n in stack.get("notifiers") if n["id"] == nid)["users_count"] == 0
        stack.call("delete", f"notifiers/{nid}").raise_for_status()
        assert all(n["id"] != nid for n in stack.get("notifiers"))
    finally:
        drop(stack, nid)


def test_a_user_entry_of_another_user_is_not_touched(stack):
    name = created_name()
    username, pw0, pw1 = "e2e-nf-" + uuid.uuid4().hex[:8], "e2e-first-password-1", "e2e-final-password-2"
    r = stack.call("post", "users", json={"username": username, "password": pw0})
    assert r.status_code == 200, f"create user: HTTP {r.status_code} {r.text[:300]}"
    uid = r.json()["id"]
    other = requests.Session()
    try:
        other.post(f"{BASE}/api/auth/login", json={"login": username, "password": pw0}).raise_for_status()
        other.post(f"{BASE}/api/auth/password", json={"current_password": pw0, "new_password": pw1}).raise_for_status()
        other.post(f"{BASE}/api/auth/login", json={"login": username, "password": pw1}).raise_for_status()
        with MailCatcher() as mail:
            nid = create(stack, name, host(), mail.port)
        try:
            r = other.post(f"{BASE}/api/notifiers/mine", json={"notifier_id": nid, "address": "other@example.test"}, timeout=30)
            assert r.status_code == 200, f"their entry: HTTP {r.status_code} {r.text[:300]}"
            eid = r.json()["id"]
            r = stack.call("delete", f"notifiers/mine/{eid}")
            assert r.status_code == 404, f"another user's entry is not found: HTTP {r.status_code} {r.text[:200]}"
            mine = other.get(f"{BASE}/api/notifiers/mine", timeout=30)
            assert mine.status_code == 200 and any(e["id"] == eid for e in mine.json()["entries"]), "their entry is still there"
        finally:
            drop(stack, nid)
    finally:
        stack.call("delete", f"users/{uid}")
