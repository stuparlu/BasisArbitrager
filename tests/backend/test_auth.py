"""Authentication (docs/auth.md): login by user name or e-mail, sessions, throttling, who may call what, ownership, no sign-up."""
import pytest

from backend import database as db
from backend.common.literals.BASecurityLiterals import BASecurityLiterals as security
from backend.common.security.BAPasswordHasher import BAPasswordHasher
from backend.repository import BAAuthenticationRepository as auth_repo, BASettingsRepository as settings_repo, BAUsersRepository as users_repo
from backend.service import BAAuthenticationService as auth_service, BAUsersService as users_service
from . import helpers as H
from .conftest import ADMIN_PASSWORD
from .test_app import ROUTES
from .conftest import D

PW = "bob-password-123"


def make_user(name="bob", email="Bob@Example.com", password=PW, admin=False, changed=True):
    u = users_service.add_user(name, email, password, admin)
    if changed: auth_repo.clear_must_change(u.id)
    return u


def bob_client(client, **kw):
    u = make_user(**kw); c = client.fork(); assert c.login(kw.get("name", "bob"), kw.get("password", PW))[0] == 200
    return u, c


def sample(path): return path.replace("{uid}", "1").replace("{eid}", "1").replace("{aid}", "1").replace("{pid}", "1").replace("{mid}", "1").replace("{wid}", "1").replace("{rid}", "1").replace("{key}", "k").replace("{nid}", "1")


# ---- login
def test_first_start_admin_can_log_in_but_must_change_the_password(anon):
    s, u = anon.login("admin", ADMIN_PASSWORD)
    assert s == 200 and u["username"] == "admin" and u["is_admin"] and u["must_change_password"] and "password_hash" not in u
    assert anon.get("/api/auth/me")[0] == 200
    assert anon.get("/api/exchanges") == (403, D("password change required"))          # server-side, not only a modal
    assert anon.post("/api/auth/password", {"current_password": "wrong-password", "new_password": "a-new-password-1"}) == (400, D("the current password is wrong"))
    assert anon.post("/api/auth/password", {"current_password": ADMIN_PASSWORD, "new_password": "short"})[0] == 400
    assert anon.post("/api/auth/password", {"current_password": ADMIN_PASSWORD, "new_password": ADMIN_PASSWORD})[0] == 400
    assert anon.post("/api/auth/password", {"current_password": ADMIN_PASSWORD, "new_password": "a-new-password-1"}) == (200, {"changed": True})
    assert anon.get("/api/exchanges")[0] == 200 and anon.get("/api/auth/me")[1]["must_change_password"] is False
    assert anon.fork().login("admin", ADMIN_PASSWORD)[0] == 401 and anon.fork().login("admin", "a-new-password-1")[0] == 200


def test_login_by_username_or_email_case_insensitive(client):
    make_user()
    for ident in ("bob", "BOB", "bob@example.com", "Bob@Example.COM", "  bob  "):
        s, u = client.fork().login(ident, PW); assert s == 200 and u["username"] == "bob" and u["email"] == "bob@example.com", ident


def test_failures_look_identical_and_never_leak(client):
    make_user(); make_user("dora", None, None)                      # dora has no password
    make_user("eve", "eve@x.io", PW); users_repo.update(users_repo.list_all()[-1].id, is_active=False)
    bodies = {repr(client.fork().login(i, p)) for i, p in [("bob", "wrong-password-x"), ("nobody", PW), ("dora", PW), ("eve", PW), ("", "x"), ("bob", "")]}
    assert bodies == {repr((401, {"detail": "invalid credentials", "error": {"key": "errors.auth.invalidCredentials", "params": {}}}))}
    assert client.fork().post("/api/auth/login", {"login": "bob"})[0] == 422


def test_no_route_leaks_hash_or_token(client):
    make_user(); body = repr(client.get("/api/users")) + repr(client.get("/api/auth/me")) + repr(client.fork().login("bob", PW))
    assert "password_hash" not in body and "scrypt$" not in body
    assert "hash" not in " ".join(k for u in client.get("/api/users")[1] for k in u)
    assert "scrypt$" not in client.raw("GET", "/api/openapi.json" if False else "/openapi.json")["body"].decode()


