"""Notifiers: the repository over the three tables of migration 0017 (notifiers, notifier_config, user_notifiers)."""
import pytest

from backend.common.dependencies.errors import BABadRequestError, BANotFoundError
from backend.database import tx
from backend.repository import BANotifiersRepository as repo, BAUsersRepository as users
from backend.service import BANotifiersService as service


def _created(nid, key):
    with tx() as c: return c.execute("SELECT created_at FROM notifier_config WHERE notifier_id=? AND config_key=?", (nid, key)).fetchone()[0]


def _count(table):
    with tx() as c: return c.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]


def test_a_notifier_with_its_config_is_stored_and_read_back():
    n = repo.add("Mail", "email", {"host": "smtp.example.com", "port": "587", "password": "s3cret"})
    assert (n.name, n.service, n.enabled) == ("Mail", "email", True)
    assert n.config == {"host": "smtp.example.com", "port": "587", "password": "s3cret"}
    assert repo.get(n.id) == n and repo.list_all() == [n]
    assert repo.get(999) is None


def test_users_count_counts_the_distinct_users_with_an_entry():
    n = repo.add("Mail", "email", {})
    bob = users.add("bob")
    repo.add_entry(1, n.id, "admin@example.com"); repo.add_entry(bob.id, n.id, "a@example.com"); repo.add_entry(bob.id, n.id, "b@example.com")
    assert (repo.get(n.id).users_count, repo.list_all()[0].users_count) == (2, 2)


def test_a_second_notifier_with_the_same_name_is_refused():
    repo.add("Mail", "email", {})
    with pytest.raises(BABadRequestError, match="a notifier named 'Mail' already exists"): repo.add("Mail", "email", {})
    other = repo.add("Work", "email", {})
    with pytest.raises(BABadRequestError, match="a notifier named 'Mail' already exists"): repo.update(other.id, name="Mail")


def test_update_changes_name_and_enabled():
    n = repo.add("Mail", "email", {})
    u = repo.update(n.id, name="Admin mail", enabled=False)
    assert (u.name, u.enabled) == ("Admin mail", False)
    u = repo.update(n.id, enabled=True)
    assert (u.name, u.enabled) == ("Admin mail", True)


def test_delete_removes_config_rows_and_user_entries():
    n = repo.add("Mail", "email", {"host": "smtp"})
    repo.add_entry(1, n.id, "a@example.com")
    repo.delete(n.id)
    assert repo.get(n.id) is None and repo.entries(1) == [] and _count("notifier_config") == 0
    with pytest.raises(BANotFoundError, match="notifier 1 not found"): repo.delete(n.id)


def test_a_missing_notifier_is_not_found():
    for call in (lambda: repo.update(999, name="x"), lambda: repo.delete(999), lambda: repo.set_config(999, {"host": "x"})):
        with pytest.raises(BANotFoundError, match="notifier 999 not found"): call()


def test_set_config_upserts_a_key_and_keeps_the_old_created_at():
    n = repo.add("Mail", "email", {"host": "smtp", "port": "587"})
    with tx() as c: c.execute("UPDATE notifier_config SET created_at=1 WHERE notifier_id=?", (n.id,))
    n = repo.set_config(n.id, {"host": "smtp2.example.com", "username": "u"})
    assert n.config == {"host": "smtp2.example.com", "port": "587", "username": "u"}
    assert _created(n.id, "port") == 1 and _created(n.id, "host") == 1 and _created(n.id, "username") > 10**12


def test_entries_of_a_user_are_kept_in_id_order():
    n = repo.add("Mail", "email", {})
    e1 = repo.add_entry(1, n.id, "a@example.com")
    e2 = repo.add_entry(1, n.id, "b@example.com")
    assert (e1.user_id, e1.notifier_id, e1.address) == (1, n.id, "a@example.com")
    assert [e.id for e in repo.entries(1)] == [e1.id, e2.id] and [e.address for e in repo.entries(1)] == ["a@example.com", "b@example.com"]
    with pytest.raises(BABadRequestError, match="'a@example.com' is already set for this notifier"): repo.add_entry(1, n.id, "a@example.com")
    with pytest.raises(BANotFoundError, match="notifier 999 not found"): repo.add_entry(1, 999, "x@example.com")


