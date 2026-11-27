"""Apply the SQLite schema.sql to arb.db. Backs up first; rebuilds exchange_credentials from the old env-name layout if needed.
Run from the project root: python -m backend.db.apply_schema"""
import shutil, sqlite3, time

from .sqlite import ROOT, SqliteDatabase

engine = SqliteDatabase()
db, schema = engine.path, engine.schema
bak = ROOT / "data" / "db_backups"; bak.mkdir(exist_ok=True)
shutil.copy(db, bak / f"arb.db.{int(time.time())}.bak")
env = {}
envf = ROOT / ".env"
if envf.exists():
    env = dict(l.split("=", 1) for l in envf.read_text().splitlines() if "=" in l and not l.startswith("#"))
c = sqlite3.connect(db, isolation_level=None)
c.execute("PRAGMA foreign_keys=OFF")
old = []
if c.execute("select 1 from pragma_table_info('exchange_credentials') where name='api_key_env'").fetchone():
    old = c.execute("select account_id, exchange_id, api_key_env, api_secret_env, created_at from exchange_credentials").fetchall()
    c.execute("DROP TABLE exchange_credentials")
c.executescript(schema.read_text())
for a, e, ke, se, ts in old:
    for k, v in (("api_key", env.get(ke)), ("api_secret", env.get(se))):
        if v: c.execute("INSERT OR IGNORE INTO exchange_credentials(account_id,exchange_id,credential_key,credential_value,created_at) VALUES(?,?,?,?,?)", (a, e, k, v, ts))
print("fk check:", c.execute("pragma foreign_key_check").fetchall())
print([(r[0], r[1], r[2], r[3], len(r[4])) for r in c.execute("select * from exchange_credentials")])
print([r[1] for r in c.execute("pragma table_info(exchange_credentials)")])
