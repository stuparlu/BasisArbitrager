-- trade-hydra SQLite migration 0005. The PostgreSQL twin lives in ../postgres/ and must stay equivalent.
-- User authentication (docs/auth.md). No self-registration and no e-mail verification: only an admin creates users.
--   user_auth       1:1 with users (PK = FK, cascades): login e-mail, password hash (NULL = cannot log in), admin/active flags
--   sessions        server-side login sessions; only the SHA-256 of the cookie token is stored
--   login_attempts  failed/successful logins, for throttling (pruned with the collector prune)
PRAGMA foreign_keys = ON;

CREATE TABLE user_auth(
  user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
  email TEXT UNIQUE CHECK(email IS NULL OR (email = lower(email) AND email LIKE '%_@_%')),
  password_hash TEXT,
  is_admin INTEGER NOT NULL DEFAULT 0 CHECK(is_admin IN (0,1)),
  is_active INTEGER NOT NULL DEFAULT 1 CHECK(is_active IN (0,1)),
  must_change_password INTEGER NOT NULL DEFAULT 0 CHECK(must_change_password IN (0,1)),
  password_changed_at INTEGER,
  last_login_at INTEGER);

CREATE TABLE sessions(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  token_hash TEXT NOT NULL UNIQUE,
  created_at INTEGER NOT NULL,
  last_seen_at INTEGER NOT NULL,
  expires_at INTEGER NOT NULL,
  user_agent TEXT,
  ip TEXT);
CREATE INDEX ix_sessions_user ON sessions(user_id);
CREATE INDEX ix_sessions_expires ON sessions(expires_at);

CREATE TABLE login_attempts(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  identifier TEXT NOT NULL,
  ip TEXT NOT NULL DEFAULT '',
  ts INTEGER NOT NULL,
  ok INTEGER NOT NULL CHECK(ok IN (0,1)));
CREATE INDEX ix_login_attempts_identifier ON login_attempts(identifier, ts);
CREATE INDEX ix_login_attempts_ip ON login_attempts(ip, ts);

-- every existing user gets a row; the user called 'admin' becomes the administrator (no password yet: see service/auth.py bootstrap)
INSERT INTO user_auth(user_id, is_admin) SELECT id, CASE WHEN username = 'admin' THEN 1 ELSE 0 END FROM users;