def test_cookie_flags(client):
    make_user(); raw = client.fork()._call("POST", "/api/auth/login", b'{"login":"bob","password":"%s"}' % PW.encode())
    c = raw["headers"]["set-cookie"]; assert c.startswith("th_session=") and "HttpOnly" in c and "SameSite=lax" in c.replace("Lax", "lax") and "Path=/" in c and "Secure" not in c


# ---- sessions
def test_logout_ends_session(client):
    u, b = bob_client(client)
    assert b.get("/api/auth/me")[0] == 200 and b.post("/api/auth/logout") == (200, {"logged_out": True})
    assert b.cookie is None
    stale = b.fork(); stale.cookie = None
    assert b.get("/api/auth/me")[0] == 401


def test_stale_cookie_after_logout_is_dead_server_side(client):
    u, b = bob_client(client); old = b.cookie
    b.post("/api/auth/logout"); b.cookie = old
    assert b.get("/api/auth/me")[0] == 401


def test_idle_and_absolute_expiry(client):
    u, b = bob_client(client)
    with db.tx() as c: c.execute("UPDATE sessions SET last_seen_at=last_seen_at-?", (13 * 3600_000,))      # idle default 12 h
    assert b.get("/api/auth/me")[0] == 401
    u, b = bob_client(client, name="bob2", email="b2@x.io")
    with db.tx() as c: c.execute("UPDATE sessions SET expires_at=1 WHERE user_id=?", (u.id,))
    assert b.get("/api/auth/me")[0] == 401
    with db.tx() as c: assert c.execute("SELECT COUNT(*) FROM sessions WHERE user_id=?", (u.id,)).fetchone()[0] == 0     # the dead row is removed


def test_session_timeouts_come_from_settings(client):
    from backend.service import BASettingsService as ss
    ss.update({"auth.session_idle_h": 0.1})                       # 6 minutes
    u, b = bob_client(client)
    with db.tx() as c: c.execute("UPDATE sessions SET last_seen_at=last_seen_at-?", (7 * 60_000,))
    assert b.get("/api/auth/me")[0] == 401


def test_password_change_and_admin_reset_end_other_sessions(client):
    u, b1 = bob_client(client); b2 = client.fork(); assert b2.login("bob", PW)[0] == 200
    assert b1.post("/api/auth/password", {"current_password": PW, "new_password": "another-password-9"})[0] == 200
    assert b1.get("/api/auth/me")[0] == 200 and b2.get("/api/auth/me")[0] == 401           # the changing session stays, the other ends
    assert client.post(f"/api/users/{u.id}/password", {"new_password": "reset-by-admin-1"}) == (200, {"id": u.id})
    assert b1.get("/api/auth/me")[0] == 401
    b3 = client.fork(); assert b3.login("bob", "reset-by-admin-1")[0] == 200 and b3.get("/api/exchanges")[0] == 403      # must change it now


def test_deactivate_kills_sessions_and_blocks_login(client):
    u, b = bob_client(client)
    assert client.patch(f"/api/users/{u.id}", {"is_active": False})[0] == 200
    assert b.get("/api/auth/me")[0] == 401 and client.fork().login("bob", PW)[0] == 401
    client.patch(f"/api/users/{u.id}", {"is_active": True}); assert client.fork().login("bob", PW)[0] == 200


def test_delete_user_kills_sessions(client):
    u, b = bob_client(client)
    assert client.delete(f"/api/users/{u.id}")[0] == 200 and b.get("/api/auth/me")[0] == 401
    with db.tx() as c: assert c.execute("SELECT COUNT(*) FROM sessions").fetchone()[0] == 1 and c.execute("SELECT COUNT(*) FROM user_auth").fetchone()[0] == 1


