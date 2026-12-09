"""Password hashing and session tokens (stdlib only, no dependency). Pure functions: no database, no HTTP.
Stored hash: scrypt$N$r$p$salt_b64$hash_b64 — the parameters travel with the hash, so the cost can be raised later without
breaking hashes already stored. A missing or unparsable hash never matches and still costs one hash, so timing is the same."""
import base64, hashlib, hmac, os, secrets

from ..constants.BAPatternConstants import BAPatternConstants
from ..constants.BAVocabularyConstants import BAVocabularyConstants
from ..literals.BASecurityLiterals import BASecurityLiterals


class BAPasswordHasher:
    @staticmethod
    def _base64(value): return base64.b64encode(value).decode()

    @staticmethod
    def _scrypt(password, salt, n, r, p):
        return hashlib.scrypt(password.encode(), salt=salt, n=n, r=r, p=p, dklen=BASecurityLiterals.DKLEN,
                              maxmem=BASecurityLiterals.MAXMEM_FACTOR * n * r + BASecurityLiterals.MAXMEM_BASE)

    @staticmethod
    def hash_password(password):
        salt = os.urandom(BASecurityLiterals.SALT_BYTES)
        parts = (BAVocabularyConstants.HASH_PREFIX + str(BASecurityLiterals.SCRYPT_N), str(BASecurityLiterals.SCRYPT_R), str(BASecurityLiterals.SCRYPT_P),
                 BAPasswordHasher._base64(salt), BAPasswordHasher._base64(BAPasswordHasher._scrypt(password, salt, BASecurityLiterals.SCRYPT_N, BASecurityLiterals.SCRYPT_R, BASecurityLiterals.SCRYPT_P)))
        return BAPatternConstants.DOLLAR.join(parts)

    @staticmethod
    def verify_password(password, stored):
        """True when `password` matches the stored hash."""
        try:
            scheme, n, r, p, salt, wanted = stored.split(BAPatternConstants.DOLLAR)
            if scheme != BAVocabularyConstants.HASH_SCHEME: raise ValueError
            n, r, p, salt, wanted = int(n), int(r), int(p), base64.b64decode(salt), base64.b64decode(wanted)
            got = BAPasswordHasher._scrypt(password, salt, n, r, p)
            return hmac.compare_digest(got, wanted)
        except (AttributeError, ValueError, TypeError):
            BAPasswordHasher._scrypt(password, b"\0" * BASecurityLiterals.SALT_BYTES, BASecurityLiterals.SCRYPT_N, BASecurityLiterals.SCRYPT_R, BASecurityLiterals.SCRYPT_P)
            return False

    @staticmethod
    def new_token(): return secrets.token_urlsafe(BASecurityLiterals.TOKEN_BYTES)

    @staticmethod
    def token_hash(token): return hashlib.sha256(token.encode()).hexdigest()

    @staticmethod
    def random_password(): return secrets.token_urlsafe(BASecurityLiterals.PASSWORD_BYTES)