def test_delete_entry_belongs_to_the_user():
    n = repo.add("Mail", "email", {})
    bob = users.add("bob")
    e = repo.add_entry(1, n.id, "a@example.com")
    with pytest.raises(BANotFoundError, match=f"notification entry {e.id} not found"): repo.delete_entry(bob.id, e.id)      # another user's entry
    assert len(repo.entries(1)) == 1
    repo.delete_entry(1, e.id)
    with pytest.raises(BANotFoundError, match=f"notification entry {e.id} not found"): repo.delete_entry(1, e.id)


def test_for_user_returns_one_pair_per_entry_of_an_enabled_notifier():
    n = repo.add("Mail", "email", {"host": "smtp", "password": "s3cret"})
    other = repo.add("Work", "email", {"host": "smtp2"})
    bob = users.add("bob")
    repo.add_entry(1, n.id, "a@example.com"); repo.add_entry(1, n.id, "b@example.com"); repo.add_entry(1, other.id, "c@example.com")
    repo.update(other.id, enabled=False)
    pairs = repo.for_user(1)
    assert [(p[0].id, p[1]) for p in pairs] == [(n.id, "a@example.com"), (n.id, "b@example.com")]
    assert all(p[0].config == {"host": "smtp", "password": "s3cret"} for p in pairs)
    assert repo.for_user(bob.id) == [] and repo.for_user(999) == []


# ---- the service: validation, masking, the user's entries
from backend.common.constants.BAErrorsConstants import BAErrorsConstants          # noqa: E402
from backend.common.constants.BAFieldConstants import BAFieldConstants            # noqa: E402
from backend.common.constants.BAVocabularyConstants import BAVocabularyConstants  # noqa: E402

FULL = {BAFieldConstants.HOST: "smtp.example.com", BAFieldConstants.PORT: "587", BAFieldConstants.SECURITY: BAVocabularyConstants.EMAIL_SECURITY_STARTTLS,
        BAFieldConstants.USERNAME: "user", BAFieldConstants.PASSWORD: "s3cret", BAFieldConstants.FROM: "from@example.com"}


def _key(raises):
    return raises.value.key


def test_services_returns_the_email_descriptor():
    rows = service.services()
    assert [r[BAFieldConstants.SERVICE] for r in rows] == [BAVocabularyConstants.SERVICE_EMAIL]
    d = rows[0]
    assert d[BAFieldConstants.FIELDS] == [BAFieldConstants.HOST, BAFieldConstants.PORT, BAFieldConstants.SECURITY, BAFieldConstants.USERNAME, BAFieldConstants.PASSWORD, BAFieldConstants.FROM]
    assert d[BAFieldConstants.SECRETS] == [BAFieldConstants.PASSWORD] and d[BAFieldConstants.REQUIRED] == [BAFieldConstants.HOST, BAFieldConstants.FROM]
    assert d[BAFieldConstants.CHOICES][BAFieldConstants.SECURITY] == [BAVocabularyConstants.EMAIL_SECURITY_NONE, BAVocabularyConstants.EMAIL_SECURITY_STARTTLS, BAVocabularyConstants.EMAIL_SECURITY_SSL]


def test_a_notifier_is_masked_and_never_sent_with_its_secret():
    import json
    v = service.add_notifier("Admin mailbox", BAVocabularyConstants.SERVICE_EMAIL, FULL)
    assert v[BAFieldConstants.NAME] == "Admin mailbox" and v[BAFieldConstants.SECRETS_SET] == [BAFieldConstants.PASSWORD]
    assert v[BAFieldConstants.CONFIG] == {k: val for k, val in FULL.items() if k != BAFieldConstants.PASSWORD}
    assert "s3cret" not in json.dumps(service.list_notifiers()) and "s3cret" not in json.dumps(v)


def test_add_notifier_validates_name_service_and_config():
    with pytest.raises(BABadRequestError) as e: service.add_notifier("  ", BAVocabularyConstants.SERVICE_EMAIL, FULL)
    assert _key(e) == BAErrorsConstants.errors.validation.required.key
    with pytest.raises(BABadRequestError) as e: service.add_notifier("x" * 65, BAVocabularyConstants.SERVICE_EMAIL, FULL)
    assert _key(e) == BAErrorsConstants.errors.validation.tooLong.key
    with pytest.raises(BABadRequestError) as e: service.add_notifier("Mail", "nope", FULL)
    assert _key(e) == BAErrorsConstants.errors.notifiers.unknownService.key and e.value.params["service"] == "nope"
    with pytest.raises(BABadRequestError) as e: service.add_notifier("Mail", BAVocabularyConstants.SERVICE_EMAIL, dict(FULL, colour="blue"))
    assert _key(e) == BAErrorsConstants.errors.notifiers.unknownField.key and e.value.params["field"] == "colour"
    with pytest.raises(BABadRequestError) as e: service.add_notifier("Mail", BAVocabularyConstants.SERVICE_EMAIL, {BAFieldConstants.PORT: "587"})
    assert _key(e) == BAErrorsConstants.errors.notifiers.missingField.key and e.value.params["field"] == BAFieldConstants.HOST