# ---- throttling
def test_lockout_after_max_failures_then_frees(client):
    make_user()
    for _ in range(5): assert client.fork().login("bob", "wrong-password-x")[0] == 401
    c = client.fork()
    raw = c._call("POST", "/api/auth/login", b'{"login":"bob","password":"%s"}' % PW.encode())          # even the right password is refused while locked
    assert raw["status"] == 429 and int(raw["headers"]["retry-after"]) > 0
    with db.tx() as cn: cn.execute("UPDATE login_attempts SET ts=ts-?", (901_000,))
    assert client.fork().login("bob", PW)[0] == 200


def test_lockout_is_per_identifier_and_unknown_names_count_too(client):
    make_user(); make_user("carl", "c@x.io")
    def at(n):
        c = client.fork(); c.headers = {"x-forwarded-for": f"7.7.7.{n}"}; return c          # a different address each time: only the name is throttled
    for i in range(5): at(i).login("ghost", "x" * 12)
    assert at(9).login("ghost", "x" * 12)[0] == 429                                       # same answer a real name would get
    for who in ("bob", "carl"): assert at(10).login(who, PW)[0] == 200                    # other names are not locked


def test_success_clears_own_failures(client):
    make_user()
    for _ in range(4): client.fork().login("bob", "wrong-password-x")
    assert client.fork().login("bob", PW)[0] == 200
    for _ in range(4): client.fork().login("bob", "wrong-password-x")
    assert client.fork().login("bob", PW)[0] == 200


def test_ip_throttle_uses_forwarded_address(client):
    make_user(); a = client.fork(); a.headers = {"x-forwarded-for": "9.9.9.9"}
    for i in range(5): a.login(f"nobody{i}", "x" * 12)
    assert a.login("bob", PW)[0] == 429
    b = client.fork(); b.headers = {"x-forwarded-for": "8.8.8.8"}; assert b.login("bob", PW)[0] == 200


def test_throttle_settings(client):
    from backend.service import BASettingsService as ss
    ss.update({"auth.max_failures": 2}); make_user()
    for _ in range(2): client.fork().login("bob", "wrong-password-x")
    assert client.fork().login("bob", PW)[0] == 429


# ---- who may call what
def test_every_route_is_guarded(client, anon):
    for (m, p), level in ROUTES.items():
        if p.startswith("/api/") and level != "public":
            s, _ = anon.request(m, sample(p), {} if m != "GET" else None); assert s == 401, (m, p, s)
    for (m, p), level in ROUTES.items():
        if level == "session" and p != "/api/auth/login": assert anon.request(m, p, {})[0] == 401


def test_there_is_no_sign_up(client, anon):
    assert not [p for _, p in ROUTES if any(w in p for w in ("register", "signup", "sign-up"))]
    assert anon.post("/api/users", {"username": "mallory", "password": "mallory-password-1"})[0] == 401
    assert anon.post("/api/auth/register", {"username": "x"})[0] in (404, 405)
    u, b = bob_client(client)
    assert b.post("/api/users", {"username": "mallory", "password": "mallory-password-1"}) == (403, D("administrator only"))


def test_normal_user_is_limited(client):
    u, b = bob_client(client)
    for m, p, body in [("GET", "/api/users", None), ("POST", "/api/exchanges", {"name": "x", "kind": "cex", "api_base": "https://x"}), ("PATCH", "/api/settings", {"values": {}}),
                       ("POST", "/api/collector", {"collecting": True}), ("POST", "/api/refresh", None), ("GET", "/api/database", None), ("POST", "/api/database/cleanup", None),
                       ("GET", "/api/database/backup", None), ("POST", "/api/pairs", {"base": "A", "quote": "B"}), ("DELETE", "/api/pairs/1", None), ("DELETE", "/api/markets/1", None),
                       ("POST", f"/api/users/{u.id}/password", {"new_password": "hack-attempt-123"}), ("PATCH", f"/api/users/{u.id}", {"is_admin": True})]:
        assert b.request(m, p, body)[0] == 403, (m, p)
    assert b.patch(f"/api/users/{u.id}", {"is_admin": True})[0] == 403 and not users_repo.get(u.id).is_admin
    for p in ("/api/exchanges", "/api/pairs", "/api/settings", "/api/state", "/api/info"): assert b.get(p)[0] == 200, p


