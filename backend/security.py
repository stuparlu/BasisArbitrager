"""Password hashing and session tokens (stdlib only, no dependency). Pure functions: no database, no HTTP.
Stored hash: scrypt$N$r$p$salt_b64$hash_b64 (parameters travel with the hash, so they can be raised later without breaking old hashes)."""
import base64, hashlib, hmac, os, secrets

SCRYPT_N, SCRYPT_R, SCRYPT_P = 2 ** 14, 8, 1             # ~16 MB and ~50 ms per hash
_DKLEN = 32
MAX_PASSWORD_CHARS = 1024                                # scrypt cost does not depend on length, but the request body should not be huge


def _b64(b): return base64.b64encode(b).decode()


def _scrypt(password, salt, n, r, p):
    return hashlib.scrypt(password.encode(), salt=salt, n=n, r=r, p=p, dklen=_DKLEN, maxmem=128 * n * r * 2 + 1024 * 1024)


def hash_password(password):
    salt = os.urandom(16)
    return f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${_b64(salt)}${_b64(_scrypt(password, salt, SCRYPT_N, SCRYPT_R, SCRYPT_P))}"


def verify_password(password, stored):
    """True when `password` matches the stored hash. A missing or unparsable hash never matches (and still costs one hash, so timing is the same)."""
    try:
        scheme, n, r, p, salt, want = stored.split("$")
        if scheme != "scrypt": raise ValueError
        n, r, p, salt, want = int(n), int(r), int(p), base64.b64decode(salt), base64.b64decode(want)
        got = _scrypt(password, salt, n, r, p)
        return hmac.compare_digest(got, want)
    except (AttributeError, ValueError, TypeError):
        _scrypt(password, b"\0" * 16, SCRYPT_N, SCRYPT_R, SCRYPT_P)
        return False


def new_token(): return secrets.token_urlsafe(32)


def token_hash(token): return hashlib.sha256(token.encode()).hexdigest()


def random_password(): return secrets.token_urlsafe(12)