def test_set_config_keeps_an_empty_secret_and_checks_the_merged_required_fields():
    n = service.add_notifier("Mail", BAVocabularyConstants.SERVICE_EMAIL, FULL)
    v = service.set_config(n[BAFieldConstants.ID], {BAFieldConstants.PASSWORD: "", BAFieldConstants.PORT: "465"})
    assert v[BAFieldConstants.CONFIG][BAFieldConstants.PORT] == "465" and v[BAFieldConstants.SECRETS_SET] == [BAFieldConstants.PASSWORD]
    assert repo.get(n[BAFieldConstants.ID]).config[BAFieldConstants.PASSWORD] == "s3cret"
    service.set_config(n[BAFieldConstants.ID], {BAFieldConstants.PASSWORD: "new-secret"})
    assert repo.get(n[BAFieldConstants.ID]).config[BAFieldConstants.PASSWORD] == "new-secret"
    with pytest.raises(BABadRequestError) as e: service.set_config(n[BAFieldConstants.ID], {"colour": "x"})
    assert _key(e) == BAErrorsConstants.errors.notifiers.unknownField.key
    with pytest.raises(BABadRequestError) as e: service.set_config(n[BAFieldConstants.ID], {BAFieldConstants.HOST: ""})
    assert _key(e) == BAErrorsConstants.errors.notifiers.missingField.key and e.value.params["field"] == BAFieldConstants.HOST
    assert repo.get(n[BAFieldConstants.ID]).config[BAFieldConstants.HOST] == "smtp.example.com"


def test_patch_notifier_toggles_enabled_and_delete_removes_it():
    n = service.add_notifier("Mail", BAVocabularyConstants.SERVICE_EMAIL, FULL)
    assert service.patch_notifier(n[BAFieldConstants.ID], enabled=False)[BAFieldConstants.ENABLED] is False
    assert service.patch_notifier(n[BAFieldConstants.ID], name="Admin mail")[BAFieldConstants.NAME] == "Admin mail"
    assert service.delete_notifier(n[BAFieldConstants.ID]) == {BAFieldConstants.DELETED: n[BAFieldConstants.ID]}
    with pytest.raises(BANotFoundError, match="notifier .* not found"): service.delete_notifier(n[BAFieldConstants.ID])


def test_test_notifier_of_an_unknown_service_answers_unknownService():
    n = repo.add("Strange", "nope", {"host": "smtp", "secret": "kept"})
    r = service.test_notifier(n.id)
    assert r[BAFieldConstants.OK] is False and r[BAFieldConstants.DETAIL] == BAErrorsConstants.errors.notifiers.unknownService.fill(service="nope")
    v = service.list_notifiers()[0]                                             # a removed handler must not crash the list: all keys shown, nothing masked
    assert v[BAFieldConstants.CONFIG] == {"host": "smtp", "secret": "kept"} and v[BAFieldConstants.SECRETS_SET] == []


def test_an_entry_may_be_added_on_a_disabled_notifier_but_the_user_does_not_see_it():
    n = service.add_notifier("Mail", BAVocabularyConstants.SERVICE_EMAIL, FULL)
    nid = n[BAFieldConstants.ID]
    service.patch_notifier(nid, enabled=False)
    e = service.add_entry(1, nid, "Me@Example.com")
    assert e[BAFieldConstants.ADDRESS] == "me@example.com"
    assert service.mine(1) == {BAFieldConstants.NOTIFIERS: [], BAFieldConstants.ENTRIES: []}
    assert len(repo.entries(1)) == 1                                            # stored on the disabled notifier, skipped by the dispatcher