def test_the_admin_flag_is_what_counts(client):
    u, b = bob_client(client, admin=True)
    assert b.get("/api/users")[0] == 200 and b.get("/api/database")[0] == 200


# ---- ownership
def test_users_only_touch_their_own_data(client, fakes):
    w = H.world(); u, b = bob_client(client); alice = make_user("alice", "al@x.io")
    mine = b.post("/api/watchlist", {"user_id": u.id, "pair_id": w["pair"], "exchange_ids": [w["ex_a"], w["ex_b"]]})[1]["id"]
    theirs = H.watch(w["pair"], [w["ex_a"], w["ex_b"]], user_id=alice.id).id
    assert b.post("/api/watchlist", {"user_id": alice.id, "pair_id": w["pair"], "exchange_ids": [w["ex_a"]]})[0] == 403
    assert [x["id"] for x in b.get("/api/watchlist")[1]] == [mine] and [x["id"] for x in b.get(f"/api/watchlist?user_id={u.id}")[1]] == [mine]      # no user_id = own
    assert b.get(f"/api/watchlist?user_id={alice.id}")[0] == 403 and b.get(f"/api/dashboard?user_id={alice.id}")[0] == 403 and b.get(f"/api/dashboard?user_id={u.id}")[0] == 200
    assert b.patch(f"/api/watchlist/{theirs}", {"min_gap_bps": 1})[0] == 403 and b.delete(f"/api/watchlist/{theirs}")[0] == 403 and b.get(f"/api/history?watch_id={theirs}")[0] == 403
    assert b.get(f"/api/history?watch_id={mine}")[0] == 200 and b.delete(f"/api/watchlist/{mine}")[0] == 200
    assert b.get("/api/watchlist/999")[0] in (404, 405) and b.patch("/api/watchlist/999", {"enabled": True})[0] == 404
    assert len(client.get("/api/watchlist")[1]) == 1 and len(client.get(f"/api/watchlist?user_id={alice.id}")[1]) == 1                            # admin sees all / any


def test_accounts_and_credentials_are_private(client, fakes):
    w = H.world(); u, b = bob_client(client); alice = make_user("alice", "al@x.io")
    a_own = b.post("/api/accounts", {"user_id": u.id, "exchange_id": w["ex_a"], "label": "main"})[1]["id"]
    a_alice = client.post("/api/accounts", {"user_id": alice.id, "exchange_id": w["ex_a"], "label": "main"})[1]["id"]
    assert b.post("/api/accounts", {"user_id": alice.id, "exchange_id": w["ex_a"], "label": "x"})[0] == 403
    assert [a["id"] for a in b.get("/api/accounts")[1]] == [a_own] and b.get(f"/api/accounts?user_id={alice.id}")[0] == 403
    assert b.put(f"/api/accounts/{a_own}/credentials", {"credentials": {"api_key": "SECRETVALUE"}})[0] == 200
    for call in (b.put(f"/api/accounts/{a_alice}/credentials", {"credentials": {"api_key": "k"}}), b.delete(f"/api/accounts/{a_alice}/credentials/api_key"),
                 b.post(f"/api/accounts/{a_alice}/test"), b.patch(f"/api/accounts/{a_alice}", {"label": "z"}), b.delete(f"/api/accounts/{a_alice}")):
        assert call[0] == 403
    assert b.post(f"/api/accounts/{a_own}/test")[0] == 200
    assert {a["id"] for a in client.get("/api/accounts")[1]} == {a_own, a_alice}
    assert "SECRETVALUE" not in repr(b.get("/api/accounts")[1]) and "api_key" in repr(b.get("/api/accounts")[1])          # key names only