def test_every_notifier_route_requires_a_session(anon):
    for method, path, body in (("get", "/api/notifiers", None), ("get", "/api/notifiers/services", None),
                               ("post", "/api/notifiers", _body()), ("patch", "/api/notifiers/1", {"enabled": False}),
                               ("delete", "/api/notifiers/1", None), ("put", "/api/notifiers/1/config", {"config": {}}),
                               ("post", "/api/notifiers/1/test", None), ("get", "/api/notifiers/mine", None),
                               ("post", "/api/notifiers/mine", {"notifier_id": 1, "address": "a@b.co"}),
                               ("delete", "/api/notifiers/mine/1", None)):
        status = getattr(anon, method)(path, body)[0] if body is not None else getattr(anon, method)(path)[0]
        assert status == 401, f"{method.upper()} {path} answered {status} without a session"


def test_entries_cleaned_listed_and_deleted_for_their_owner():
    assert service.mine(1) == {BAFieldConstants.NOTIFIERS: [], BAFieldConstants.ENTRIES: []}
    n = service.add_notifier("Mail", BAVocabularyConstants.SERVICE_EMAIL, FULL)
    nid = n[BAFieldConstants.ID]
    b = repo.add("Work", BAVocabularyConstants.SERVICE_EMAIL, FULL)
    e = service.add_entry(1, nid, "Me@Example.com")
    assert e[BAFieldConstants.ADDRESS] == "me@example.com" and e[BAFieldConstants.NOTIFIER_ID] == nid
    m = service.mine(1)
    assert m[BAFieldConstants.NOTIFIERS] == [{BAFieldConstants.ID: nid, BAFieldConstants.NAME: "Mail", BAFieldConstants.SERVICE: BAVocabularyConstants.SERVICE_EMAIL},
                                             {BAFieldConstants.ID: b.id, BAFieldConstants.NAME: "Work", BAFieldConstants.SERVICE: BAVocabularyConstants.SERVICE_EMAIL}]
    assert m[BAFieldConstants.ENTRIES] == [e]
    second = service.add_entry(1, nid, "other@example.com")
    assert len(service.mine(1)[BAFieldConstants.ENTRIES]) == 2
    with pytest.raises(BABadRequestError) as err: service.add_entry(1, nid, "me@example.com")
    assert _key(err) == BAErrorsConstants.errors.notifiers.entryExists.key
    with pytest.raises(BABadRequestError) as err: service.add_entry(1, nid, "nope")
    assert _key(err) == BAErrorsConstants.errors.notifiers.badAddress.key
    with pytest.raises(BANotFoundError): service.add_entry(1, 999, "a@example.com")
    bob = users.add("bob")
    assert service.mine(bob.id) == {BAFieldConstants.NOTIFIERS: [{BAFieldConstants.ID: nid, BAFieldConstants.NAME: "Mail", BAFieldConstants.SERVICE: BAVocabularyConstants.SERVICE_EMAIL},
                                                                 {BAFieldConstants.ID: b.id, BAFieldConstants.NAME: "Work", BAFieldConstants.SERVICE: BAVocabularyConstants.SERVICE_EMAIL}], BAFieldConstants.ENTRIES: []}
    assert service.add_entry(bob.id, b.id, "bob@example.com")[BAFieldConstants.ADDRESS] == "bob@example.com"
    assert service.delete_entry(1, second[BAFieldConstants.ID]) == {BAFieldConstants.DELETED: second[BAFieldConstants.ID]}
    assert [x[BAFieldConstants.ID] for x in service.mine(1)[BAFieldConstants.ENTRIES]] == [e[BAFieldConstants.ID]]
    service.patch_notifier(nid, enabled=False)
    m = service.mine(1)
    assert nid not in [x[BAFieldConstants.ID] for x in m[BAFieldConstants.NOTIFIERS]] and m[BAFieldConstants.ENTRIES] == []


# ---- the HTTP layer
from backend.repository import BAAuthenticationRepository as auth_repo              # noqa: E402


def _body(**over):
    body = {"name": "Admin mailbox", "service": BAVocabularyConstants.SERVICE_EMAIL, "config": dict(FULL)}
    body.update(over)
    return body