def test_reports_are_private(client, fakes):
    w = H.world(); u, b = bob_client(client); alice = make_user("alice", "al@x.io"); now = H.now_ms()
    H.watch(w["pair"], [w["ex_a"], w["ex_b"]], user_id=u.id); H.watch(w["pair"], [w["ex_a"], w["ex_b"]], user_id=alice.id)
    H.history_many([(w["m_a"], now - 1000, 99.9, 100.0), (w["m_b"], now - 1000, 101.0, 101.1)])
    mine = b.post("/api/reports", {"user_id": u.id, "minutes": 30}); assert mine[0] == 200, mine
    theirs = client.post("/api/reports", {"user_id": alice.id, "minutes": 30})[1]["id"]
    assert b.post("/api/reports", {"user_id": alice.id, "minutes": 30})[0] == 403
    assert [r["id"] for r in b.get("/api/reports")[1]] == [mine[1]["id"]] and b.get(f"/api/reports?user_id={alice.id}")[0] == 403
    assert b.get(f"/api/reports/{theirs}")[0] == 403 and b.delete(f"/api/reports/{theirs}")[0] == 403
    assert b.get(f"/api/reports/{mine[1]['id']}")[0] == 200 and client.get(f"/api/reports/{theirs}")[0] == 200


# ---- user administration
def test_admin_creates_and_edits_users(client):
    s, u = client.post("/api/users", {"username": "bob", "email": " Bob@Example.com ", "password": PW})
    assert s == 200 and u["email"] == "bob@example.com" and u["has_password"] and u["must_change_password"] and not u["is_admin"] and u["is_active"] and "password_hash" not in u
    assert client.post("/api/users", {"username": "bob2", "email": "bob@example.com", "password": PW}) == (400, D("e-mail 'bob@example.com' is already used"))
    assert client.post("/api/users", {"username": "bob", "password": PW}) == (400, D("user 'bob' already exists"))
    assert client.post("/api/users", {"username": "x1", "password": "short"})[0] == 400
    assert client.post("/api/users", {"username": "x2", "email": "not-an-email", "password": PW})[0] == 400
    s, u2 = client.post("/api/users", {"username": "nopass"}); assert s == 200 and not u2["has_password"] and client.fork().login("nopass", "")[0] == 401
    assert client.patch(f"/api/users/{u['id']}", {"email": None})[1]["email"] is None and client.patch(f"/api/users/{u['id']}", {"username": "robert"})[1]["email"] is None
    assert client.patch(f"/api/users/{u['id']}", {"email": "r@x.io", "is_admin": True})[1]["is_admin"] is True
    assert client.patch(f"/api/users/{u2['id']}", {"email": "r@x.io"})[0] == 400                      # taken
    assert client.post(f"/api/users/{u2['id']}/password", {"new_password": "tiny"})[0] == 400 and client.post("/api/users/999/password", {"new_password": PW})[0] == 404


def test_min_password_length_is_a_setting(client):
    from backend.service import BASettingsService as ss
    ss.update({"auth.password_min_len": 20}); assert client.post("/api/users", {"username": "a1", "password": PW})[0] == 400
    ss.update({"auth.password_min_len": 6}); assert client.post("/api/users", {"username": "a1", "password": "abcdef"})[0] == 200


def test_last_admin_is_protected(client):
    assert client.delete("/api/users/1") == (400, D("there must be at least one active administrator"))
    assert client.patch("/api/users/1", {"is_admin": False})[0] == 400 and client.patch("/api/users/1", {"is_active": False})[0] == 400
    assert client.get("/api/auth/me")[0] == 200 and users_repo.get(1).is_admin and users_repo.get(1).is_active          # rolled back
    u = make_user(admin=True)
    b = client.fork(); b.login("bob", PW)
    assert client.patch("/api/users/1", {"is_admin": False})[0] == 200 and b.delete(f"/api/users/{u.id}") == (400, D("there must be at least one active administrator"))


# ---- bootstrap, backup, reset
def test_bootstrap_generates_a_password_once_when_no_env(monkeypatch):
    from backend.repository import BABootstrapRepository as bootstrap
    from backend.common.logger import BALogger
    monkeypatch.delenv("ADMIN_PASSWORD")
    with db.tx() as c: c.execute("UPDATE user_auth SET password_hash=NULL")
    pw = bootstrap.seed_defaults()
    logged = (BALogger.location() / "server.log").read_text()       # the one-time password is written ONCE, to the log file
    assert pw and pw in logged and auth_service.login("admin", pw)[1].must_change_password
    assert bootstrap.seed_defaults() is None                                                         # a password exists: nothing is regenerated or logged