def test_notifier_routes_lifecycle(client):
    assert client.get("/api/notifiers") == (200, [])
    s, n = client.post("/api/notifiers", _body())
    assert s == 200 and n["secrets_set"] == [BAFieldConstants.PASSWORD] and BAFieldConstants.PASSWORD not in n["config"]
    assert "s3cret" not in str(n) and "s3cret" not in str(client.get("/api/notifiers"))
    assert client.get("/api/notifiers")[1][0]["id"] == n["id"]
    assert [x["service"] for x in client.get("/api/notifiers/services")[1]] == [BAVocabularyConstants.SERVICE_EMAIL]
    nid = n["id"]
    assert client.patch(f"/api/notifiers/{nid}", {"enabled": False})[1]["enabled"] is False
    v = client.put(f"/api/notifiers/{nid}/config", {"config": {"port": "465"}})[1]
    assert v["config"]["port"] == "465" and BAFieldConstants.PASSWORD not in v["config"] and v["secrets_set"] == [BAFieldConstants.PASSWORD]
    assert client.delete(f"/api/notifiers/{nid}") == (200, {"deleted": nid})
    assert client.delete(f"/api/notifiers/{nid}")[0] == 404


def test_the_notifier_routes_refuse_a_bad_body(client):
    assert client.post("/api/notifiers", {"name": "Mail"})[0] == 422
    assert client.put("/api/notifiers/1/config", {"config": "x"})[0] == 422
    s, b = client.post("/api/notifiers", _body(service="nope"))
    assert s == 400 and b["error"]["key"] == "errors.notifiers.unknownService"
    s, b = client.post("/api/notifiers", _body(config=dict(FULL, colour="blue")))
    assert s == 400 and b["error"]["key"] == "errors.notifiers.unknownField"
    s, b = client.post("/api/notifiers", _body(config={BAFieldConstants.PORT: "587"}))
    assert s == 400 and b["error"]["key"] == "errors.notifiers.missingField"


def test_the_notifier_test_route_asks_the_handler(client, monkeypatch):
    from backend.engine import notifier as notifiers
    n = client.post("/api/notifiers", _body())[1]
    monkeypatch.setattr(notifiers.get(BAVocabularyConstants.SERVICE_EMAIL), "check", lambda notifier: (True, "the service answered"))
    assert client.post(f"/api/notifiers/{n['id']}/test") == (200, {"ok": True, "detail": "the service answered"})


def test_mine_routes_and_the_permission_matrix(client, anon):
    from backend.service import BAUsersService as users_service
    nid = client.post("/api/notifiers", _body())[1]["id"]
    assert client.get("/api/notifiers/mine")[1] == {"notifiers": [{"id": nid, "name": "Admin mailbox", "service": "email"}], "entries": []}
    s, e = client.post("/api/notifiers/mine", {"notifier_id": nid, "address": "a@b.co"})
    assert s == 200 and e["address"] == "a@b.co"
    s, e2 = client.post("/api/notifiers/mine", {"notifier_id": nid, "address": "second@b.co"})
    assert s == 200 and e2["id"] != e["id"]
    s, b = client.post("/api/notifiers/mine", {"notifier_id": nid, "address": "a@b.co"})
    assert s == 400 and b["error"]["key"] == "errors.notifiers.entryExists"
    s, b = client.post("/api/notifiers/mine", {"notifier_id": nid, "address": "nope"})
    assert s == 400 and b["error"]["key"] == "errors.notifiers.badAddress"
    assert client.delete(f"/api/notifiers/mine/{e['id']}") == (200, {"deleted": e["id"]})
    assert client.delete(f"/api/notifiers/mine/{e['id']}")[0] == 404

    bob = users_service.add_user("bob", None, "bob-password-123"); auth_repo.clear_must_change(bob.id)
    other = client.fork(); assert other.login("bob", "bob-password-123")[0] == 200
    assert other.get("/api/notifiers")[0] == 403 and other.post("/api/notifiers", _body())[0] == 403 and other.get("/api/notifiers/services")[0] == 403
    mine = other.get("/api/notifiers/mine")
    assert mine[0] == 200 and mine[1] == {"notifiers": [{"id": nid, "name": "Admin mailbox", "service": "email"}], "entries": []}
    assert other.post("/api/notifiers/mine", {"notifier_id": nid, "address": "bob@x.io"})[0] == 200
    assert other.delete(f"/api/notifiers/mine/{e2['id']}")[0] == 404                      # an entry id of another user
    assert len(client.get("/api/notifiers/mine")[1]["entries"]) == 1                      # the admin's own entry stayed
    assert anon.get("/api/notifiers")[0] == 401 and anon.get("/api/notifiers/mine")[0] == 401 and anon.post("/api/notifiers", _body())[0] == 401