def test_bootstrap_never_overwrites_a_password(client):
    from backend.repository import BABootstrapRepository as bootstrap
    auth_repo.set_password(1, BAPasswordHasher.hash_password("chosen-password-1"), False)
    bootstrap.seed_defaults(); assert client.fork().login("admin", "chosen-password-1")[0] == 200


def test_bootstrap_repairs_a_database_without_auth_rows():
    from backend.repository import BABootstrapRepository as bootstrap
    with db.tx() as c: c.execute("DELETE FROM user_auth")
    bootstrap.seed_defaults(); u = users_repo.get(1)
    assert u.is_admin and u.is_active and u.has_password


def test_reset_returns_to_first_start_and_logs_everyone_out(client):
    from backend.service import BADatabaseService as database
    u, b = bob_client(client); r = client.post("/api/database/cleanup")
    assert r[0] == 200 and r[1]["admin_password"] is None                                            # ADMIN_PASSWORD is set in the tests: nothing generated
    assert b.get("/api/auth/me")[0] == 401 and client.get("/api/auth/me")[0] == 401
    with db.tx() as c: assert [r[0] for r in c.execute("SELECT username FROM users")] == ["admin"] and c.execute("SELECT COUNT(*) FROM sessions").fetchone()[0] == 0


def test_reset_reports_a_generated_password(monkeypatch):
    from backend.repository import BADatabaseRepository as database
    monkeypatch.delenv("ADMIN_PASSWORD"); pw = database.reset()["admin_password"]
    assert pw and auth_service.login("admin", pw)[0]


def test_backup_keeps_passwords_but_not_sessions_and_load_logs_out(client):
    u, b = bob_client(client)
    raw = client.raw("GET", "/api/database/backup")["body"]
    import gzip, json
    lines = [json.loads(l) for l in gzip.decompress(raw).splitlines()]
    tables = {l["t"] for l in lines if "t" in l}; assert "user_auth" in tables and not tables & {"sessions", "login_attempts"}
    assert any(l.get("t") == "user_auth" and any(str(v).startswith("scrypt$") for r in l["r"] for v in r) for l in lines)
    s = client.raw("POST", "/api/database/load", raw); assert s["status"] == 200, s
    assert b.get("/api/auth/me")[0] == 401 and client.get("/api/auth/me")[0] == 401
    assert client.login("bob", PW)[0] == 200 or client.fork().login("bob", PW)[0] == 200             # the restored hash still works


def test_migration_backfills_auth_rows_and_cascades():
    with db.tx() as c:
        assert c.execute("SELECT is_admin, is_active, must_change_password FROM user_auth WHERE user_id=1").fetchone()[:2] == (1, 1)
        with pytest.raises(db.DatabaseError): c.execute("INSERT INTO user_auth(user_id, email) VALUES(1, 'x')")                       # duplicate key
    users_service.add_user("c1", "x@y.io", None)
    with pytest.raises(ValueError): users_service.add_user("c2", "X@Y.io", None)
    with db.tx() as c:
        with pytest.raises(db.DatabaseError): c.execute("INSERT INTO user_auth(user_id, email) VALUES(1, 'UPPER@x.io')")


def test_health_is_public_and_touches_nothing(anon):
    assert anon.get("/api/health") == (200, {"ok": True})


def test_first_login_flag_survives_only_until_the_password_is_changed(client):
    u = users_service.add_user("newbie", None, PW)
    assert u.must_change_password
    c = client.fork(); assert c.login("newbie", PW)[1]["must_change_password"] is True
    assert c.get("/api/watchlist")[0] == 403 and c.post("/api/auth/logout")[0] == 200            # may still log out
    c = client.fork(); c.login("newbie", PW); c.post("/api/auth/password", {"current_password": PW, "new_password": "my-own-password-1"})
    assert c.get("/api/watchlist")[0] == 200 and not users_repo.get(u.id).must_change_password
